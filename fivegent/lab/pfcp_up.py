"""Sahte UP işlevi (SGW-U / UPF rolü): kontrol tarafı PFCP labı.

Canlı GTPv2-C labında SGW-C'nin PFCP eşi gerçek SGW-U yerine bu sınıf olabilir. Böylece SGW-C'ye giden PFCP yanıtları
(Association Setup, Session Establishment/Modification/Deletion Response) ve UP'den gelen istekler (Session Report
Request) mutasyonla bozulabilir. Bu, kontrol tarafının (SGW-C, SMF) UP'den gelen veriye güvenini sınar.

Kapsam: yalnız 127.0.0.x, kendi başlattığımız süreçlere. Ayrı bir iş parçacığında UDP 8805'i dinler.

mutasyon: {"assoc_setup_response" | "sess_est_response" | "sess_mod_response" | "sess_del_response" |
           "heartbeat_response": [pfcp.mutasyon_uygula biçiminde mutasyon, ...]}
sessiz:   {yanıt_adı: True} -> o isteğe yanıt verilmez (zaman aşımı yolları)
"""
from __future__ import annotations

import socket
import struct
import threading
import time
from typing import Any

from . import pfcp

PORT = 8805
ZAMAN = 3900000000            # Recovery Time Stamp (NTP saniyesi)
YANIT = {pfcp.HEARTBEAT_REQ: ("heartbeat_response", pfcp.HEARTBEAT_RESP),
         pfcp.ASSOC_SETUP_REQ: ("assoc_setup_response", pfcp.ASSOC_SETUP_RESP),
         pfcp.SESS_EST_REQ: ("sess_est_response", pfcp.SESS_EST_RESP),
         pfcp.SESS_MOD_REQ: ("sess_mod_response", pfcp.SESS_MOD_RESP),
         pfcp.SESS_DEL_REQ: ("sess_del_response", pfcp.SESS_DEL_RESP)}
SESS_REPORT_REQ = 56


def _ilk(ies, tip):
    return next((x for x in ies if x["tip"] == tip), None)


def istek_coz(veri: bytes) -> dict[str, Any]:
    """Gelen PFCP isteğinin sahte UP'nin yanıt için gerektirdiği alanları."""
    if len(veri) < 8:
        return {"hata": "kısa"}
    s = veri[0] & 0x01
    tip = veri[1]
    o = 4 + (8 if s else 0)
    seq = int.from_bytes(veri[o:o + 3], "big")
    ies = pfcp.ie_coz(veri[o + 4:4 + struct.unpack("!H", veri[2:4])[0]])
    d: dict[str, Any] = {"tip": tip, "seq": seq, "seid": struct.unpack("!Q", veri[4:12])[0] if s else None}
    f = _ilk(ies, pfcp.IE["f_seid"])
    if f and len(f["deger"]) >= 9:
        d["cp_seid"] = struct.unpack("!Q", f["deger"][1:9])[0]
    # CH bayraklı (UP seçsin) F-TEID'li Create PDR'lar: Created PDR ile TEID verilecekler
    ch = []
    for x in ies:
        if x["tip"] == pfcp.IE["create_pdr"] and x.get("alt"):
            pid = next((struct.unpack("!H", y["deger"][:2])[0] for y in x["alt"]
                        if y["tip"] == pfcp.IE["pdr_id"] and len(y["deger"]) >= 2), None)
            pdi = _ilk(x["alt"], pfcp.IE["pdi"])
            ft = _ilk(pdi["alt"], pfcp.IE["f_teid"]) if pdi and pdi.get("alt") else None
            if pid is not None and ft and ft["deger"] and ft["deger"][0] & 0x04:
                ch.append(pid)
    d["ch_pdr"] = ch
    d["ie_turleri"] = [x["tip"] for x in ies]
    return d


def yanit_ies(ad: str, ist: dict, up_ip: str, up_seid: int, teid_tabani: int = 0x1000, ftup: bool = True,
              zaman: int = ZAMAN) -> list:
    node = pfcp.ie(pfcp.IE["node_id"], b"\x00" + pfcp._ip(up_ip))
    neden = pfcp.ie(pfcp.IE["cause"], b"\x01")
    if ad == "heartbeat_response":
        return [pfcp.ie(pfcp.IE["recovery_time_stamp"], struct.pack("!I", zaman))]
    if ad == "assoc_setup_response":
        ies = [node, neden, pfcp.ie(pfcp.IE["recovery_time_stamp"], struct.pack("!I", zaman))]
        if ftup:   # UP Function Features: FTUP (TS 29.244 8.2.25: 5. sekizlinin 5. biti, 0x10) -> CP, TEID'i UP'ye bıraksın (CH)
            ies.append(pfcp.ie(pfcp.IE["up_function_features"], b"\x10\x00"))
        return ies
    if ad == "sess_est_response":
        ies = [node, neden, pfcp.ie(pfcp.IE["f_seid"], b"\x02" + struct.pack("!Q", up_seid) + pfcp._ip(up_ip))]
        for k, pid in enumerate(ist.get("ch_pdr") or []):
            ies.append(pfcp.ie(pfcp.IE["created_pdr"], alt=[
                pfcp.ie(pfcp.IE["pdr_id"], struct.pack("!H", pid)),
                pfcp.ie(pfcp.IE["f_teid"], b"\x01" + struct.pack("!I", teid_tabani + k) + pfcp._ip(up_ip))]))
        return ies
    if ad in ("sess_mod_response", "sess_del_response"):
        return [neden]
    raise ValueError("bilinmeyen yanıt: %s" % ad)


class SahteUP:
    """SGW-C'nin (ya da SMF'in) PFCP eşi gibi davranan sahte UP. baslat() ile iş parçacığını açar."""

    def __init__(self, adres: str, ftup: bool = True) -> None:
        self.adres, self.ftup = adres, ftup
        self.mutasyon: dict[str, list] = {}
        self.sessiz: dict[str, bool] = {}
        self.kayit: list[dict] = []
        self.oturum: dict[int, int] = {}     # UP SEID -> CP SEID
        self.cp_adres: tuple | None = None
        self._dur = threading.Event()
        self._t: threading.Thread | None = None
        self.sk: socket.socket | None = None
        self._sonraki_seid = 0x5000
        self._gorulen_cp: set = set()
        self.kurulus_sayisi = 0
        self._seq = 1
        self.zaman = ZAMAN                   # Recovery Time Stamp; yeniden_basla() artırır
        self.ham_kayit = False

    def baslat(self) -> None:
        self.durdur()
        self.sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sk.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sk.bind((self.adres, PORT))
        self.sk.settimeout(0.05)
        self._dur.clear()
        self._t = threading.Thread(target=self._dongu, daemon=True)
        self._t.start()

    def durdur(self) -> None:
        self._dur.set()
        if self._t:
            self._t.join(2)
        if self.sk:
            self.sk.close()
        self.sk, self._t = None, None
        self.oturum.clear()

    def sifirla(self, mutasyon=None, sessiz=None) -> None:
        self.mutasyon, self.sessiz, self.kayit = dict(mutasyon or {}), dict(sessiz or {}), []

    def _dongu(self) -> None:
        while not self._dur.is_set():
            try:
                veri, kim = self.sk.recvfrom(65535)
            except (socket.timeout, OSError):
                continue
            try:
                self._isle(veri, kim)
            except Exception as e:          # bozuk bir yanıt şablonu iş parçacığını öldürmesin
                self.kayit.append({"hata": str(e)[:300]})

    def _isle(self, veri: bytes, kim) -> None:
        ist = istek_coz(veri)
        if "hata" in ist:
            return
        self.cp_adres = kim
        self.kayit.append({"gelen": pfcp.MESAJ_ADI.get(ist["tip"], str(ist["tip"])), "seid": ist.get("seid")})
        if self.ham_kayit:                      # isteğe bağlı: gelen iletinin ham baytları (içerik karşılaştırması için)
            self.kayit[-1]["ham"] = veri.hex()
        if ist["tip"] not in YANIT:
            return
        ad, rtip = YANIT[ist["tip"]]
        if rtip >= 50 and getattr(self, "dusur", 0) > 0:      # paket kaybı benzetimi: sıradaki N oturum isteği yanıtsız kalır
            self.dusur -= 1
            return
        if ad.startswith("assoc"):            # CP yeniden başladı: oturum sayacı sıfırlanır
            self._gorulen_cp, self.kurulus_sayisi = set(), 0
        elif ist["tip"] == pfcp.SESS_EST_REQ and ist.get("cp_seid") not in self._gorulen_cp:
            self._gorulen_cp.add(ist.get("cp_seid"))
            self.kurulus_sayisi += 1          # SMF oturum havuzu sırayla ayırır: n'inci oturumun dizini n
        if self.sessiz.get(ad) or self.sessiz.get("*"):   # "*": UP tümüyle sessiz (bağlantı kaybı)
            return
        if ist["tip"] == pfcp.SESS_EST_REQ:
            up_seid = self._sonraki_seid
            self._sonraki_seid += 1
            self.oturum[up_seid] = ist.get("cp_seid", 0)
        else:
            up_seid = ist.get("seid") or 0
        ies = yanit_ies(ad, ist, self.adres, up_seid, ftup=self.ftup, zaman=self.zaman)
        for m in self.mutasyon.get(ad, []):
            ies = pfcp.mutasyon_uygula(ies, m)
        seid = None
        if rtip >= 50:
            seid = ist.get("cp_seid", 0) if ist["tip"] == pfcp.SESS_EST_REQ else self.oturum.get(up_seid, 0)
        veri_y = pfcp.mesaj_kodla(rtip, ies, ist["seq"], seid)
        gecikme = getattr(self, "gecikme", 0.0)      # sn; gerçek UPF'in N4 gidiş-dönüşünü taklit eder
        if gecikme and rtip >= 50:
            threading.Timer(gecikme, lambda: self.sk and self.sk.sendto(veri_y, kim)).start()
        else:
            self.sk.sendto(veri_y, kim)
        if ist["tip"] == pfcp.SESS_DEL_REQ:
            self.oturum.pop(up_seid, None)

    def yeniden_basla(self, oturumlari_unut: bool = True) -> bool:
        """UP yeniden başlamış gibi davranır: Recovery Time Stamp artar, oturumlar unutulur, CP'ye yeni damgalı Heartbeat Request
        gider (TS 29.244 19A: CP eşin yeniden başladığını damga değişiminden anlar ve oturumları geri yükler)."""
        if not self.cp_adres:
            return False
        self.zaman += 1
        if oturumlari_unut:
            self.oturum.clear()
        self._seq += 1
        ies = [pfcp.ie(pfcp.IE["recovery_time_stamp"], struct.pack("!I", self.zaman))]
        self.sk.sendto(pfcp.mesaj_kodla(pfcp.HEARTBEAT_REQ, ies, self._seq), self.cp_adres)
        return True

    def rapor_gonder(self, up_seid: int | None = None, ies: list | None = None, mutasyon=()) -> bool:
        """UP'den CP'ye Session Report Request (varsayılan: Downlink Data Report, PDR ID 1)."""
        if not self.cp_adres or not self.oturum:
            return False
        up_seid = up_seid if up_seid is not None else next(iter(self.oturum))
        ies = ies if ies is not None else [
            pfcp.ie(pfcp.IE["report_type"], b"\x01"),
            pfcp.ie(pfcp.IE["downlink_data_report"], alt=[pfcp.ie(pfcp.IE["pdr_id"], struct.pack("!H", 1))])]
        for m in mutasyon or ():
            ies = pfcp.mutasyon_uygula(ies, m)
        self._seq += 1
        self.sk.sendto(pfcp.mesaj_kodla(SESS_REPORT_REQ, ies, self._seq, self.oturum.get(up_seid, 0)), self.cp_adres)
        return True


def bekle_dernek(up: SahteUP, zaman: float = 5.0) -> bool:
    son = time.time() + zaman
    while time.time() < son:
        if any(k.get("gelen") == "Association Setup Request" for k in up.kayit):
            return True
        time.sleep(0.05)
    return False
