"""PFCP/GTP-U eşleyicisi: canlı UPF'i AALpy için Mealy makinesi olarak sunar (aktif otomat öğrenmesi).

Girdi alfabesi soyut adımlardır (her biri tek bir PFCP isteği ya da tek bir GTP-U paketi); çıktı yanıtın türü ve Cause'u ya da
COKME (süreç öldü; yutucu durum) / YOK (yanıt yok). Sıfırlama: her sorguda YENİ bir CP eşi adresi (sanal sıfırlama; eşin dernek ve
oturum durumu sıfırdan başlar) ve her N sorguda bir ya da çökmeden sonra taze süreç (genel durum birikmesin).

DÜRÜSTLÜK NOTU: Alfabe TS 29.244 prosedürlerinden ve hedef kodun okuduğu isteğe bağlı özelliklerden (Outer Header Creation eşi,
PFCPSEReq-Flags restorasyon bayrağı, açık F-TEID) seçildi; seçim Bench'teki P02/P10 bilinerek yapıldı. Bu hatalarda yeniden bulma
kör sayılmaz; kör ölçüm başka hatalarda/sürümlerde yapılmalı.

Güvenlik: yalnız kendi başlattığımız yerel (127.x) UPF'e gönderilir; modelin ürettiği kod burada çalışmaz.
"""
import os
import socket
import struct
import sys
import time

from aalpy.base import SUL

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.lab import pfcp, gtpu            # noqa: E402
from fivegent.lab.nf import CanliNF            # noqa: E402

ASSOC_RELEASE_REQ = 9
KISA = {2: "HB", 6: "ASSOC", 10: "REL", 51: "EST", 53: "MOD", 55: "DEL"}
IPV6_ES = "2001:db8::1"          # UPF'in yalnız IPv4 GTP-U kaynağı varken bağlanamayacağı IPv6 eş
IPV4_ES = "127.0.0.99"

ALFABE = ("ASSOC", "REL", "HB", "EST", "EST_OHC4", "EST_OHC6", "EST_RST", "MOD", "MOD_OHC6", "DEL", "GPDU")


class PfcpSUL(SUL):
    def __init__(self, ikili, dizin, adres="127.0.251.7", cp_on="127.252", metrik=39251, tun="ogsk251",
                 yeniden_baslat_her=10, zaman=10 ** 9, bekle=0.4, kapsam_dizini=None):
        super().__init__()
        self.nf = CanliNF(ikili, dizin, adres=adres, cp_adres=(cp_on if cp_on.count(".") == 2 else cp_on + ".255") + ".1", metrik=metrik, tun=tun)
        self.nf.zaman = zaman
        self.nf.kapsam_dizini = kapsam_dizini
        self.cp_on, self.bekle, self.her = cp_on, bekle, yeniden_baslat_her
        self.sayac = 0              # sorgu sayacı (sanal adres ve yeniden başlatma için)
        self.cokmeler = []          # (kelime, sınıflandırma) — bulgu adayları
        self.sk = None
        self._kelime = []

    # ---------------------------------------------------------------- yaşam döngüsü
    def _cp(self):
        """Sorgu başına tekil CP eşi: cp_on iki sekizli önek (ör. "127.252"); 127.252.<n÷250>.<2+n mod 250>, 62.500 eş.
        (İlk sürüm üçüncü sekizliyi tabana ekliyordu; 127.0.254 tabanıyla ~500 sorgudan sonra 255'i aşıyordu.)"""
        n = self.sayac % 62500
        on = self.cp_on if self.cp_on.count(".") == 1 else "127.%d" % (200 + int(self.cp_on.rsplit(".", 1)[1]) % 50)
        return "%s.%d.%d" % (on, n // 250, 2 + n % 250)

    def pre(self):
        self.sayac += 1
        if not self.nf.yasiyor() or (self.her and self.sayac % self.her == 0):
            self.nf.baslat()
            self.gecmis = []          # bu süreçte gönderilen kelimeler: genel durum bağımlı çökmelerin tam tetikleyicisi
        self.cp = self._cp()
        self.sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sk.bind((self.cp, 8805))
        self.seq = 1
        self.cp_seid = 0
        self.up_seid = None
        self.teid = None
        self.coktu = False
        self._kelime = []
        if not hasattr(self, "gecmis"):
            self.gecmis = []

    def post(self):
        self.gecmis.append(tuple(self._kelime))
        if self.sk:
            self.sk.close()
            self.sk = None
        if self.coktu:
            self.nf.durdur()        # sonraki sorgu taze süreçle başlasın

    # ---------------------------------------------------------------- iletim
    def _gonder(self, tip, ies, seid=None):
        self.seq += 1
        veri = pfcp.mesaj_kodla(tip, ies, self.seq, seid)
        self.sk.sendto(veri, (self.nf.adres, 8805))
        son = time.time() + self.bekle
        while time.time() < son:
            self.sk.settimeout(max(0.01, son - time.time()))
            try:
                y = self.sk.recv(65535)
            except socket.timeout:
                break
            t, s = pfcp.baslik_seq(y)
            if t in (pfcp.HEARTBEAT_REQ, 56):        # UPF'in kendi isteği (Heartbeat / Session Report): yanıtla, sürdür
                if t == pfcp.HEARTBEAT_REQ:
                    self.sk.sendto(pfcp.mesaj_kodla(pfcp.HEARTBEAT_RESP, [pfcp.ie(pfcp.IE["recovery_time_stamp"],
                                   struct.pack("!I", self.nf.zaman or 3900000000))], s), (self.nf.adres, 8805))
                continue
            if s == self.seq:
                return pfcp.mesaj_coz(y)
        return None

    def _gtpu_param(self):
        oz = getattr(self, "ozel", None)
        if oz and len(self._kelime) - 1 == oz.get("i") and oz.get("gtpu"):
            return dict(oz["gtpu"])
        return {"tur": "gpdu"}

    def _yasiyor_mu(self):
        time.sleep(0.03)
        return self.nf.yasiyor()

    def _es(self, ad, p=None, mut=None):
        p = dict(p or {})
        oz = getattr(self, "ozel", None)
        if oz and len(self._kelime) - 1 == oz.get("i"):         # durum × desen: bu adımın mesajına katalog mutasyonu
            p.update(oz.get("param") or {})
            mut = list(mut or []) + list(oz.get("mut") or [])
        tip, ies = pfcp.sablon(ad, p, cp_ip=self.cp, zaman=self.nf.zaman or 3900000000)
        for m in mut or []:
            ies = pfcp.mutasyon_uygula(ies, m)
        return tip, ies

    def step(self, harf):
        if harf is None:                 # AALpy boş kelime sorgusu (başlangıç çıktısı)
            return None
        self._kelime.append(harf)
        if self.coktu:
            return "COKME"
        if harf == "GPDU":
            if self.teid is None:
                return "GPDU:-"
            g = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                g.bind((self.cp, 0))
                g.sendto(gtpu.kodla(self._gtpu_param(), oturum_teid=self.teid, upf_adres=self.nf.adres), (self.nf.adres, gtpu.GTPU_PORT))
            finally:
                g.close()
            return self._sonuc(None, "GPDU")
        seid = None
        if harf == "ASSOC":
            tip, ies = self._es("assoc_setup")
        elif harf == "HB":
            tip, ies = self._es("heartbeat")
        elif harf == "REL":
            tip, ies = ASSOC_RELEASE_REQ, [pfcp.ie(pfcp.IE["node_id"], b"\x00" + socket.inet_aton(self.cp))]
        elif harf.startswith("EST"):
            self.cp_seid += 1
            # sorgu başına tekil UE IP'si ve TEID: önceki (silinmemiş) oturumlarla çakışma yoksa sanal sıfırlama
            # deterministik kalır (29 Kasım: ortak UE IP'si "ASSOC,EST" için 1 / 64 belirsizliği üretti)
            n = (self.sayac * 64 + self.cp_seid) % 60000     # kelime başına en çok 63 kurulum (üst sınır kelime uzunluğu)
            p = {"cp_seid": self.cp_seid, "ue_ip": "10.45.%d.%d" % (1 + n // 250, 1 + n % 250)}
            mut = None
            if harf == "EST_OHC4":
                p["ohc_ip"] = IPV4_ES
            elif harf == "EST_OHC6":
                p["ohc_ip"] = IPV6_ES
            elif harf == "EST_RST":
                # Restorasyon: PFCPSEReq-Flags RESTI + CP'nin verdiği açık F-TEID (CH=0, V4, TEID, UPF adresi)
                fteid = b"\x01" + struct.pack("!I", 0x10000 + self.sayac * 16 + self.cp_seid) + socket.inet_aton(self.nf.adres)
                mut = [{"islem": "ie_ekle", "yol": [], "tip": "pfcpsereq_flags", "hex": "01"},
                       {"islem": "ie_deger", "yol": ["create_pdr", "pdi", "f_teid"], "hex": fteid.hex()}]
            tip, ies = self._es("sess_est", p, mut)
            seid = 0
        elif harf in ("MOD", "MOD_OHC6", "DEL"):
            tip, ies = self._es("sess_mod" if harf != "DEL" else "sess_del",
                                {"ohc_ip": IPV6_ES} if harf == "MOD_OHC6" else {})
            seid = self.up_seid or 0
        else:
            raise ValueError("bilinmeyen harf: %s" % harf)
        y = self._gonder(tip, ies, seid)
        if y and y.get("up_seid"):
            self.up_seid = y["up_seid"]
        if y and y.get("teidler"):
            self.teid = y["teidler"][0]["teid"]
        return self._sonuc(y, KISA.get(tip + 1, str(tip)))

    def _sonuc(self, y, ad):
        if not self._yasiyor_mu():
            self.coktu = True
            b, _ = self.nf.rapor()
            self.cokmeler.append((tuple(self._kelime), {k: b.get(k) for k in ("hata_sinifi", "kaynak_konum", "suclu_cerceve")},
                                  [list(w) for w in self.gecmis]))
            return "COKME"
        if ad == "GPDU":
            return "GPDU:ok"
        if y is None:
            return "%s:YOK" % ad
        return "%s:%s" % (KISA.get(y.get("tip"), ad), y.get("cause"))

    def kapat(self):
        self.nf.durdur()
