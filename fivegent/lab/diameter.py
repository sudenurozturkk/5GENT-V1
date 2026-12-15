"""Diameter (RFC 6733) kodlayıcısı ve sahte PCRF (Gx, TS 29.212).

Laboratuvarda SMF'yi PGW-C rolünde (4G, S5/S8-C) çalıştırmak için gereken en küçük Gx eşi: CER/CEA, DWR/DWA, DPR/DPA ve
CCR/CCA. CCA'ya mutasyon uygulanabilir (Gx yanıtlarının SMF'deki ayrıştırıcısı da bir saldırı yüzeyi; güven modeli: PCRF
operatörün kendi düğümü olduğundan bu yüzey S8'den daha düşük önemdedir).

Kapsam: yalnız 127.0.0.x üzerinde TCP; bizim başlattığımız SMF ile konuşur.
"""
import socket
import struct
import threading
import time

VENDOR_3GPP = 10415
GX_APP = 16777238

# AVP kodları
SESSION_ID, ORIGIN_HOST, ORIGIN_REALM, DEST_REALM, DEST_HOST = 263, 264, 296, 283, 293
RESULT_CODE, HOST_IP, VENDOR_ID, PRODUCT_NAME, AUTH_APP = 268, 257, 266, 269, 258
VSAI, FW_REV, DISCONNECT_CAUSE, ORIGIN_STATE = 260, 267, 273, 278
CC_REQ_TYPE, CC_REQ_NUM = 416, 415
# 3GPP (vendor 10415)
QOS_INFO, APN_AMBR_UL, APN_AMBR_DL = 1016, 1041, 1040
DEF_EPS_QOS, QCI, ARP, PRIO, PRE_CAP, PRE_VUL = 1049, 1028, 1034, 1046, 1047, 1048
CR_INSTALL, CR_DEF, CR_NAME, FLOW_INFO, FLOW_DESC, FLOW_STATUS, PRECEDENCE = 1001, 1003, 1005, 1058, 507, 511, 1010
GBR_UL, GBR_DL, MBR_UL, MBR_DL = 1026, 1025, 516, 515
FLOW_DIR = 1080  # Flow-Direction: 0 UNSPECIFIED, 1 DOWNLINK, 2 UPLINK, 3 BIDIRECTIONAL (TS 29.212 §5.3.65)
_VENDOR = {QOS_INFO, APN_AMBR_UL, APN_AMBR_DL, DEF_EPS_QOS, QCI, ARP, PRIO, PRE_CAP, PRE_VUL, CR_INSTALL, CR_DEF,
           CR_NAME, FLOW_INFO, FLOW_STATUS, PRECEDENCE, GBR_UL, GBR_DL, FLOW_DIR, 1002}

CMD_CE, CMD_DW, CMD_DP, CMD_CC, CMD_RA = 257, 280, 282, 272, 258
F_REQ, F_PROXY = 0x80, 0x40


# ----------------------------------------------------------------------------- kodlama
def avp(kod, veri, vendor=None, m=True):
    """Tek AVP. veri: bytes, int (Unsigned32), str (UTF8) ya da AVP listesi (Grouped)."""
    if isinstance(veri, list):
        veri = b"".join(veri)
    elif isinstance(veri, int):
        veri = struct.pack("!I", veri & 0xFFFFFFFF)
    elif isinstance(veri, str):
        veri = veri.encode()
    if vendor is None and kod in _VENDOR:
        vendor = VENDOR_3GPP
    bayrak = (0x40 if m else 0) | (0x80 if vendor else 0)
    bas = 12 if vendor else 8
    uz = bas + len(veri)
    h = struct.pack("!I", kod) + bytes([bayrak]) + uz.to_bytes(3, "big")
    if vendor:
        h += struct.pack("!I", vendor)
    return h + veri + b"\x00" * ((4 - uz % 4) % 4)


def adres(ip):
    return b"\x00\x01" + socket.inet_aton(ip)


def mesaj(cmd, bayrak, app, hbh, e2e, avpler):
    govde = b"".join(avpler)
    uz = 20 + len(govde)
    return bytes([1]) + uz.to_bytes(3, "big") + bytes([bayrak]) + cmd.to_bytes(3, "big") + struct.pack(
        "!III", app, hbh, e2e) + govde


def avp_coz(veri):
    """[(kod, bayrak, vendor, veri)]; bozuk girdide durur."""
    out, i = [], 0
    while i + 8 <= len(veri):
        kod = struct.unpack("!I", veri[i:i + 4])[0]
        bayrak = veri[i + 4]
        uz = int.from_bytes(veri[i + 5:i + 8], "big")
        if uz < 8 or i + uz > len(veri):
            break
        bas, vendor = 8, None
        if bayrak & 0x80:
            vendor = struct.unpack("!I", veri[i + 8:i + 12])[0]
            bas = 12
        out.append((kod, bayrak, vendor, veri[i + bas:i + uz]))
        i += uz + (4 - uz % 4) % 4
    return out


def mesaj_coz(veri):
    if len(veri) < 20:
        raise ValueError("kısa Diameter başlığı")
    uz = int.from_bytes(veri[1:4], "big")
    return {"surum": veri[0], "uzunluk": uz, "bayrak": veri[4], "cmd": int.from_bytes(veri[5:8], "big"),
            "app": struct.unpack("!I", veri[8:12])[0], "hbh": struct.unpack("!I", veri[12:16])[0],
            "e2e": struct.unpack("!I", veri[16:20])[0], "avp": avp_coz(veri[20:uz])}


def bul(avpler, kod):
    for k, _b, _v, d in avpler:
        if k == kod:
            return d
    return None


# ----------------------------------------------------------------------------- CCA şablonu ve mutasyon
def cca_avpleri(oturum, kimlik, alan, tur, numara, p=None):
    """Başarılı Gx CCA'nın AVP listesi (her öğe ayrı AVP baytı; mutasyon bu liste üzerinde)."""
    p = p or {}
    liste = [avp(SESSION_ID, oturum), avp(AUTH_APP, GX_APP), avp(ORIGIN_HOST, kimlik), avp(ORIGIN_REALM, alan),
             avp(RESULT_CODE, p.get("result_code", 2001)), avp(CC_REQ_TYPE, tur), avp(CC_REQ_NUM, numara)]
    if tur == 1:
        liste += [avp(QOS_INFO, [avp(APN_AMBR_UL, 100000000), avp(APN_AMBR_DL, 100000000)]),
                  avp(DEF_EPS_QOS, [avp(QCI, p.get("qci", 9)),
                                    avp(ARP, [avp(PRIO, 8), avp(PRE_CAP, 1), avp(PRE_VUL, 1)])])]
    return liste


def kural_kurulumu(ad="r1", akis=("permit out 17 from 10.9.9.9 to assigned",), qci=1, gbr=64000, oncelik=100, yon=3):
    """Charging-Rule-Install (adanmış taşıyıcı tetikler). yon: Flow-Direction değeri; None ise AVP konmaz."""
    fi = [avp(FLOW_INFO, [avp(FLOW_DESC, a, vendor=VENDOR_3GPP)] + ([avp(FLOW_DIR, yon)] if yon is not None else []))
          for a in akis]
    tanim = [avp(CR_NAME, ad)] + fi + [
        avp(FLOW_STATUS, 2),
        avp(QOS_INFO, [avp(QCI, qci), avp(MBR_UL, gbr, vendor=VENDOR_3GPP), avp(MBR_DL, gbr, vendor=VENDOR_3GPP),
                       avp(GBR_UL, gbr), avp(GBR_DL, gbr),
                       avp(ARP, [avp(PRIO, 2), avp(PRE_CAP, 1), avp(PRE_VUL, 1)])]),
        avp(PRECEDENCE, oncelik)]
    return avp(CR_INSTALL, [avp(CR_DEF, tanim)])


CR_REMOVE = 1002


def kural_kaldirma(ad="r1"):
    """Charging-Rule-Remove (adanmış taşıyıcıyı siler)."""
    return avp(CR_REMOVE, [avp(CR_NAME, ad)])


def mutasyon_uygula(liste, mut):
    """mut: {"islem": "sil"|"ekle"|"degistir"|"cogalt", "kod": int, "veri": bytes|AVP, "adet": n}.
    Kod eşleşmesi üst düzey AVP'lerde yapılır."""
    out = list(liste)
    islem = mut["islem"]

    def kodu(b):
        return struct.unpack("!I", b[:4])[0]
    if islem == "ekle":
        out.append(mut["veri"])
    elif islem == "sil":
        out = [b for b in out if kodu(b) != mut["kod"]]
    elif islem == "degistir":
        out = [mut["veri"] if kodu(b) == mut["kod"] else b for b in out]
    elif islem == "cogalt":
        yeni = []
        for b in out:
            yeni += [b] * (mut.get("adet", 2) if kodu(b) == mut["kod"] else 1)
        out = yeni
    elif islem == "ham":
        out = [mut["veri"]]
    else:
        raise ValueError("bilinmeyen Diameter mutasyonu: " + islem)
    return out


# ----------------------------------------------------------------------------- sahte PCRF
class SahtePCRF:
    """TCP Diameter eşi. SMF bağlanır (ConnectTo), CER gönderir; biz CEA ile yanıtlarız."""

    def __init__(self, adres_="127.0.0.9", port=3868, kimlik="pcrf.localdomain", alan="localdomain"):
        self.adres, self.port, self.kimlik, self.alan = adres_, port, kimlik, alan
        self.cca_mutasyon = []          # [{"tur": 1|2|3|None, ...mutasyon}]
        self.cca_ek = []                # tüm CCA-I'lara eklenecek AVP'ler
        self.sessiz = False             # CCR'lara yanıt verme
        self.gecikme = 0.0              # sn; CCA'lara sabit gecikme (yavaş PCRF taklidi)
        self.kayit = []                 # (zaman, yön, cmd, özet)
        self.bagli = threading.Event()
        self._baglanti = None
        self._dur = threading.Event()
        self._sok = None
        self._iplik = None
        self.oturumlar = []
        self._hbh = 0x10000

    def baslat(self):
        self._sok = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sok.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sok.bind((self.adres, self.port))
        self._sok.listen(4)
        self._sok.settimeout(0.3)
        self._iplik = threading.Thread(target=self._dongu, daemon=True)
        self._iplik.start()

    def durdur(self):
        self._dur.set()
        for s in (self._baglanti, self._sok):
            try:
                if s:
                    s.close()
            except OSError:
                pass
        if self._iplik:
            self._iplik.join(timeout=2)

    def _dongu(self):
        while not self._dur.is_set():
            try:
                c, _ = self._sok.accept()
            except (socket.timeout, OSError):
                continue
            self._baglanti = c
            c.settimeout(0.3)
            tampon = b""
            while not self._dur.is_set():
                try:
                    v = c.recv(65536)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if not v:
                    break
                tampon += v
                while len(tampon) >= 4:
                    uz = int.from_bytes(tampon[1:4], "big")
                    if uz < 20 or len(tampon) < uz:
                        break
                    ham, tampon = tampon[:uz], tampon[uz:]
                    try:
                        self._isle(c, mesaj_coz(ham))
                    except Exception as e:  # noqa: BLE001 — eş kendi hatasıyla ölmemeli
                        self.kayit.append((time.time(), "hata", 0, repr(e)))
            self.bagli.clear()

    def _gonder(self, c, veri):
        try:
            c.sendall(veri)
        except OSError:
            pass

    def _isle(self, c, m):
        cmd, avpler = m["cmd"], m["avp"]
        self.kayit.append((time.time(), "gelen", cmd, m["bayrak"]))
        if not m["bayrak"] & F_REQ:
            return
        temel = [avp(ORIGIN_HOST, self.kimlik), avp(ORIGIN_REALM, self.alan)]
        if cmd == CMD_CE:
            yanit = [avp(RESULT_CODE, 2001)] + temel + [
                avp(HOST_IP, adres(self.adres)), avp(VENDOR_ID, 0), avp(PRODUCT_NAME, "5gent-sahte-pcrf", m=False),
                avp(AUTH_APP, GX_APP), avp(VSAI, [avp(VENDOR_ID, VENDOR_3GPP), avp(AUTH_APP, GX_APP)])]
            self._gonder(c, mesaj(cmd, 0, 0, m["hbh"], m["e2e"], yanit))
            self.bagli.set()
        elif cmd == CMD_DW:
            self._gonder(c, mesaj(cmd, 0, 0, m["hbh"], m["e2e"], [avp(RESULT_CODE, 2001)] + temel))
        elif cmd == CMD_DP:
            self._gonder(c, mesaj(cmd, 0, 0, m["hbh"], m["e2e"], [avp(RESULT_CODE, 2001)] + temel))
        elif cmd == CMD_CC:
            if self.sessiz:
                return
            oturum = bul(avpler, SESSION_ID) or b""
            tur = struct.unpack("!I", bul(avpler, CC_REQ_TYPE) or b"\x00\x00\x00\x01")[0]
            num = struct.unpack("!I", bul(avpler, CC_REQ_NUM) or b"\x00\x00\x00\x00")[0]
            if tur == 1:
                self.oturumlar.append(oturum)
            liste = cca_avpleri(oturum, self.kimlik, self.alan, tur, num)
            if tur == 1:
                liste += list(self.cca_ek)
            for mu in self.cca_mutasyon:
                if mu.get("tur") in (None, tur):
                    liste = mutasyon_uygula(liste, mu)
            veri = mesaj(cmd, F_PROXY, GX_APP, m["hbh"], m["e2e"], liste)
            if self.gecikme:
                threading.Timer(self.gecikme, self._gonder, (c, veri)).start()
            else:
                self._gonder(c, veri)
        else:
            self._gonder(c, mesaj(cmd, 0x20, m["app"], m["hbh"], m["e2e"], [avp(RESULT_CODE, 3001)] + temel))

    def rar_gonder(self, oturum, avpler_ek):
        """Re-Auth-Request (Gx): PCRF'nin başlattığı kural değişikliği."""
        if not self._baglanti:
            return False
        self._hbh += 1
        liste = [avp(SESSION_ID, oturum), avp(AUTH_APP, GX_APP), avp(ORIGIN_HOST, self.kimlik),
                 avp(ORIGIN_REALM, self.alan), avp(DEST_REALM, "localdomain"), avp(DEST_HOST, "smf.localdomain"),
                 avp(285, 0)]  # Re-Auth-Request-Type: AUTHORIZE_ONLY
        liste += list(avpler_ek)
        self._gonder(self._baglanti, mesaj(CMD_RA, F_REQ | F_PROXY, GX_APP, self._hbh, self._hbh, liste))
        return True
