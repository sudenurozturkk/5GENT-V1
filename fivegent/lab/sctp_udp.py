"""Asgari SCTP istemcisi (RFC 4960) — çekirdek SCTP ya da RFC 6951 UDP kapsüllemesi üzerinden.

Neden: bulut Linux kum havuzunun çekirdeğinde SCTP yok (CONFIG_IP_SCTP unset; socket(IPPROTO_SCTP) -> EPROTONOSUPPORT).
Lab derlemesinde Open5GS AMF, kendi gömülü usrsctp arka ucuyla SCTP'yi kullanıcı alanında çalıştırır ve SCTP paketlerini
UDP 9899 içinde taşır (RFC 6951). Bu modül aynı kapsüllemeyi saf Python ile konuşur: tek bir dernek (association), tek
yol, yeniden iletim yok (yerel geri döngüde kayıp beklenmez). Çekirdekte SCTP varsa `KernelSctp` aynı arayüzü sunar.

Arayüz (iki taşıyıcıda aynı):
    baglan(zaman) -> bool      dört yollu el sıkışma (INIT / INIT-ACK / COOKIE-ECHO / COOKIE-ACK)
    gonder(veri, akis, ppid)   tek DATA öbeği (NGAP: ppid 60)
    al(zaman) -> [(akis, ppid, veri)]   gelen kullanıcı iletileri (parçalı iletiler birleştirilir, SACK otomatik)
    kapat(abort=False)         SHUTDOWN (ya da ABORT)
    acik                       dernek kurulu ve karşı uç kapatmadı/ABORT etmedi

Kapsam: yalnız 127.0.0.x üzerinde, kendi başlattığımız süreçlerle konuşmak için. Gerçek ağa kullanılmaz.
"""
import os
import select
import socket
import struct
import time

NGAP_PPID = 60
KAPSUL_PORT = 9899          # Open5GS: USRSCTP_LOCAL_UDP_PORT (lib/app/ogs-init.c)

# öbek türleri
DATA, INIT, INIT_ACK, SACK, HEARTBEAT, HEARTBEAT_ACK, ABORT, SHUTDOWN, SHUTDOWN_ACK, ERROR, COOKIE_ECHO, COOKIE_ACK = (
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11)
SHUTDOWN_COMPLETE = 14


def _crc32c_tablo():
    t = []
    for i in range(256):
        c = i
        for _ in range(8):
            c = (c >> 1) ^ 0x82F63B78 if c & 1 else c >> 1
        t.append(c)
    return t


_T = _crc32c_tablo()


def crc32c(veri):
    c = 0xFFFFFFFF
    for b in veri:
        c = _T[(c ^ b) & 0xFF] ^ (c >> 8)
    return c ^ 0xFFFFFFFF


def paket(kaynak_port, hedef_port, vtag, obekler):
    """SCTP ortak başlık + öbekler; sağlama (CRC32c) küçük-sonlu yazılır (RFC 4960 Ek B)."""
    govde = b"".join(obekler)
    ham = struct.pack("!HHII", kaynak_port, hedef_port, vtag, 0) + govde
    return ham[:8] + struct.pack("<I", crc32c(ham)) + ham[12:]


def obek(tur, bayrak, deger):
    o = struct.pack("!BBH", tur, bayrak, 4 + len(deger)) + deger
    return o + b"\x00" * (-len(o) % 4)


def obekler_coz(veri):
    """Paket -> (başlık sözlüğü, [(tür, bayrak, değer)]). Bozuk paket -> (None, [])."""
    if len(veri) < 12:
        return None, []
    sp, dp, vtag, _ = struct.unpack("!HHII", veri[:12])
    out, i = [], 12
    while i + 4 <= len(veri):
        tur, bayrak, uz = struct.unpack("!BBH", veri[i:i + 4])
        if uz < 4 or i + uz > len(veri):
            break
        out.append((tur, bayrak, veri[i + 4:i + uz]))
        i += uz + (-uz % 4)
    return {"kaynak_port": sp, "hedef_port": dp, "vtag": vtag}, out


def _param(tip, deger):
    p = struct.pack("!HH", tip, 4 + len(deger)) + deger
    return p + b"\x00" * (-len(p) % 4)


def _parametreler(veri):
    out, i = {}, 0
    while i + 4 <= len(veri):
        tip, uz = struct.unpack("!HH", veri[i:i + 4])
        if uz < 4:
            break
        out.setdefault(tip, veri[i + 4:i + uz])
        i += uz + (-uz % 4)
    return out


class UdpSctp:
    """SCTP-over-UDP (RFC 6951) tek dernekli istemci."""

    def __init__(self, yerel_ip, uzak_ip, uzak_port=38412, kapsul_port=KAPSUL_PORT, yerel_port=None):
        if not (str(uzak_ip).startswith("127.") and str(yerel_ip).startswith("127.")):
            raise ValueError("yalnız 127.0.0.x yerel adresler")
        self.yerel_ip, self.uzak_ip, self.uzak_port, self.kapsul_port = yerel_ip, uzak_ip, uzak_port, kapsul_port
        self.sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sk.bind((yerel_ip, 0))
        self.yerel_port = yerel_port or (30000 + int.from_bytes(os.urandom(2), "big") % 30000)
        self.bizim_vtag = int.from_bytes(os.urandom(4), "big") | 1
        self.onlarin_vtag = 0
        self.tsn = int.from_bytes(os.urandom(4), "big") & 0x7FFFFFFF
        self.ssn = {}
        self.son_tsn = None         # karşıdan alınan en büyük ardışık TSN
        self.acik = False
        self.kapanis = None         # "abort" | "shutdown" | None
        self._parca = {}            # akış -> birikmiş parça
        self.ham_gelen = 0

    # ---------------------------------------------------------------- alt düzey
    def _yolla(self, obekler, vtag=None):
        self.sk.sendto(paket(self.yerel_port, self.uzak_port, self.onlarin_vtag if vtag is None else vtag, obekler),
                       (self.uzak_ip, self.kapsul_port))

    def _oku(self, zaman):
        r, _, _ = select.select([self.sk], [], [], max(0.0, zaman))
        if not r:
            return None
        d, _ = self.sk.recvfrom(65535)
        self.ham_gelen += 1
        return d

    # ---------------------------------------------------------------- dernek
    def baglan(self, zaman=3.0):
        init = struct.pack("!IIHHI", self.bizim_vtag, 0x20000, 10, 10, self.tsn)
        init += _param(0x000C, struct.pack("!H", 5))     # desteklenen adres türleri: IPv4
        son = time.time() + zaman
        self._yolla([obek(INIT, 0, init)], vtag=0)
        cerez = None
        while time.time() < son:
            d = self._oku(son - time.time())
            if d is None:
                break
            _, obs = obekler_coz(d)
            for tur, _, deger in obs:
                if tur == INIT_ACK and len(deger) >= 16:
                    self.onlarin_vtag, _, _, _, tsn = struct.unpack("!IIHHI", deger[:16])
                    self.son_tsn = (tsn - 1) & 0xFFFFFFFF
                    cerez = _parametreler(deger[16:]).get(0x0007)
                    if cerez is None:
                        return False
                    self._yolla([obek(COOKIE_ECHO, 0, cerez)])
                elif tur == COOKIE_ACK:
                    self.acik = True
                    return True
                elif tur == ABORT:
                    self.kapanis = "abort"
                    return False
        return False

    def gonder(self, veri, akis=0, ppid=NGAP_PPID):
        if not self.acik:
            raise ConnectionError("SCTP derneği kapalı (%s)" % (self.kapanis or "kurulmadı"))
        ssn = self.ssn.get(akis, 0)
        self.ssn[akis] = (ssn + 1) & 0xFFFF
        d = struct.pack("!IHHI", self.tsn, akis, ssn, ppid) + bytes(veri)
        self.tsn = (self.tsn + 1) & 0xFFFFFFFF
        self._yolla([obek(DATA, 0x03, d)])           # B+E: tek parça

    def _isle(self, d, iletiler):
        bas, obs = obekler_coz(d)
        sack_gerek = False
        for tur, bayrak, deger in obs:
            if tur == DATA and len(deger) >= 12:
                tsn, akis, _, ppid = struct.unpack("!IHHI", deger[:12])
                if self.son_tsn is None or ((tsn - self.son_tsn) & 0xFFFFFFFF) == 1:
                    self.son_tsn = tsn
                sack_gerek = True
                parca = self._parca.get(akis, b"") if not bayrak & 0x02 else b""
                parca += deger[12:]
                if bayrak & 0x01:
                    iletiler.append((akis, ppid, parca))
                    self._parca.pop(akis, None)
                else:
                    self._parca[akis] = parca
            elif tur == HEARTBEAT:
                self._yolla([obek(HEARTBEAT_ACK, 0, deger)])
            elif tur == ABORT:
                self.acik, self.kapanis = False, "abort"
            elif tur == SHUTDOWN:
                self._yolla([obek(SHUTDOWN_ACK, 0, b"")])
                self.acik, self.kapanis = False, "shutdown"
            elif tur == SHUTDOWN_ACK:
                self._yolla([obek(SHUTDOWN_COMPLETE, 0, b"")])
                self.acik, self.kapanis = False, "shutdown"
        if sack_gerek and self.son_tsn is not None:
            self._yolla([obek(SACK, 0, struct.pack("!IIHH", self.son_tsn, 0x20000, 0, 0))])

    def al(self, zaman=1.0, en_az=1):
        """zaman içinde gelen kullanıcı iletileri. en_az ileti gelince erken döner."""
        iletiler, son = [], time.time() + zaman
        while time.time() < son and len(iletiler) < en_az:
            d = self._oku(son - time.time())
            if d is None:
                break
            self._isle(d, iletiler)
        # aynı anda gelmiş olanlar da toplansın
        while True:
            d = self._oku(0.02)
            if d is None:
                break
            self._isle(d, iletiler)
        return iletiler

    def kapat(self, abort=False):
        try:
            if self.acik:
                if abort:
                    self._yolla([obek(ABORT, 0, b"")])
                else:
                    self._yolla([obek(SHUTDOWN, 0, struct.pack("!I", self.son_tsn or 0))])
                    son = time.time() + 0.5
                    while self.acik and time.time() < son:
                        d = self._oku(son - time.time())
                        if d is None:
                            break
                        self._isle(d, [])
        finally:
            self.acik = False
            self.sk.close()


class KernelSctp:
    """Çekirdek SCTP (CONFIG_IP_SCTP=y olan ortamlar). Aynı arayüz; ppid için sctp_sendmsg yoksa ppid 0 gider."""

    def __init__(self, yerel_ip, uzak_ip, uzak_port=38412, **_):
        if not (str(uzak_ip).startswith("127.") and str(yerel_ip).startswith("127.")):
            raise ValueError("yalnız 127.0.0.x yerel adresler")
        self.sk = socket.socket(socket.AF_INET, socket.SOCK_SEQPACKET, socket.IPPROTO_SCTP)
        self.sk.bind((yerel_ip, 0))
        self.hedef = (uzak_ip, uzak_port)
        self.acik, self.kapanis = False, None

    def baglan(self, zaman=3.0):
        self.sk.settimeout(zaman)
        try:
            self.sk.connect(self.hedef)
            self.acik = True
        except OSError:
            self.acik = False
        return self.acik

    def gonder(self, veri, akis=0, ppid=NGAP_PPID):
        self.sk.send(bytes(veri))

    def al(self, zaman=1.0, en_az=1):
        out, son = [], time.time() + zaman
        while time.time() < son and len(out) < en_az:
            self.sk.settimeout(max(0.01, son - time.time()))
            try:
                d = self.sk.recv(65535)
            except socket.timeout:
                break
            except OSError:
                self.acik, self.kapanis = False, "abort"
                break
            if not d:
                self.acik, self.kapanis = False, "shutdown"
                break
            out.append((0, NGAP_PPID, d))
        return out

    def kapat(self, abort=False):
        self.acik = False
        self.sk.close()


def cekirdek_sctp_var():
    try:
        socket.socket(socket.AF_INET, socket.SOCK_SEQPACKET, socket.IPPROTO_SCTP).close()
        return True
    except (OSError, AttributeError):
        return False


def tasiyici(tur, yerel_ip, uzak_ip, uzak_port=38412):
    """tur: 'udp' (RFC 6951, lab derlemesi) | 'cekirdek' | 'oto' (çekirdek varsa çekirdek)."""
    if tur == "cekirdek" or (tur == "oto" and cekirdek_sctp_var()):
        return KernelSctp(yerel_ip, uzak_ip, uzak_port)
    return UdpSctp(yerel_ip, uzak_ip, uzak_port)
