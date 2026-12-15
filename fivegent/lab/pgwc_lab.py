"""Canlı PGW-C labı: ASan'lı Open5GS SMF, 4G kipte PGW-C rolünde (S5/S8-C) çalışır. 5GENT üç eşi birden oynar:
  sahte SGW-C (S5/S8-C, GTPv2-C)  — saldırı yüzeyi: dolaşımda (S8) başka operatörden gelen trafik
  sahte PCRF (Gx, Diameter/TCP)   — SMF'nin Gx yanıt ayrıştırıcısı; CCA mutasyonu ve RAR ile adanmış taşıyıcı tetikleme
  sahte UPF (N4/Sxb, PFCP)        — SMF'nin PFCP yanıt ayrıştırıcısı (pfcp_up.py)

Kapsam: yalnız bu kum havuzu, 127.0.0.x adresleri, bizim başlattığımız süreçler. Gerçek ağa dokunulmaz.
Kanıt: SMF ölür ve ASan/UBSan/assert raporu bırakır, ya da yaşar ama S5-C Echo'ya yanıt vermez.

Not (lab derlemesi): freeDiameter'ın ALIGNOF makrosu UBSan'da "null üye erişimi" verip ilk Diameter alımında süreci
durdurur. Bu bir yanlış alarmdır; lab derlemesinde makro `__alignof__` ile değiştirilir (bkz. gtpc_derle.sh).
"""
import os
import socket
import subprocess
import time

from . import bellek as _bellek
from . import diameter as _diam
from . import gtpv1 as g1
from . import gtpv2 as g
from . import pfcp_up as _pfcp_up
from .gtpc_lab import Surec

SMF_YAML = """logger:
  file:
    path: {dizin}/smf.log
  level: info
global:
  max:
    ue: 64
smf:
  pfcp:
    server:
      - address: {smf}
    client:
      upf:
        - address: {upf}
  gtpc:
    server:
      - address: {smf}
  gtpu:
    server:
      - address: {smf}
  session:
    - subnet: 10.45.0.0/16
      gateway: 10.45.0.1
    - subnet: 2001:db8:cafe::/48
      gateway: 2001:db8:cafe::1
  dns:
    - 8.8.8.8
  mtu: 1400
  freeDiameter: {dizin}/smf.conf
"""
FD_CONF = """Identity = "smf.localdomain";
Realm = "localdomain";
ListenOn = "{smf}";
No_SCTP;
TLS_Cred = "{dizin}/smf.crt", "{dizin}/smf.key";
TLS_CA = "{dizin}/smf.crt";
NoRelay;
{eklentiler}
ConnectPeer = "pcrf.localdomain" {{ ConnectTo = "{pcrf}"; No_TLS; }};
"""
EKLENTILER = ["dict_rfc5777.fdx", "dict_mip6i.fdx", "dict_nasreq.fdx", "dict_nas_mipv6.fdx", "dict_dcca.fdx",
              "dict_dcca_3gpp/dict_dcca_3gpp.fdx"]
# PGW-C'nin sahte SGW-C'ye gönderdiği istek -> yanıt şablonu
SGW_YANIT_ESLE = {"create_bearer_request": "s5_create_bearer_response", "update_bearer_request": "s5_update_bearer_response",
                  "delete_bearer_request": "s5_delete_bearer_response"}


def eklenti_dizini(smf_ikili):
    kok = os.path.realpath(os.path.join(os.path.dirname(smf_ikili), "..", ".."))
    return os.path.join(kok, "subprojects", "freeDiameter", "extensions")


class PgwcLab:
    def __init__(self, smf_ikili, dizin, smf="127.0.0.64", sgw="127.0.0.63", upf="127.0.0.67", pcrf="127.0.0.69"):
        self.adres = {"smf": smf, "sgw": sgw, "upf": upf, "pcrf": pcrf}
        os.makedirs(dizin, exist_ok=True)
        self.dizin = dizin
        self.smf = Surec("smf", smf_ikili, os.path.join(dizin, "smf"))
        os.makedirs(self.smf.dizin, exist_ok=True)
        self.fdx = eklenti_dizini(smf_ikili)
        self.up = None
        self.pcrf = None
        self.sk = None
        self.seq = 1
        self.kapsam_dizini = None

    # ------------------------------------------------------------ yaşam döngüsü
    def _sertifika(self):
        crt, key = os.path.join(self.smf.dizin, "smf.crt"), os.path.join(self.smf.dizin, "smf.key")
        if not (os.path.exists(crt) and os.path.exists(key)):
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", crt,
                            "-days", "30", "-subj", "/CN=smf.localdomain"], capture_output=True, check=True)

    def hazir_mi(self):
        return os.path.exists(self.smf.ikili) and all(os.path.exists(os.path.join(self.fdx, e)) for e in EKLENTILER)

    def baslat(self, bekle=15.0, cca_mutasyon=None, cca_ek=None, pcrf_sessiz=False, up_mutasyon=None, up_sessiz=None):
        self.durdur()
        a = self.adres
        self._sertifika()
        ekl = "\n".join('LoadExtension = "%s";' % os.path.join(self.fdx, e) for e in EKLENTILER)
        open(os.path.join(self.smf.dizin, "smf.conf"), "w").write(
            FD_CONF.format(smf=a["smf"], dizin=self.smf.dizin, eklentiler=ekl, pcrf=a["pcrf"]))
        self.pcrf = _diam.SahtePCRF(a["pcrf"])
        self.pcrf.cca_mutasyon, self.pcrf.cca_ek, self.pcrf.sessiz = list(cca_mutasyon or []), list(cca_ek or []), pcrf_sessiz
        self.pcrf.baslat()
        self.up = _pfcp_up.SahteUP(a["upf"])
        self.up.mutasyon, self.up.sessiz = dict(up_mutasyon or {}), dict(up_sessiz or {})
        self.up.baslat()
        self.sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sk.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sk.bind((a["sgw"], g.PORT))
        self.smf.baslat(SMF_YAML.format(dizin=self.smf.dizin, smf=a["smf"], upf=a["upf"]), self.kapsam_dizini)
        son = time.time() + bekle
        while time.time() < son:
            if not self.smf.yasiyor():
                return False
            gun = open(os.path.join(self.smf.dizin, "smf.log"), errors="replace").read() if os.path.exists(
                os.path.join(self.smf.dizin, "smf.log")) else ""
            if self.pcrf.bagli.is_set() and "PFCP associated" in gun:
                time.sleep(0.3)
                return self.saglik()
            time.sleep(0.3)
        return self.saglik()

    def durdur(self):
        if self.sk:
            self.sk.close()
            self.sk = None
        self.smf.durdur()
        for e in (self.up, self.pcrf):
            if e:
                e.durdur()
        self.up = self.pcrf = None

    def _yeni_seq(self):
        self.seq = (self.seq + 1) & 0x7fffff or 1
        return self.seq

    def saglik(self, zaman=1.5):
        if self.sk is None:
            return False
        seq = self._yeni_seq()
        self.sk.sendto(g.mesaj_uret("echo_request", seq=seq), (self.adres["smf"], g.PORT))
        son = time.time() + zaman
        while time.time() < son:
            self.sk.settimeout(max(0.05, son - time.time()))
            try:
                d, _ = self.sk.recvfrom(65535)
            except (socket.timeout, OSError):
                return False
            tip, _, rseq = g.baslik(d)
            if tip == g.MESAJ["echo_response"] and rseq == seq:
                return True
        return False

    def bellek_kapisi(self, dizi, n=4, esik_tur_kb=_bellek.VARSAYILAN_ESIK_TUR_KB, **secenek):
        """Diziyi aynı SMF sürecinde n kez koşar; RSS tur başına doğrusal büyüyor mu? Sanitizer'sız derlemeyle kullanın."""
        anahtar = ("cca_mutasyon", "cca_ek", "pcrf_sessiz", "up_mutasyon", "up_sessiz")
        self.baslat(**{k: secenek.pop(k) for k in anahtar if k in secenek})
        sonuc = _bellek.tekrar_kapisi(lambda: _bellek.rss_kb(self.smf.p.pid if self.smf.p else None),
                                      lambda: self.dizi_calistir(dizi, taze=False, **secenek), n=n, esik_tur_kb=esik_tur_kb)
        self.durdur()
        return dict(sonuc, rol="smf")

    # ------------------------------------------------------------ G/Ç
    def _pompala(self, durum, bekle, kayit, beklenen_seq=None):
        son = time.time() + bekle
        while time.time() < son:
            self.sk.settimeout(0.05)
            try:
                d, kim = self.sk.recvfrom(65535)
            except (socket.timeout, OSError):
                if not self.smf.yasiyor():
                    break
                continue
            if d and d[0] >> 5 == 1:                 # GTPv1-C (Gn/Gp)
                c = g1.mesaj_coz(d)
                kayit.append({"gelen": c.get("ad"), "cause": c.get("cause_ad"), "teid": c.get("teid"), "surum": 1})
                if c.get("ad") == "echo_request":
                    self.sk.sendto(g1.mesaj_kodla(g1.MESAJ["echo_response"], [g1.ie("recovery", b"\x01")], c["seq"] or 0), kim)
                elif beklenen_seq is not None and c.get("seq") == (beklenen_seq & 0xFFFF):
                    if c.get("ad") == "create_pdp_context_response" and c.get("teid_c"):
                        durum["ggsn_teid_c"] = c["teid_c"]
                    return c
                continue
            c = g.mesaj_coz(d)
            ad = c.get("ad")
            kayit.append({"gelen": ad, "cause": c.get("cause_ad"), "teid": c.get("teid")})
            if ad in SGW_YANIT_ESLE:
                p = dict(durum.get("parametre") or {})
                for f in c.get("f_teid", []):
                    if f.get("grup") and f.get("arayuz") == g.ARAYUZ["s5u_pgw"]:
                        p["pgw_s5u_teid"], p["pgw_s5u_ip"] = f["teid"], f["ip"]
                if c.get("ebi"):
                    p.setdefault("ebi", c["ebi"][-1] or durum.get("ebi", 5))
                m = (durum.get("sgw_mutasyon") or {}).get(SGW_YANIT_ESLE[ad], [])
                if not (durum.get("sgw_sessiz") or {}).get(ad):
                    self.sk.sendto(g.mesaj_uret(SGW_YANIT_ESLE[ad], p, m, c["seq"], durum.get("pgw_s5c_teid", 0)), kim)
            elif ad == "echo_request":
                self.sk.sendto(g.mesaj_uret("echo_response", seq=c["seq"]), kim)
            elif beklenen_seq is not None and c.get("seq") == beklenen_seq:
                if ad == "create_session_response":
                    for f in c.get("f_teid", []):
                        if not f.get("grup") and f.get("arayuz") == g.ARAYUZ["s5c_pgw"]:
                            durum["pgw_s5c_teid"] = f["teid"]
                return c
        return None

    def dizi_calistir(self, dizi, taze=True, sgw_mutasyon=None, sgw_sessiz=None, parametre=None, bekle=1.5,
                      cca_mutasyon=None, cca_ek=None, pcrf_sessiz=False, up_mutasyon=None, up_sessiz=None):
        """dizi adımları:
          {"yon": "s5", "sablon": s5_create_session_request|s5_modify_bearer_request|..., "mutasyon": [...],
           "parametre": {...}, "teid": "pgw"|int, "kes": n}      {"yon": "s5", "ham_hex": "..."}
          {"yon": "pcrf", "rar": [AVP baytları]}  (son oturum için Gx RAR; ör. diameter.kural_kurulumu())
          {"yon": "up", "rapor": true, "mutasyon": [...]}         {"bekle": sn}
        Sonuç: {durum: temiz|cokme|kilitlenme|baslatilamadi, olen?, adimlar, siniflandirma?, ozet?}"""
        if taze or not self.smf.yasiyor():
            if not self.baslat(cca_mutasyon=cca_mutasyon, cca_ek=cca_ek, pcrf_sessiz=pcrf_sessiz,
                               up_mutasyon=up_mutasyon, up_sessiz=up_sessiz):
                return {"durum": "baslatilamadi", "smf": self.smf.gunluk()[-2000:]}
        durum = {"sgw_mutasyon": sgw_mutasyon or {}, "sgw_sessiz": sgw_sessiz or {}, "parametre": parametre or {}}
        adimlar = []
        for adim in dizi[:40]:
            kayit = []
            if adim.get("yon") == "up":
                if "sessiz" in adim:            # {"yon": "up", "sessiz": {"*": True}}: UP bundan sonra yanıt vermez
                    self.up.sessiz = dict(adim["sessiz"] or {})
                    ok = True
                else:
                    ok = (self.up.yeniden_basla() if adim.get("yeniden_basla")
                          else self.up.rapor_gonder(mutasyon=adim.get("mutasyon")))
                self._pompala(durum, float(adim.get("bekle_yanit", bekle)), kayit)
                adimlar.append({"yon": "up", "rapor": ok, "trafik": kayit})
            elif adim.get("yon") == "pcrf":
                oturum = self.pcrf.oturumlar[-1] if self.pcrf.oturumlar else b""
                ok = bool(oturum) and self.pcrf.rar_gonder(oturum, adim.get("rar", []))
                self._pompala(durum, float(adim.get("bekle_yanit", bekle)), kayit)
                adimlar.append({"yon": "pcrf", "rar": ok, "trafik": kayit})
            elif "bekle" in adim:
                self._pompala(durum, min(float(adim["bekle"]), 10.0), kayit)
                adimlar.append({"bekle": adim["bekle"], "trafik": kayit})
            else:
                seq = self._yeni_seq()
                if adim.get("komut_seq"):       # TS 29.274 §7.6: Command iletilerinde sıra numarasının en yüksek biti 1
                    seq |= 0x800000
                p = dict(durum["parametre"], **(adim.get("parametre") or {}))
                if adim.get("ham_hex"):
                    veri, ad = bytes.fromhex(adim["ham_hex"]), "ham"
                elif adim.get("yon") == "gn":
                    ad = adim["sablon"]
                    t = adim.get("teid", "ggsn")
                    teid = (0 if ad in ("create_pdp_context_request", "echo_request") else durum.get("ggsn_teid_c", 0)) \
                        if t == "ggsn" else int(t)
                    try:
                        veri = g1.mesaj_uret(ad, p, adim.get("mutasyon"), seq & 0xFFFF, teid)
                    except ValueError as e:
                        adimlar.append({"sablon": ad, "hata": str(e)[:600]})
                        continue
                else:
                    ad = adim["sablon"]
                    t = adim.get("teid", "pgw")
                    teid = (0 if ad == "s5_create_session_request" else durum.get("pgw_s5c_teid", 0)) if t == "pgw" else int(t)
                    if ad == "echo_request":
                        teid = None
                    try:
                        veri = g.mesaj_uret(ad, p, adim.get("mutasyon"), seq, teid)
                    except ValueError as e:
                        adimlar.append({"sablon": ad, "hata": str(e)[:600]})
                        continue
                if adim.get("kes") is not None:
                    veri = veri[:int(adim["kes"])]
                self.sk.sendto(veri, (self.adres["smf"], g.PORT))
                y = self._pompala(durum, float(adim.get("bekle_yanit", bekle)), kayit, beklenen_seq=seq)
                adimlar.append({"yon": adim.get("yon", "s5"), "sablon": ad, "bayt": len(veri),
                                "yanit": y and {k: y.get(k) for k in ("ad", "cause_ad")}, "trafik": kayit})
            if not self.smf.yasiyor():
                break
        time.sleep(0.3)
        sonuc = {"adimlar": adimlar, "pgw_s5c_teid": durum.get("pgw_s5c_teid"),
                 "gx": [(c, b) for _, yon, c, b in (self.pcrf.kayit if self.pcrf else []) if yon == "gelen"],
                 "pfcp": [x.get("gelen") for x in (self.up.kayit if self.up else [])]}
        if not self.smf.yasiyor():
            time.sleep(0.5)
            b, metin = self.smf.rapor()
            sonuc.update(durum="cokme", olen="smf", siniflandirma=b, ozet=metin[-6000:])
            self.durdur()
            return sonuc
        if not self.saglik(2.0):
            son = time.time() + 5.0          # yavaş ölüm (ör. UBSan'ın döngü sayacı taşmasını yakalaması) kilitlenme sayılmaz
            while time.time() < son and self.smf.yasiyor():
                time.sleep(0.2)
            if not self.smf.yasiyor():
                b, metin = self.smf.rapor()
                sonuc.update(durum="cokme", olen="smf", siniflandirma=b, ozet=metin[-6000:], gec_olum=True)
                self.durdur()
                return sonuc
            sonuc.update(durum="kilitlenme", olen="smf", ozet=self.smf.gunluk()[-3000:])
            self.durdur()
            return sonuc
        sonuc["durum"] = "temiz"
        return sonuc
