"""Bildirimsel kural tanımları: her kural bir TÜR (genel denetleyici) + parametreler + 3GPP atıfı.

Kural kümesi `kurallar.json` dosyasındadır; kod yalnız genel denetleyici türlerini (TURLER) bilir. Yeni bir kural çoğunlukla
yalnız JSON ekleyerek yazılır. Her atıf {belge, madde, surum, dogrulama} taşır: dogrulama "dogrulandi" ise madde metni
belirtilen sürümde okunmuştur; "dogrulanmadi" ise madde numarası ya da içerik teyit edilmemiştir; "beklenti" ise
3GPP metni bu davranışı açıkça yasaklamaz, kural bir güvenlik beklentisidir (rapor bunu ayrıca söyler).

FİLTRE biçimi (bir olayın kurala uyup uymadığı):
  {"protokol": "PFCP", "mesaj": "Session Modification Request" | [..], "yon": "hedefe", "sonuc": "kabul" | [..],
   "ie": {"alan": değer | [değerler] | {"yok": true} | {"var": true} | {"degil": [..]}}}
Belirtilmeyen anahtar her şeye uyar. Mesaj adları ad_normal ile karşılaştırılır.

KAPSAM: olayları hangi bağlamda gruplayacağını söyler: "ue" | "es" | "ie:<alan>" | "hepsi".
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

from .olay import Olay, ad_normal

TURLER = ("once_gerekli", "yasak_deger", "korumasiz_kabul", "artan_sayac", "sonra_yasak", "sahiplik",
          "red_sonrasi_tutarlilik", "izin_listesi", "benzersiz_kimlik")
DOGRULAMA = ("dogrulandi", "dogrulanmadi", "beklenti")
_KURAL_DOSYASI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kurallar.json")


class KuralHatasi(ValueError):
    pass


@dataclass(frozen=True)
class Atif:
    belge: str          # ör. "3GPP TS 33.512"
    madde: str          # ör. "4.2.2.3.2"
    surum: str          # okunan sürüm, ör. "V19.1.0 (ETSI TS 133 512, 2026-07)"
    dogrulama: str      # dogrulandi | dogrulanmadi | beklenti
    ozet: str = ""      # maddenin ilgili cümlesinin kısa Türkçe özeti (birebir alıntı değil)

    def __post_init__(self) -> None:
        if self.dogrulama not in DOGRULAMA:
            raise KuralHatasi("atıf doğrulama alanı geçersiz: %r" % self.dogrulama)

    def metin(self) -> str:
        isaret = {"dogrulandi": "", "dogrulanmadi": " [doğrulanmadı]", "beklenti": " [3GPP açık yasak değil; güvenlik beklentisi]"}
        return "%s §%s (%s)%s" % (self.belge, self.madde, self.surum, isaret[self.dogrulama])


@dataclass(frozen=True)
class Kural:
    id: str
    ad: str
    protokol: str
    tur: str
    aciklama: str
    parametre: dict[str, Any]
    atiflar: tuple[Atif, ...]
    onem: str = "yuksek"                 # yuksek | orta | dusuk (yalnız raporlama)
    yapilandirma_izni: str | None = None  # bu anahtar yapılandırmada true ise kural ihlal saymaz
    yapilandirma_gerekli: str | None = None  # kural YALNIZ bu anahtar yapılandırmada true ise uygulanır (ör. mTLS açık)
    notlar: str = ""

    def __post_init__(self) -> None:
        if self.tur not in TURLER:
            raise KuralHatasi("%s: bilinmeyen tür %r" % (self.id, self.tur))
        if not self.atiflar:
            raise KuralHatasi("%s: her kural en az bir 3GPP atfı taşımalı" % self.id)
        gerekli = {"once_gerekli": ("hedef", "gerekli"), "yasak_deger": ("hedef", "alan", "yasak"),
                   "korumasiz_kabul": ("hedef", "koruma_alani", "korumasiz_deger", "istisna_once", "guvenli_baslangic"),
                   "artan_sayac": ("hedef", "sayac"), "sonra_yasak": ("tetik", "yasak"),
                   "sahiplik": ("kurucu", "kurucu_anahtar", "erisim", "erisim_anahtar"),
                   "red_sonrasi_tutarlilik": ("hedef", "bozucu", "imza_alani"),
                   "izin_listesi": ("kurucu", "kurucu_anahtar", "izin_alani", "hedef", "istek_alani", "sonuc_listesi_alani"),
                   "benzersiz_kimlik": ("kurucu", "kurucu_anahtar", "erisim", "erisim_anahtar", "liste_alani")}[self.tur]
        eksik = [k for k in gerekli if k not in self.parametre]
        if eksik:
            raise KuralHatasi("%s (%s): parametre eksik: %s" % (self.id, self.tur, ", ".join(eksik)))


def _uyar_deger(beklenen: Any, gercek: Any) -> bool:
    if isinstance(beklenen, dict):
        if beklenen.get("yok"):
            return gercek is None
        if beklenen.get("var"):
            return gercek is not None
        if "degil" in beklenen:
            return gercek is not None and gercek not in beklenen["degil"]
        raise KuralHatasi("bilinmeyen IE koşulu: %s" % beklenen)
    if isinstance(beklenen, list):
        return gercek in beklenen
    return gercek == beklenen


def filtre_uyar(f: dict[str, Any] | None, o: Olay) -> bool:
    if not f:
        return True
    if "protokol" in f and ad_normal(f["protokol"]) != ad_normal(o.protokol):
        return False
    if "mesaj" in f:
        m = f["mesaj"] if isinstance(f["mesaj"], list) else [f["mesaj"]]
        if o.mesaj_n not in {ad_normal(x) for x in m}:
            return False
    if "yon" in f and o.yon != f["yon"]:
        return False
    if "sonuc" in f:
        s = f["sonuc"] if isinstance(f["sonuc"], list) else [f["sonuc"]]
        if o.sonuc not in s:
            return False
    for alan, beklenen in (f.get("ie") or {}).items():
        if not _uyar_deger(beklenen, o.ie.get(alan)):
            return False
    return True


def kapsam_anahtari(kapsam: str, o: Olay) -> Any:
    """Olayın bağlam anahtarı; alan yoksa None (o olay bu kural için değerlendirilemez)."""
    if kapsam == "hepsi":
        return "*"
    if kapsam == "ue":
        return o.ue
    if kapsam == "es":
        return o.es
    if kapsam.startswith("ie:"):
        return o.ie.get(kapsam[3:])
    raise KuralHatasi("bilinmeyen kapsam: %s" % kapsam)


def kural_sozlukten(d: dict[str, Any]) -> Kural:
    try:
        return Kural(id=d["id"], ad=d["ad"], protokol=d["protokol"], tur=d["tur"], aciklama=d["aciklama"],
                     parametre=dict(d.get("parametre") or {}), atiflar=tuple(Atif(**a) for a in d["atiflar"]),
                     onem=d.get("onem", "yuksek"), yapilandirma_izni=d.get("yapilandirma_izni"),
                     yapilandirma_gerekli=d.get("yapilandirma_gerekli"), notlar=d.get("notlar", ""))
    except KeyError as e:
        raise KuralHatasi("kural %s: alan eksik: %s" % (d.get("id", "?"), e)) from None
    except TypeError as e:
        raise KuralHatasi("kural %s: %s" % (d.get("id", "?"), e)) from None


def kurallari_yukle(yol: str | None = None) -> list[Kural]:
    with open(yol or _KURAL_DOSYASI, encoding="utf-8") as f:
        veri = json.load(f)
    kurallar = [kural_sozlukten(d) for d in veri["kurallar"]]
    kimlikler = [k.id for k in kurallar]
    if len(set(kimlikler)) != len(kimlikler):
        raise KuralHatasi("yinelenen kural kimliği")
    return kurallar
