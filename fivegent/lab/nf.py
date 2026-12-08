"""Canlı NF yöneticisi: ASan'lı Open5GS ağ fonksiyonunu izole laboratuvarda çalıştırır, mesaj dizisi gönderir,
çökme / kilitlenmeyi yakalayıp sınıflandırır.

Kapsam: yalnız bu kum havuzunda, yerel adreslerde (127.0.0.x) kendi başlattığımız süreç. Gerçek ağa dokunulmaz.
Çökme kanıtı: (a) süreç ölür ve ASan/assert raporu bırakır; (b) süreç yaşar ama Heartbeat'e yanıt vermez (kilitlenme/DoS).
"""
import glob
import os
import signal
import socket
import subprocess
import sys
import struct
import time

_HAT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hat")
sys.path.insert(0, os.path.abspath(_HAT))
import siniflandirici  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "guvenlik"))
import yalitim as _yalitim  # noqa: E402
from . import pfcp     # noqa: E402
from . import gtpu     # noqa: E402
from ..kahin import pfcp_adaptor as _kahin_pfcp  # noqa: E402

UPF_YAML = """logger:
  file:
    path: {dizin}/nf.log
  level: info
global:
  max:
    ue: 64
upf:
  pfcp:
    server:
      - address: {adres}
    client:
  gtpu:
    server:
      - address: {adres}
  session:
    - subnet: 10.45.0.0/16
      gateway: 10.45.0.1
      dev: {tun}
  metrics:
    server:
      - address: {adres}
        port: {metrik}
"""


class CanliNF:
    def __init__(self, ikili, dizin, adres="127.0.0.7", port=8805, tur="upf", tun="ogstun", cp_adres="127.0.0.8", metrik=9090):
        self.ikili, self.dizin, self.adres, self.port, self.tur, self.tun = ikili, dizin, adres, port, tur, tun
        self.cp_adres, self.metrik = cp_adres, metrik
        self.zaman = None          # None: şablon varsayılanı; eski sürüm denemelerinde değiştirilebilir
        self.yanit_zaman = 2.0     # yanıt bekleme (sn); modelsiz geniş taramada kısaltılır (yanıtsız mesaj başına bekleme)
        self.kapsam_dizini = None  # kapsam ölçümlü derlemede: her süreç ve modül (upfd + libogs*.so) çıkışta buraya bir .profraw yazar
        os.makedirs(dizin, exist_ok=True)
        self.p = None
        self.seq = 1

    # ------------------------------------------------------------ süreç
    def baslat(self, bekle=8.0):
        self.durdur()
        for f in glob.glob(os.path.join(self.dizin, "asan.*")):
            os.remove(f)
        yaml = os.path.join(self.dizin, "nf.yaml")
        open(yaml, "w").write(UPF_YAML.format(dizin=self.dizin, adres=self.adres, tun=self.tun, metrik=self.metrik))
        # NF ikilisi bizim derlememiz ama girdisi model kurgulu; ortamında gizli değer olmaz (temiz ortam).
        env = _yalitim.temiz_ortam({"ASAN_OPTIONS": "detect_leaks=0:handle_abort=1:abort_on_error=0:log_path=%s/asan" % self.dizin,
                                    "UBSAN_OPTIONS": "print_stacktrace=1:halt_on_error=1",
                                    **({"LLVM_PROFILE_FILE": os.path.join(self.kapsam_dizini, "%p-%m.profraw")}
                                       if self.kapsam_dizini else {})})
        self.cikti = open(os.path.join(self.dizin, "nf.out"), "w")
        self.p = subprocess.Popen([self.ikili, "-c", yaml], stdout=self.cikti, stderr=subprocess.STDOUT, env=env,
                                  start_new_session=True)
        t = time.time()
        self.hb_destek = False
        while time.time() - t < bekle:
            if self.p.poll() is not None:
                return False
            if self.saglik(0.5):
                self.seq = 1
                self.hb_destek = True
                return True
            # Eski sürümler derneği olmayan eşin Heartbeat'ine yanıt vermez (028e1dbb5^ ölçümü): hazırlık günlükten.
            try:
                if "initialize...done" in open(os.path.join(self.dizin, "nf.out"), errors="replace").read():
                    time.sleep(0.3)
                    self.seq = 1
                    return self.p.poll() is None
            except OSError:
                pass
            time.sleep(0.3)
        return False

    def durdur(self):
        if self.p and self.p.poll() is None:
            try:
                os.killpg(os.getpgid(self.p.pid), signal.SIGTERM)
                self.p.wait(5)
            except Exception:
                try:
                    os.killpg(os.getpgid(self.p.pid), signal.SIGKILL)
                except Exception:
                    pass
        self.p = None

    def yasiyor(self):
        return self.p is not None and self.p.poll() is None

    # ------------------------------------------------------------ PFCP
    def _soket(self, zaman):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(zaman)
        return s

    def gonder(self, veri, zaman=2.0):
        """Tek seferlik soketle gönder (sağlık denetimi için)."""
        s = self._soket(zaman)
        try:
            s.sendto(veri, (self.adres, self.port))
            d, _ = s.recvfrom(65535)
            return d
        except socket.timeout:
            return None
        finally:
            s.close()

    def cp_gonder(self, sk, veri, zaman=2.0):
        """Kalıcı CP soketinden gönderir; sıra numarası eşleşen yanıtı bekler. UPF'in araya giren isteklerine
        (Heartbeat Request) yanıt verip ayıklar; böylece dernek düşmez ve yanıt karışmaz."""
        _, seq = pfcp.baslik_seq(veri)
        sk.sendto(veri, (self.adres, self.port))
        son = time.time() + zaman
        while time.time() < son:
            sk.settimeout(max(0.05, son - time.time()))
            try:
                d, kim = sk.recvfrom(65535)
            except socket.timeout:
                return None
            tip, rseq = pfcp.baslik_seq(d)
            if tip == pfcp.HEARTBEAT_REQ:
                t, ies = pfcp.sablon("heartbeat", {"zaman": self.zaman} if self.zaman else {})
                sk.sendto(pfcp.mesaj_kodla(pfcp.HEARTBEAT_RESP, ies, rseq or 0), kim)
                continue
            if rseq == seq:
                return d
        return None

    def saglik(self, zaman=1.5):
        """Heartbeat'e yanıt var mı? Önce geçici soketten, olmazsa (dernekli) CP adresinden dener."""
        tip, ies = pfcp.sablon("heartbeat", {"zaman": self.zaman} if self.zaman else {})
        y = self.gonder(pfcp.mesaj_kodla(tip, ies, 0xFFFFF0), zaman)
        if bool(y) and len(y) > 1 and y[1] == pfcp.HEARTBEAT_RESP:
            return True
        k = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            k.bind((self.cp_adres, 8805))
            y = self.cp_gonder(k, pfcp.mesaj_kodla(tip, ies, 0xFFFFF1), zaman)
            return bool(y) and y[1] == pfcp.HEARTBEAT_RESP
        except OSError:
            return False
        finally:
            k.close()

    def rapor(self):
        """Süreç öldüyse ASan/assert raporu + sınıflandırma."""
        metin = ""
        for f in sorted(glob.glob(os.path.join(self.dizin, "asan.*"))):
            metin += open(f, errors="replace").read()
        try:
            out = open(os.path.join(self.dizin, "nf.out"), errors="replace").read()
            metin += "\n" + out[-20000:]
        except OSError:
            pass
        b = siniflandirici.siniflandir(metin)
        return b, metin

    def dizi_calistir(self, dizi, taze=True):
        """dizi: adım listesi (pfcp.adim_kodla biçimi). Her adım: gönderilen mesaj, yanıt özeti.
        Sonuç: {durum: temiz|cokme|kilitlenme|baslatilamadi, adimlar:[...], siniflandirma?, ozet?}"""
        if taze or not self.yasiyor():
            if not self.baslat():
                return {"durum": "baslatilamadi", "nf_cikti": open(os.path.join(self.dizin, "nf.out"), errors="replace").read()[-1500:]}
        durum, adimlar = {}, []
        soketler = {}

        def soket(cp):
            # Her CP eşi (SMF) kendi adresine bağlı kalıcı bir soket; Node ID bu adresle aynıdır. İkinci eş ("cp")
            # dernek kapma / eşler arası oturum karışması senaryoları için (27 Kasım d20: tek soketle denenemedi).
            if cp not in soketler:
                k = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                try:
                    k.bind((cp, 8805))
                except OSError:
                    k.bind((cp, 0))
                soketler[cp] = k
            return soketler[cp]
        for i, adim in enumerate(dizi[:40]):
            cp = adim.get("cp") or self.cp_adres
            if self.zaman and adim.get("sablon") in ("heartbeat", "assoc_setup"):
                adim = dict(adim, parametre=dict({"zaman": self.zaman}, **(adim.get("parametre") or {})))
            if not (isinstance(cp, str) and cp.startswith("127.")):
                adimlar.append({"adim": i, "hata": "cp yalnız 127.x yerel adres olabilir"}); continue
            if adim.get("sablon") == "gtpu":
                # N3 kullanıcı düzlemi: yalnız kendi UPF'imizin GTP-U adresine (self.adres:2152), eşin adresinden
                ds = durum.setdefault(cp, {})
                try:
                    gp = adim.get("parametre") or {}
                    ot = ds.get("teid")
                    if gp.get("teid_pdr") is not None:          # belirli bir PDR'ın (Created PDR) TEID'i
                        ot = (ds.get("teidler") or {}).get(int(gp["teid_pdr"]))
                        if ot is None:
                            raise ValueError("teid_pdr=%s: bu PDR için Created PDR TEID'i yok (var olanlar: %s)" % (
                                gp["teid_pdr"], sorted((ds.get("teidler") or {}).keys())))
                    veri = gtpu.kodla(gp, oturum_teid=ot, upf_adres=self.adres,
                                      ue_ip=ds.get("ue_ip", "10.45.0.2"), seq=self.seq & 0xffff)
                except (ValueError, TypeError, OSError, struct.error) as e:
                    adimlar.append({"adim": i, "sablon": "gtpu", "hata": "kodlama: %s" % e}); continue
                if adim.get("kes") is not None:
                    veri = veri[:int(adim["kes"])]
                self.seq += 1
                g = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                try:
                    g.bind((cp, 0))
                    g.settimeout(min(0.5, self.yanit_zaman))
                    g.sendto(veri, (self.adres, gtpu.GTPU_PORT))
                    try:
                        y = g.recv(65535)
                    except socket.timeout:
                        y = None
                finally:
                    g.close()
                adimlar.append({"adim": i, "sablon": "gtpu", "cp": cp, "bayt": len(veri), "yanit": gtpu.coz(y)})
                time.sleep(0.15)
                if not self.yasiyor():
                    break
                continue
            # mantık kâhini bağlantısı: "seid": "es:<adres>" = o eşin son UP SEID'i (eşler arası senaryolar)
            adim = _kahin_pfcp.cozumle_seid(adim, durum)
            try:
                veri = pfcp.adim_kodla(adim, self.seq, durum.setdefault(cp, {}), cp)
            except (ValueError, KeyError, TypeError) as e:
                adimlar.append({"adim": i, "hata": "kodlama: %s" % e}); continue
            self.seq += 1
            y = self.cp_gonder(soket(cp), veri, float(adim.get("bekle", min(1.5, self.yanit_zaman))))
            ozet = pfcp.mesaj_coz(y) if y else {"yanit": "yok"}
            if y and ozet.get("up_seid"):
                durum[cp]["up_seid"] = ozet["up_seid"]
            if y and ozet.get("teidler"):
                durum[cp]["teid"] = ozet["teidler"][0]["teid"]
                durum[cp]["teidler"] = {t["pdr_id"]: t["teid"] for t in ozet["teidler"]}
            if adim.get("sablon") == "sess_est":
                durum[cp]["ue_ip"] = (adim.get("parametre") or {}).get("ue_ip", "10.45.0.2")
            adimlar.append({"adim": i, "sablon": adim.get("sablon"), "cp": cp, "bayt": len(veri), "yanit": ozet,
                            "istek": _kahin_pfcp.istek_ozet(veri)})
            time.sleep(0.15)
            if not self.yasiyor():
                break
        for k in soketler.values():
            k.close()
        time.sleep(0.8)
        if not self.yasiyor():
            b, metin = self.rapor()
            return {"durum": "cokme", "adimlar": adimlar, "siniflandirma": {k: b.get(k) for k in (
                "hata_sinifi", "kategori", "erisim", "suclu_cerceve", "kaynak_konum", "iddia_kosulu", "cerceveler")},
                "ozet": "\n".join(l for l in metin.splitlines() if "ERROR" in l or "SUMMARY" in l or "FATAL" in l or " #" in l)[:3000]}
        if not getattr(self, "hb_destek", True):
            # Bu sürüm derneksiz Heartbeat'e yanıt vermiyor: kilitlenme zaten ayırt edilemez; 3 sn'lik sağlık beklemesi
            # her dizide boşa gidiyordu (28 Kasım ölçümü: dizi başına 4,5 sn'nin 3 sn'si).
            return {"durum": "temiz", "adimlar": adimlar, "not": "süreç yaşıyor; bu sürüm derneksiz Heartbeat'e yanıt vermiyor"}
        if not self.saglik(3.0):
            if getattr(self, "hb_destek", True):
                return {"durum": "kilitlenme", "adimlar": adimlar, "ozet": "süreç yaşıyor ama Heartbeat'e yanıt yok"}
            return {"durum": "temiz", "adimlar": adimlar, "not": "süreç yaşıyor; bu sürüm derneksiz Heartbeat'e yanıt vermiyor"}
        return {"durum": "temiz", "adimlar": adimlar}
