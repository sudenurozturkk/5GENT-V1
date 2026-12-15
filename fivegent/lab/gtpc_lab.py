"""Canlı GTPv2-C labı: ASan'lı Open5GS SGW-C (+ gerçek SGW-U) yerelde çalışır; 5GENT hem MME (S11) hem PGW (S5-C)
rolünü oynar. Mesaj dizisi gönderir, SGW-C'nin S5'e ilettiği isteklere sahte PGW olarak (isteğe bağlı mutasyonlu)
yanıt verir, çökme/kilitlenmeyi yakalar.

Kapsam: yalnız bu kum havuzu, 127.0.0.x adresleri, bizim başlattığımız süreçler. Gerçek ağa dokunulmaz.
Kanıt: süreç ölür ve ASan/UBSan/assert raporu bırakır, ya da yaşar ama S11 Echo'ya yanıt vermez.
"""
import glob
import os
import signal
import socket
import subprocess
import sys
import time

_HAT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hat")
sys.path.insert(0, os.path.abspath(_HAT))
import siniflandirici  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "guvenlik"))
import yalitim as _yalitim  # noqa: E402
from . import bellek as _bellek  # noqa: E402
from . import gtpv2 as g  # noqa: E402
from . import pfcp_up as _pfcp_up  # noqa: E402

SGWC_YAML = """logger:
  file:
    path: {dizin}/sgwc.log
  level: info
global:
  max:
    ue: 64
sgwc:
  gtpc:
    server:
      - address: {sgwc}
  pfcp:
    server:
      - address: {sgwc}
    client:
      sgwu:
        - address: {sgwu}
"""
SGWU_YAML = """logger:
  file:
    path: {dizin}/sgwu.log
  level: info
global:
  max:
    ue: 64
sgwu:
  pfcp:
    server:
      - address: {sgwu}
    client:
  gtpu:
    server:
      - address: {sgwu}
"""
# PGW'ye iletilen istek -> sahte PGW'nin yanıt şablonu
S5_YANIT_ESLE = {"create_session_request": "create_session_response", "modify_bearer_request": "modify_bearer_response",
                 "delete_session_request": "delete_session_response"}
# SGW-C'nin MME'ye ilettiği istek -> sahte MME yanıtı
S11_YANIT_ESLE = {"create_bearer_request": "create_bearer_response", "update_bearer_request": "update_bearer_response",
                  "delete_bearer_request": "delete_bearer_response", "downlink_data_notification": "downlink_data_notification_ack"}


class Surec:
    def __init__(self, ad, ikili, dizin):
        self.ad, self.ikili, self.dizin, self.p = ad, ikili, dizin, None

    def baslat(self, yaml_metin, kapsam=None):
        self.durdur()
        for f in glob.glob(os.path.join(self.dizin, "asan.*")):
            os.remove(f)
        yaml = os.path.join(self.dizin, self.ad + ".yaml")
        open(yaml, "w").write(yaml_metin)
        env = _yalitim.temiz_ortam({"ASAN_OPTIONS": "detect_leaks=0:handle_abort=1:abort_on_error=0:log_path=%s/asan" % self.dizin,
                                    "UBSAN_OPTIONS": "print_stacktrace=1:halt_on_error=1",
                                    **({"LLVM_PROFILE_FILE": os.path.join(kapsam, self.ad + "-%p-%m.profraw")} if kapsam else {})})
        self.cikti = open(os.path.join(self.dizin, self.ad + ".out"), "w")
        self.p = subprocess.Popen([self.ikili, "-c", yaml], stdout=self.cikti, stderr=subprocess.STDOUT, env=env,
                                  start_new_session=True)

    def durdur(self):
        if self.p and self.p.poll() is None:
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(os.getpgid(self.p.pid), sig)
                    self.p.wait(4)
                    break
                except Exception:
                    continue
        self.p = None

    def yasiyor(self):
        return self.p is not None and self.p.poll() is None

    def gunluk(self):
        try:
            return open(os.path.join(self.dizin, self.ad + ".out"), errors="replace").read()
        except OSError:
            return ""

    def rapor(self):
        metin = "".join(open(f, errors="replace").read() for f in sorted(glob.glob(os.path.join(self.dizin, "asan.*"))))
        metin += "\n" + self.gunluk()[-20000:]
        return siniflandirici.siniflandir(metin), metin


class _SahteSurec:
    """Sahte SGW-U (pfcp_up.SahteUP) için Surec arayüzü: lab kodu gerçek ve sahte UP'yi aynı biçimde ele alır."""

    def __init__(self, ad, up, dizin):
        self.ad, self.up, self.dizin, self.p = ad, up, dizin, None

    def baslat(self, yaml_metin=None, kapsam=None):
        self.up.baslat()

    def durdur(self):
        self.up.durdur()

    def yasiyor(self):
        return True

    def gunluk(self):
        return ""

    def rapor(self):
        return {}, ""


class GtpcLab:
    def __init__(self, sgwc_ikili, sgwu_ikili, dizin, sgwc="127.0.0.3", sgwu="127.0.0.6",
                 mme="127.0.0.10", pgw="127.0.0.11", sahte_sgwu=False):
        self.mme_gecikme = 0.0      # sahte MME'nin otomatik S11 yanıtlarına sabit gecikme (sn)
        self.pgw_gecikme = 0.0      # sahte PGW'nin otomatik S5 yanıtlarına sabit gecikme (sn)
        """sahte_sgwu=True: SGW-U süreci başlatılmaz; 5GENT sahte UP olarak SGW-C'nin PFCP eşi olur
        (kontrol tarafı PFCP labı; bkz. pfcp_up.py). sgwu_ikili bu durumda kullanılmaz."""
        self.adres = {"sgwc": sgwc, "sgwu": sgwu, "mme": mme, "pgw": pgw}
        os.makedirs(dizin, exist_ok=True)
        self.dizin = dizin
        self.sgwc = Surec("sgwc", sgwc_ikili, os.path.join(dizin, "sgwc"))
        self.up = _pfcp_up.SahteUP(sgwu) if sahte_sgwu else None
        self.sgwu = _SahteSurec("sgwu", self.up, os.path.join(dizin, "sgwu")) if sahte_sgwu else \
            Surec("sgwu", sgwu_ikili, os.path.join(dizin, "sgwu"))
        for s in (self.sgwc, self.sgwu):
            os.makedirs(s.dizin, exist_ok=True)
        self.kapsam_dizini = None
        self.seq = 1
        self.sk = {}

    # ------------------------------------------------------------ yaşam döngüsü
    def baslat(self, bekle=15.0):
        self.durdur()
        a = self.adres
        self.sgwu.baslat(SGWU_YAML.format(dizin=self.sgwu.dizin, sgwu=a["sgwu"]), self.kapsam_dizini)
        time.sleep(0.5)
        self.sgwc.baslat(SGWC_YAML.format(dizin=self.sgwc.dizin, sgwc=a["sgwc"], sgwu=a["sgwu"]), self.kapsam_dizini)
        for rol in ("mme", "pgw"):
            k = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            k.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            k.bind((a[rol], g.PORT))
            self.sk[rol] = k
        son = time.time() + bekle
        while time.time() < son:
            if not (self.sgwc.yasiyor() and self.sgwu.yasiyor()):
                return False
            if "PFCP associated" in self.sgwc.gunluk() or "associated" in self.sgwc.gunluk().lower():
                time.sleep(0.2)
                return self.saglik()
            time.sleep(0.3)
        return self.saglik()

    def durdur(self):
        for k in self.sk.values():
            k.close()
        self.sk = {}
        self.sgwc.durdur()
        self.sgwu.durdur()

    # ------------------------------------------------------------ G/Ç
    def _yeni_seq(self):
        self.seq = (self.seq + 1) & 0x7fffff or 1
        return self.seq

    def saglik(self, zaman=1.5):
        k = self.sk.get("mme")
        if k is None:
            return False
        seq = self._yeni_seq()
        k.sendto(g.mesaj_uret("echo_request", seq=seq), (self.adres["sgwc"], g.PORT))
        son = time.time() + zaman
        while time.time() < son:
            k.settimeout(max(0.05, son - time.time()))
            try:
                d, _ = k.recvfrom(65535)
            except (socket.timeout, OSError):
                return False
            tip, _, rseq = g.baslik(d)
            if tip == g.MESAJ["echo_response"] and rseq == seq:
                return True
        return False

    def _pompala(self, durum, bekle, kayit, beklenen_seq=None):
        """bekle saniye boyunca iki soketi dinle; PGW'ye iletilenlere ve MME'ye gelen isteklere yanıt ver.
        beklenen_seq: S11'de beklenen yanıtın sıra no'su; gelince döner (yanıt özetiyle)."""
        son = time.time() + bekle
        yanit = None
        while time.time() < son:
            hazir = False
            for rol, k in self.sk.items():
                k.settimeout(0.02)
                try:
                    d, kim = k.recvfrom(65535)
                except (socket.timeout, OSError):
                    continue
                hazir = True
                c = g.mesaj_coz(d)
                ad = c.get("ad")
                kayit.append({"rol": rol, "gelen": ad, "cause": c.get("cause_ad"), "teid": c.get("teid")})
                if rol == "pgw" and ad in S5_YANIT_ESLE:
                    if ad == "create_session_request":
                        for f in c["f_teid"]:
                            if f.get("ins") == 0 and not f.get("grup"):
                                durum["sgw_s5c_teid"] = f["teid"]
                        for f in c["f_teid"]:
                            if f.get("grup"):
                                durum["sgw_s5u_teid"] = f["teid"]
                    hedef = durum.get("sgw_s5c_teid", 0)
                    m = (durum.get("pgw_mutasyon") or {}).get(S5_YANIT_ESLE[ad], [])
                    if not durum.get("pgw_sessiz", {}).get(ad):
                        veri_y = g.mesaj_uret(S5_YANIT_ESLE[ad], durum.get("parametre"), m, c["seq"], hedef)
                        if self.pgw_gecikme:     # sn; yavaş PGW taklidi
                            import threading
                            threading.Timer(self.pgw_gecikme, lambda v=veri_y, s_=k, h=kim: s_.sendto(v, h)).start()
                        else:
                            k.sendto(veri_y, kim)
                elif rol == "mme" and ad in S11_YANIT_ESLE:
                    m = (durum.get("mme_mutasyon") or {}).get(S11_YANIT_ESLE[ad], [])
                    p = dict(durum.get("parametre") or {})
                    if c["ebi"]:
                        p.setdefault("yeni_ebi", 6)
                    veri_y = g.mesaj_uret(S11_YANIT_ESLE[ad], p, m, c["seq"], durum.get("sgw_s11_teid", 0))
                    if self.mme_gecikme:     # sn; yavaş MME/UE taklidi (yanıt, isteğin işlem süresinden sonra gelebilir)
                        import threading
                        threading.Timer(self.mme_gecikme, lambda v=veri_y, s_=k, h=kim: s_.sendto(v, h)).start()
                    else:
                        k.sendto(veri_y, kim)
                elif rol == "mme" and beklenen_seq is not None and c.get("seq") == beklenen_seq:
                    if ad == "create_session_response":
                        for f in c["f_teid"]:
                            if f.get("ins") == 0 and not f.get("grup") and f.get("arayuz") == g.ARAYUZ["s11_sgw"]:
                                durum["sgw_s11_teid"] = f["teid"]
                    yanit = c
                    return yanit
                elif ad == "echo_request":
                    k.sendto(g.mesaj_uret("echo_response", seq=c["seq"]), kim)
            if not hazir and not self.sgwc.yasiyor():
                break
        return yanit

    def bellek_kapisi(self, dizi, n=4, esik_tur_kb=_bellek.VARSAYILAN_ESIK_TUR_KB, rol="sgwc", **secenek):
        """Diziyi aynı süreçte n kez koşar; rol ("sgwc" | "sgwu") sürecinin RSS'i tur başına doğrusal büyüyor mu?
        Sanitizer'sız derlemeyle kullanın (bkz. bellek.py)."""
        self.baslat()
        s = self.sgwc if rol == "sgwc" else self.sgwu
        sonuc = _bellek.tekrar_kapisi(lambda: _bellek.rss_kb(s.p.pid if s.p else None),
                                      lambda: self.dizi_calistir(dizi, taze=False, **secenek), n=n, esik_tur_kb=esik_tur_kb)
        self.durdur()
        return dict(sonuc, rol=rol)

    def dizi_calistir(self, dizi, taze=True, pgw_mutasyon=None, mme_mutasyon=None, pgw_sessiz=None, parametre=None, bekle=1.5,
                      up_mutasyon=None, up_sessiz=None):
        """dizi adımları:
          {"yon": "s11", "sablon": ad, "mutasyon": [...], "parametre": {...}, "teid": "sgw"|int, "kes": n}
          {"yon": "s5", "sablon": create_bearer_request|update_bearer_request|delete_bearer_request|..., ...}
          {"yon": "s11"|"s5", "ham_hex": "..."}   {"bekle": sn}
          {"yon": "up", "rapor": true, "mutasyon": [...]}   (yalnız sahte_sgwu: UP'den Session Report Request)
        up_mutasyon / up_sessiz (yalnız sahte_sgwu): {pfcp yanıt adı: [mutasyon]} / {yanıt adı: True}
        pgw_mutasyon / mme_mutasyon: {yanıt_şablonu: [mutasyon]} — otomatik yanıtlara uygulanır.
        Sonuç: {durum: temiz|cokme|kilitlenme|baslatilamadi, olen?, adimlar, siniflandirma?, ozet?}"""
        if self.up is not None:      # dernek yanıtı da mutasyona açık: baslat()'tan önce kurulur
            self.up.mutasyon, self.up.sessiz = dict(up_mutasyon or {}), dict(up_sessiz or {})
        if taze or not self.sgwc.yasiyor():
            if not self.baslat():
                return {"durum": "baslatilamadi", "sgwc": self.sgwc.gunluk()[-1500:], "sgwu": self.sgwu.gunluk()[-800:]}
        durum = {"pgw_mutasyon": pgw_mutasyon or {}, "mme_mutasyon": mme_mutasyon or {}, "pgw_sessiz": pgw_sessiz or {},
                 "parametre": parametre or {}}
        adimlar = []
        for adim in dizi[:40]:
            if adim.get("yon") == "up":
                if "sessiz" in adim and self.up is not None:    # UP bundan sonra yanıt vermez ("*": tümü)
                    self.up.sessiz = dict(adim["sessiz"] or {})
                    ok = True
                else:
                    ok = self.up is not None and (self.up.yeniden_basla() if adim.get("yeniden_basla")
                                                  else self.up.rapor_gonder(mutasyon=adim.get("mutasyon")))
                kayit = []
                self._pompala(durum, float(adim.get("bekle_yanit", bekle)), kayit)
                adimlar.append({"yon": "up", "rapor": ok, "trafik": kayit})
                if not self.sgwc.yasiyor():
                    break
                continue
            if "bekle" in adim:
                kayit = []
                self._pompala(durum, min(float(adim["bekle"]), 10.0), kayit)
                adimlar.append({"bekle": adim["bekle"], "trafik": kayit})
                continue
            yon = adim.get("yon", "s11")
            seq = self._yeni_seq()
            p = dict(durum["parametre"], **(adim.get("parametre") or {}))
            if adim.get("ham_hex"):
                veri = bytes.fromhex(adim["ham_hex"])
                ad = "ham"
            else:
                ad = adim["sablon"]
                t = adim.get("teid", "sgw")
                if t == "sgw":
                    teid = 0 if ad in ("create_session_request", "echo_request") else durum.get(
                        "sgw_s11_teid" if yon == "s11" else "sgw_s5c_teid", 0)
                else:
                    teid = int(t)
                if ad == "echo_request":
                    teid = None
                try:
                    veri = g.mesaj_uret(ad, p, adim.get("mutasyon"), seq, teid)
                except ValueError as e:
                    adimlar.append({"sablon": ad, "hata": str(e)[:600]})
                    continue
            if adim.get("kes") is not None:
                veri = veri[:int(adim["kes"])]
            k = self.sk["mme" if yon == "s11" else "pgw"]
            try:
                k.sendto(veri, (self.adres["sgwc"], g.PORT))
            except OSError as e:
                adimlar.append({"sablon": ad, "hata": str(e)})
                continue
            kayit = []
            y = self._pompala(durum, float(adim.get("bekle_yanit", bekle)), kayit, beklenen_seq=seq if yon == "s11" else None)
            adimlar.append({"yon": yon, "sablon": ad, "bayt": len(veri), "yanit": y and {k2: y[k2] for k2 in ("ad", "cause_ad")},
                            "trafik": kayit})
            if not self.sgwc.yasiyor() or not self.sgwu.yasiyor():
                break
        time.sleep(0.3)
        sonuc = {"adimlar": adimlar, "sgw_s11_teid": durum.get("sgw_s11_teid")}
        for s in (self.sgwc, self.sgwu):
            if not s.yasiyor():
                time.sleep(0.5)
                b, metin = s.rapor()
                sonuc.update(durum="cokme", olen=s.ad, siniflandirma=b, ozet=metin[-6000:])
                self.durdur()
                return sonuc
        if not self.saglik(2.0):
            son = time.time() + 5.0          # yavaş ölüm (ör. UBSan'ın döngü sayacı taşmasını yakalaması) kilitlenme sayılmaz
            while time.time() < son and self.sgwc.yasiyor() and self.sgwu.yasiyor():
                time.sleep(0.2)
            for s in (self.sgwc, self.sgwu):
                if not s.yasiyor():
                    b, metin = s.rapor()
                    sonuc.update(durum="cokme", olen=s.ad, siniflandirma=b, ozet=metin[-6000:], gec_olum=True)
                    self.durdur()
                    return sonuc
            sonuc.update(durum="kilitlenme", olen="sgwc", ozet=self.sgwc.gunluk()[-3000:])
            self.durdur()
            return sonuc
        sonuc["durum"] = "temiz"
        return sonuc
