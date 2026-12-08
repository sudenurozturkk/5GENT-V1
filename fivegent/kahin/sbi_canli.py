#!/usr/bin/env python3
"""Canlı NRF'e karşı SBI mantık taraması (modelsiz): Open5GS NRF'i yerelde (127.0.0.10) TAZE başlatır, NF kaydı / keşif
dizilerini iki istemciden gönderir, mantık kâhininden geçirir; ihlal varsa K1m (taze süreçte 2/2).

--mtls: geçici bir CA ve sertifikalar üretir (yalnız koşum dizininde), NRF'i verify_client ile başlatır; istemci kimliği
sertifika CN'idir ve K-SBI-02 uygulanır. --mtls yoksa h2c (TLS'siz) ve kimlik = kaynak adres.
Kapsam: yalnız bu kum havuzunda kendi başlattığımız süreç; gerçek ağa dokunulmaz.

Kullanım: python3 fivegent/kahin/sbi_canli.py --ikili <open5gs-nrfd> --calisma /tmp/sbi [--mtls]
"""
import argparse
import json
import os
import signal
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.kahin import sbi_adaptor                 # noqa: E402
from fivegent.kahin.kapi import olay_kapisi            # noqa: E402
from fivegent.kahin.motor import Kahin                 # noqa: E402

ID_A = "aaaaaaaa-0000-4000-8000-00000000000a"
ID_B = "bbbbbbbb-0000-4000-8000-00000000000b"
ID_X = "cccccccc-0000-4000-8000-00000000000c"


def sondaj_dizileri():
    udm = {"nfType": "UDM", "ipv4Addresses": ["127.0.0.21"], "allowedNfTypes": ["AMF"]}
    ausf_a = {"nfType": "AUSF", "ipv4Addresses": ["127.0.0.21"]}
    return [
        ("kontrol-kayit-kesif-silme", ["kontrol"], [
            {"islem": "NFRegister", "istemci": "A", "nf_instance_id": ID_A, "profil": ausf_a},
            {"islem": "NFDiscover", "istemci": "B", "sorgu": {"target-nf-type": "AUSF", "requester-nf-type": "AMF"}},
            {"islem": "NFUpdate", "istemci": "A", "nf_instance_id": ID_A},
            {"islem": "NFDeregister", "istemci": "A", "nf_instance_id": ID_A}]),
        ("kesif-izin-listesi", ["K-SBI-01"], [
            {"islem": "NFRegister", "istemci": "A", "nf_instance_id": ID_X, "profil": udm},
            {"islem": "NFDiscover", "istemci": "B", "sorgu": {"target-nf-type": "UDM", "requester-nf-type": "SMF"}},
            {"islem": "NFDiscover", "istemci": "B", "sorgu": {"target-nf-type": "UDM", "requester-nf-type": "AMF"}}]),
        ("kesif-izin-guncelleme-sonrasi", ["K-SBI-01"], [
            {"islem": "NFRegister", "istemci": "A", "nf_instance_id": ID_X, "profil": dict(udm, allowedNfTypes=["AMF", "SMF"])},
            {"islem": "NFRegister", "istemci": "A", "nf_instance_id": ID_X, "profil": udm},
            {"islem": "NFDiscover", "istemci": "B", "sorgu": {"target-nf-type": "UDM", "requester-nf-type": "SMF"}}]),
        ("baskasinin-profilini-yazma", ["K-SBI-02"], [
            {"islem": "NFRegister", "istemci": "A", "nf_instance_id": ID_A, "profil": ausf_a},
            {"islem": "NFRegister", "istemci": "B", "nf_instance_id": ID_A,
             "profil": {"nfType": "AUSF", "ipv4Addresses": ["127.0.0.22"]}}]),
        ("baskasinin-profilini-guncelleme", ["K-SBI-02"], [
            {"islem": "NFRegister", "istemci": "A", "nf_instance_id": ID_A, "profil": ausf_a},
            {"islem": "NFUpdate", "istemci": "B", "nf_instance_id": ID_A,
             "yama": [{"op": "replace", "path": "/ipv4Addresses", "value": ["127.0.0.22"]}]}]),
        ("baskasinin-profilini-silme", ["K-SBI-02"], [
            {"islem": "NFRegister", "istemci": "A", "nf_instance_id": ID_A, "profil": ausf_a},
            {"islem": "NFDeregister", "istemci": "B", "nf_instance_id": ID_A}]),
        ("kontrol-kendi-profili", ["kontrol"], [
            {"islem": "NFRegister", "istemci": "B", "nf_instance_id": ID_B, "profil": {"nfType": "AMF", "ipv4Addresses": ["127.0.0.22"]}},
            {"islem": "NFUpdate", "istemci": "B", "nf_instance_id": ID_B},
            {"islem": "NFDeregister", "istemci": "B", "nf_instance_id": ID_B}]),
    ]


def sertifikalar(dizin):
    """Geçici CA + sunucu (127.0.0.10) + iki istemci sertifikası. Yalnız koşum dizininde kalır."""
    os.makedirs(dizin, exist_ok=True)

    def o(*k):
        subprocess.run(["openssl", *k], check=True, capture_output=True, cwd=dizin)
    o("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "ca.key", "-out", "ca.crt", "-days", "2", "-subj", "/CN=5gent-test-ca")
    for ad, cn, san in (("nrf", "nrf", "IP:127.0.0.10"), ("a", "nf-a", "URI:urn:uuid:" + ID_A), ("b", "nf-b", "URI:urn:uuid:" + ID_B)):
        open(os.path.join(dizin, ad + ".ext"), "w").write("subjectAltName=%s\n" % san)
        o("req", "-newkey", "rsa:2048", "-nodes", "-keyout", ad + ".key", "-out", ad + ".csr", "-subj", "/CN=" + cn)
        o("x509", "-req", "-in", ad + ".csr", "-CA", "ca.crt", "-CAkey", "ca.key", "-CAcreateserial", "-out", ad + ".crt",
          "-days", "2", "-extfile", ad + ".ext")
    return {k: os.path.join(dizin, k) for k in ("ca.crt", "nrf.crt", "nrf.key", "a.crt", "a.key", "b.crt", "b.key")}


class CanliNRF:
    def __init__(self, ikili, dizin, adres="127.0.0.10", port=7777, sertifika=None):
        self.ikili, self.dizin, self.adres, self.port, self.sert = ikili, dizin, adres, port, sertifika
        self.p = None
        os.makedirs(dizin, exist_ok=True)

    @property
    def taban(self):
        return "%s://%s:%d" % ("https" if self.sert else "http", self.adres, self.port)

    def yaml(self):
        y = "logger:\n  file:\n    path: %s/nrf.log\nglobal:\n  max:\n    ue: 64\n" % self.dizin
        y += "nrf:\n"
        if self.sert:              # Open5GS: TLS ayarı NF bölümünün altındaki default.tls'tedir (lib/sbi/context.c)
            y += ("  default:\n    tls:\n      server:\n        scheme: https\n        private_key: %s\n        cert: %s\n"
                  "        verify_client: true\n        verify_client_cacert: %s\n      client:\n        scheme: https\n"
                  "        cacert: %s\n" % (self.sert["nrf.key"], self.sert["nrf.crt"], self.sert["ca.crt"], self.sert["ca.crt"]))
        y += ("  serving:\n    - plmn_id:\n        mcc: 999\n        mnc: 70\n  sbi:\n    server:\n"
              "      - address: %s\n        port: %d\n" % (self.adres, self.port))
        return y

    def baslat(self, bekle=8.0):
        self.durdur()
        yol = os.path.join(self.dizin, "nrf.yaml")
        open(yol, "w").write(self.yaml())
        env = {"PATH": "/usr/bin:/bin", "ASAN_OPTIONS": "detect_leaks=0:log_path=%s/asan" % self.dizin,
               "UBSAN_OPTIONS": "print_stacktrace=1:halt_on_error=1"}
        self.p = subprocess.Popen([self.ikili, "-c", yol], stdout=open(os.path.join(self.dizin, "nrf.out"), "w"),
                                  stderr=subprocess.STDOUT, env=env, start_new_session=True)
        t = time.time()
        while time.time() - t < bekle:
            if self.p.poll() is not None:
                return False
            try:
                if "initialize...done" in open(os.path.join(self.dizin, "nrf.out"), errors="replace").read():
                    time.sleep(0.3)
                    return True
            except OSError:
                pass
            time.sleep(0.2)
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


def istemciler(sert):
    if sert:
        return {"A": {"kaynak": "127.0.0.21", "kimlik": "nf-a", "cert": sert["a.crt"], "key": sert["a.key"]},
                "B": {"kaynak": "127.0.0.22", "kimlik": "nf-b", "cert": sert["b.crt"], "key": sert["b.key"]}}
    return {"A": {"kaynak": "127.0.0.21", "kimlik": "127.0.0.21"}, "B": {"kaynak": "127.0.0.22", "kimlik": "127.0.0.22"}}


def dizi_kos(nrf, dizi, ad="d"):
    """TAZE NRF ile diziyi koşar -> (olaylar, durum)."""
    if not nrf.baslat():
        return [], "baslatilamadi"
    ist = istemciler(nrf.sert)
    out = []
    try:
        for i, adim in enumerate(dizi):
            c = ist[adim.get("istemci", "A")]
            y, u, b, g = sbi_adaptor.istek_kur(adim, nrf.taban)
            durum, govde = sbi_adaptor.curl_gonder(y, u, b, g, c, cacert=(nrf.sert or {}).get("ca.crt"))
            out.append(sbi_adaptor.olay_kur(adim, c["kimlik"], durum, govde, "%s/adim%d" % (ad, i)))
            if not nrf.yasiyor():
                break
        return out, "temiz" if nrf.yasiyor() else "cokme"
    finally:
        nrf.durdur()


def main():
    ap = argparse.ArgumentParser(description="Canlı NRF'e karşı SBI mantık taraması (mantık kâhini + K1m)")
    ap.add_argument("--ikili", required=True)
    ap.add_argument("--calisma", required=True)
    ap.add_argument("--mtls", action="store_true")
    ap.add_argument("--etiket", default="")
    a = ap.parse_args()
    os.makedirs(a.calisma, exist_ok=True)
    sert = sertifikalar(os.path.join(a.calisma, "tls")) if a.mtls else None
    nrf = CanliNRF(a.ikili, os.path.join(a.calisma, "nrf"), sertifika=sert)
    kahin = Kahin(protokoller=["SBI"], yapilandirma={"sbi_istemci_dogrulama": bool(sert)})
    sonuclar, t = [], time.time()
    for ad, beklenen, dizi in sondaj_dizileri():
        ol, durum = dizi_kos(nrf, dizi, ad)
        s = kahin.degerlendir(ol)
        k = {"ad": ad, "beklenen": beklenen, "durum": durum,
             "yanitlar": ["%s:%s:%s" % (o.mesaj, o.es, o.ie.get("http_durum")) for o in ol], "kahin": s.ozet()}
        if s.ihlaller:
            k["kapi"] = olay_kapisi(lambda d: dizi_kos(nrf, d, ad)[0], dizi, kahin, ilk=ol)
        sonuclar.append(k)
        print("%-34s %-7s %-70s %s" % (ad, durum, " ".join(k["yanitlar"])[:70], (k.get("kapi") or {}).get("karar", s.ozet())), flush=True)
    ozet = {"etiket": a.etiket, "mtls": bool(sert), "tarih": time.strftime("%Y-%m-%d %H:%M"), "sure_sn": round(time.time() - t),
            "bulundu": [x["ad"] for x in sonuclar if (x.get("kapi") or {}).get("karar") == "bulundu"], "sonuclar": sonuclar}
    json.dump(ozet, open(os.path.join(a.calisma, "sbi_canli.json"), "w"), ensure_ascii=False, indent=1)
    print("bulundu: %s (%d sn)" % (ozet["bulundu"] or "yok", ozet["sure_sn"]))


if __name__ == "__main__":
    main()
