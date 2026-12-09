"""Mantık kanıt kapısı (K1m): bir kural ihlali TAZE süreçte 2/2 yeniden üretilirse "bulundu".

Çökme kapısı K1c'nin mantık karşılığıdır. Bir dizinin ilk koşumundaki ihlal imzaları (kural + dizideki yer + mesaj)
aynı dizi iki kez taze süreçle yeniden oynatıldığında da çıkmalıdır. Yalnız ortak imzalar bulgudur; biri bile
tekrarlanmazsa o ihlal "elendi:K1m" olur (zamanlama, yarış ya da adaptör belirsizliği olabilir).

Kapı model kullanmaz; karar yalnız kayıtlı diziden ve kurallardan çıkar. 'bulundu' bir kural ihlalinin yeniden
üretilebilir KANITIDIR; etkinin değerlendirilmesi (gerçek zafiyet mi, yapılandırma mı) ayrı ve insana aittir.
"""
from __future__ import annotations

from typing import Any, Callable

from . import pfcp_adaptor
from .motor import Kahin, Sonuc


def pfcp_degerlendir(kahin: Kahin, dizi: list[dict], sonuc: dict, dizi_id: str = "d",
                     varsayilan_cp: str = "127.0.0.8") -> tuple[Sonuc, dict]:
    olaylar, bilgi = pfcp_adaptor.olaylar(dizi, sonuc, dizi_id, varsayilan_cp)
    return kahin.degerlendir(olaylar), bilgi


def mantik_kapisi(calistir: Callable[[list[dict]], dict], dizi: list[dict], kahin: Kahin, ilk: dict | None = None,
                  tekrar: int = 2, dizi_id: str = "d", varsayilan_cp: str = "127.0.0.8") -> dict[str, Any]:
    """calistir(dizi) -> nf sonucu (TAZE süreçle; ör. lambda d: nf.dizi_calistir(d, taze=True)).
    ilk: daha önce alınmış ilk koşum sonucu (yoksa burada koşulur)."""
    if ilk is None:
        ilk = calistir(dizi)
    s0, b0 = pfcp_degerlendir(kahin, dizi, ilk, dizi_id, varsayilan_cp)
    k: dict[str, Any] = {"dizi_id": dizi_id, "tur": "mantik", "ilk": {"durum": ilk.get("durum"), "kahin": s0.sozluk(),
                                                                     "atlanan": b0["atlanan"]}, "asamalar": []}
    if not s0.ihlaller:
        k["karar"] = "ihlal-yok"
        return k
    if ilk.get("durum") == "baslatilamadi":
        k["karar"] = "belirsiz:baslatilamadi"
        return k
    ortak = set(s0.imzalar)
    tekrarlar = []
    for _ in range(max(1, tekrar)):
        r = calistir(dizi)
        s, _b = pfcp_degerlendir(kahin, dizi, r, dizi_id, varsayilan_cp)
        tekrarlar.append({"durum": r.get("durum"), "imzalar": sorted(s.imzalar)})
        ortak &= s.imzalar
    k["tekrarlar"] = tekrarlar
    n = len(tekrarlar)
    if ortak:
        k["asamalar"].append({"K1m": "%d ihlal taze süreçte %d/%d yeniden üretildi: %s" % (len(ortak), n, n, ", ".join(sorted(ortak)))})
        k["karar"] = "bulundu"
    else:
        k["asamalar"].append({"K1m": "ilk koşumdaki ihlal(ler) taze süreçte %d/%d tekrarlanmadı: %s" % (
            n, n, "; ".join(",".join(t["imzalar"]) or "ihlal yok" for t in tekrarlar))})
        k["karar"] = "elendi:K1m"
    k["ihlaller"] = [i.sozluk() for i in s0.ihlaller if i.imza in ortak]
    durumlar = {t["durum"] for t in tekrarlar} | {ilk.get("durum")}
    if durumlar - {"temiz"}:
        k["asamalar"].append({"not": "süreç durumu her koşumda 'temiz' değil: %s (çökme kapıları ayrıca bakar)" % sorted(
            d for d in durumlar if d)})
    return k


def olay_kapisi(kos: Callable[[Any], list], senaryo: Any, kahin: Kahin, ilk: list | None = None,
                tekrar: int = 2) -> dict[str, Any]:
    """Protokolden bağımsız K1m: kos(senaryo) TAZE süreçle koşup olay listesi döndürür (SBI, NAS ...).
    İlk koşum + `tekrar` taze koşumda ortak ihlal imzası varsa "bulundu"."""
    s0 = kahin.degerlendir(ilk if ilk is not None else kos(senaryo))
    if not s0.ihlaller:
        return {"tur": "mantik", "karar": "ihlal-yok", "ilk": s0.sozluk()}
    ortak = set(s0.imzalar)
    tekrarlar = []
    for _ in range(max(1, tekrar)):
        s = kahin.degerlendir(kos(senaryo))
        tekrarlar.append(sorted(s.imzalar))
        ortak &= s.imzalar
    n = len(tekrarlar)
    return {"tur": "mantik", "karar": "bulundu" if ortak else "elendi:K1m", "ilk": s0.sozluk(), "tekrarlar": tekrarlar,
            "asamalar": [{"K1m": ("%d ihlal taze süreçte %d/%d yeniden üretildi: %s" % (len(ortak), n, n, ", ".join(sorted(ortak))))
                          if ortak else "ilk koşumdaki ihlal(ler) taze süreçte tekrarlanmadı"}],
            "ihlaller": [i.sozluk() for i in s0.ihlaller if i.imza in ortak]}
