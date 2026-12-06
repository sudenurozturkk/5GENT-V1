"""Kaynak tipi paketleri (`tipler/*.json`): hata sınıfı oyun kitabı + bakış açısı ekleri + harness ipuçları.
Profil `"tipler": [...]` ile hangi paketlerin geçerli olduğunu söyler; roller buna göre özelleşir."""
import json
import os

_DIZIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tipler")


def yukle(adlar):
    paketler = []
    for ad in adlar or []:
        yol = os.path.join(_DIZIN, ad + ".json")
        if os.path.exists(yol):
            paketler.append(json.load(open(yol)))
    return paketler


def rol_metni(paketler, rol):
    """Rolün sistem istemine eklenecek tipe özgü metin (kısa tutulur)."""
    if not paketler:
        return ""
    s = ["", "BU HEDEFİN KAYNAK TİPLERİ ve OYUN KİTABI (bilinen hata sınıfları; körü körüne değil, kaynağa bakarak uygula):"]
    for p in paketler:
        s.append("* %s — %s" % (p["ad"], p["aciklama"]))
        for m in p.get("oyun_kitabi", []):
            s.append("  - " + m)
        if rol.startswith("uzman_"):
            b = rol.split("_")[1]
            if p.get("bakis_ekleri", {}).get(b):
                s.append("  > Bu tipte senin bakışın için: " + p["bakis_ekleri"][b])
        if rol in ("kanitci", "yamaci") and p.get("harness_ipuclari"):
            s.append("  > Harness: " + p["harness_ipuclari"])
    return "\n".join(s)


def ad_ipuclari(paketler):
    out = []
    for p in paketler:
        out += p.get("ad_ipuclari", [])
    return sorted(set(out))
