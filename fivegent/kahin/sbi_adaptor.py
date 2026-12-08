"""SBI adaptörü: NRF'e (Nnrf_NFManagement / Nnrf_NFDiscovery) giden HTTP/2 isteklerini kâhin olaylarına çevirir ve
curl ile gönderir (yalnız 127.0.0.x, kendi başlattığımız süreç).

DİZİ ADIMI (bildirimsel):
  {"islem": "NFRegister" | "NFUpdate" | "NFDeregister" | "NFDiscover", "istemci": "A",
   "nf_instance_id": "<uuid>", "profil": {...NFProfile...},            # NFRegister
   "yama": [{"op": "replace", "path": "/nfStatus", "value": "..."}],    # NFUpdate (JSON Patch)
   "sorgu": {"target-nf-type": "UDM", "requester-nf-type": "SMF"}}      # NFDiscover
İstemciler: {"A": {"kaynak": "127.0.0.21", "kimlik": "nf-a", "cert": ..., "key": ...}, ...}. mTLS yoksa kimlik = kaynak
adres (TLS'siz yapılandırmada NRF'in görebildiği tek ayırt edici).

OLAY: protokol "SBI", mesaj = islem, yon "hedefe", es = istemci kimliği, sonuc = 2xx -> "kabul", diğer -> "red",
bağlantı/zaman aşımı -> "yanitsiz". ie: nf_instance_id, nf_type, izinli_nf_turleri (allowedNfTypes), requester_nf_type,
target_nf_type, yanit_nf_instance_ids (keşif sonucu), http_durum, yetki_basligi (Authorization: Bearer var mı),
nrf_yonetim_kesif (NRF'in NFM/Disc hizmeti mi).
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import urllib.parse
from typing import Any

from .olay import Olay

ISLEMLER = ("NFRegister", "NFUpdate", "NFDeregister", "NFDiscover")


def istek_kur(adim: dict, taban: str) -> tuple[str, str, dict[str, str], bytes | None]:
    """(yöntem, url, başlıklar, gövde)"""
    islem = adim.get("islem")
    if islem not in ISLEMLER:
        raise ValueError("bilinmeyen SBI işlemi: %r (geçerli: %s)" % (islem, ", ".join(ISLEMLER)))
    nid = adim.get("nf_instance_id") or ""
    nfm = "%s/nnrf-nfm/v1/nf-instances/%s" % (taban, urllib.parse.quote(nid))
    if islem == "NFRegister":
        profil = dict(adim.get("profil") or {})
        profil.setdefault("nfInstanceId", nid)
        profil.setdefault("nfStatus", "REGISTERED")
        return "PUT", nfm, {"Content-Type": "application/json"}, json.dumps(profil).encode()
    if islem == "NFUpdate":
        yama = adim.get("yama") or [{"op": "replace", "path": "/nfStatus", "value": "REGISTERED"}]
        return "PATCH", nfm, {"Content-Type": "application/json-patch+json"}, json.dumps(yama).encode()
    if islem == "NFDeregister":
        return "DELETE", nfm, {}, None
    sorgu = urllib.parse.urlencode(adim.get("sorgu") or {})
    return "GET", "%s/nnrf-disc/v1/nf-instances?%s" % (taban, sorgu), {}, None


def olay_kur(adim: dict, es: str, durum: int | None, govde: bytes, kaynak: str | None = None) -> Olay:
    islem = adim["islem"]
    profil = adim.get("profil") or {}
    ie: dict[str, Any] = {"yetki_basligi": bool((adim.get("basliklar") or {}).get("Authorization")),
                          "nrf_yonetim_kesif": True}
    if adim.get("nf_instance_id"):
        ie["nf_instance_id"] = adim["nf_instance_id"]
    if profil.get("nfType"):
        ie["nf_type"] = profil["nfType"]
    if islem in ("NFRegister", "NFUpdate") and "allowedNfTypes" in profil:
        ie["izinli_nf_turleri"] = list(profil["allowedNfTypes"])
    sorgu = adim.get("sorgu") or {}
    for k in ("requester-nf-type", "target-nf-type"):
        if sorgu.get(k):
            ie[k.replace("-", "_")] = sorgu[k]
    if durum is not None:
        ie["http_durum"] = durum
    if islem == "NFDiscover" and durum is not None and 200 <= durum < 300:
        try:
            ie["yanit_nf_instance_ids"] = [x.get("nfInstanceId") for x in json.loads(govde or b"{}").get("nfInstances") or []]
        except (ValueError, AttributeError):
            ie["yanit_nf_instance_ids"] = None
    sonuc = "yanitsiz" if durum is None else ("kabul" if 200 <= durum < 300 else "red")
    return Olay(protokol="SBI", mesaj=islem, yon="hedefe", es=es, ie=ie, sonuc=sonuc, kaynak=kaynak)


def curl_gonder(yontem: str, url: str, basliklar: dict[str, str], govde: bytes | None, istemci: dict,
                cacert: str | None = None, zaman: float = 5.0) -> tuple[int | None, bytes]:
    """curl ile HTTP/2 isteği. https ise --http2 + (varsa) istemci sertifikası; http ise h2c (prior knowledge)."""
    host = urllib.parse.urlparse(url).hostname or ""
    if not host.startswith("127."):
        raise ValueError("SBI hedefi yalnız 127.x olabilir: %s" % host)
    with tempfile.TemporaryDirectory() as d:
        cikti = os.path.join(d, "govde")
        k = ["curl", "-s", "-o", cikti, "-w", "%{http_code}", "-X", yontem, "--max-time", str(zaman)]
        k += ["--http2"] if url.startswith("https") else ["--http2-prior-knowledge"]
        if istemci.get("kaynak"):
            k += ["--interface", istemci["kaynak"]]
        if cacert:
            k += ["--cacert", cacert]
        if istemci.get("cert"):
            k += ["--cert", istemci["cert"], "--key", istemci["key"]]
        for a, v in basliklar.items():
            k += ["-H", "%s: %s" % (a, v)]
        if govde is not None:
            gyol = os.path.join(d, "istek")
            open(gyol, "wb").write(govde)
            k += ["--data-binary", "@" + gyol]
        r = subprocess.run(k + [url], capture_output=True, text=True, timeout=zaman + 5)
        kod = r.stdout.strip()
        if not kod.isdigit() or kod == "000":
            return None, b""
        return int(kod), open(cikti, "rb").read() if os.path.exists(cikti) else b""
