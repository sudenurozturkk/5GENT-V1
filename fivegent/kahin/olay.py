"""Mantık kâhininin girdisi: gözlenen mesaj dizisi (protokolden bağımsız olay kaydı).

Bir OLAY, sınanan ağ fonksiyonunun (UPF, AMF, ...) sınırında gözlenen tek bir mesajdır. Kâhin yalnız bu kayda bakar;
süreç içine bakmaz. Böylece aynı kural motoru PFCP canlı labının dizi kaydıyla da, AMF labının (NGAP/NAS) JSON satırı
kaydıyla da çalışır.

JSON SATIRI BİÇİMİ (her satır bir olay; NGAP/NAS adaptörleri bu biçimi yazar):
  {"protokol": "NAS-5GS",                  # "PFCP" | "NAS-5GS" | "NGAP" | başka bir protokol adı
   "mesaj": "Registration Accept",         # 3GPP mesaj adı (büyük/küçük harf ve boşluklar önemsiz)
   "yon": "hedeften",                      # "hedefe": sınanan NF'e gelen | "hedeften": sınanan NF'in gönderdiği
   "ue": "imsi-001010000000001",           # UE / abone bağlam anahtarı (PFCP'de boş bırakılabilir)
   "es": "gnb-1",                          # eş kimliği (PFCP'de CP Node ID / adres; NGAP'ta gNB kimliği)
   "zaman": 12.034,                        # saniye (göreli ya da Unix; yalnız sıralama için)
   "ie": {"nia": "NIA2", "nea": "NEA0"},   # çözülmüş IE'ler / başlık alanları (düz sözlük; değerler JSON skaler ya da liste)
   "sonuc": "kabul",                       # yalnız "hedefe" istekler için: "kabul" | "red" | "yanitsiz" | null (bilinmiyor)
   "kaynak": "d3/adim2"}                   # isteğe bağlı: ham kayıttaki yer (kanıt bağlantısı)
Zorunlu alanlar: protokol, mesaj, yon. Diğerleri isteğe bağlıdır; bir kuralın baktığı alan eksikse o kural o olayı
değerlendiremez ve bunu 'degerlendirilemedi' sayacında söyler (sessizce "ihlal yok" demez).

"sonuc" alanı ADAPTÖRÜN sorumluluğundadır: PFCP'de yanıt Cause = 1 -> "kabul"; NAS'ta ağın isteği işlediğini gösteren
gözlem (ör. Registration Request'ten sonra gelen Authentication Request ya da yanıtın kendisi) -> "kabul". Bu çıkarımın
nasıl yapıldığı adaptörün belgesinde yazılı olmalı; kâhin onu doğrulamaz.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Iterable, Iterator

YONLER = ("hedefe", "hedeften")
SONUCLAR = ("kabul", "red", "yanitsiz", None)


class OlayHatasi(ValueError):
    pass


def ad_normal(s: str) -> str:
    """Mesaj adlarını karşılaştırmak için: küçük harf, tek boşluk, tire/alt çizgi -> boşluk."""
    return " ".join(str(s).replace("-", " ").replace("_", " ").lower().split())


@dataclass
class Olay:
    protokol: str
    mesaj: str
    yon: str
    ue: str | None = None
    es: str | None = None
    zaman: float | None = None
    ie: dict[str, Any] = field(default_factory=dict)
    sonuc: str | None = None
    kaynak: str | None = None
    sira: int = -1          # dizideki yeri; motor atar

    def __post_init__(self) -> None:
        if not self.protokol or not isinstance(self.protokol, str):
            raise OlayHatasi("protokol boş olamaz")
        if not self.mesaj or not isinstance(self.mesaj, str):
            raise OlayHatasi("mesaj boş olamaz")
        if self.yon not in YONLER:
            raise OlayHatasi("yon %r geçersiz (geçerli: %s)" % (self.yon, ", ".join(YONLER)))
        if self.sonuc not in SONUCLAR:
            raise OlayHatasi("sonuc %r geçersiz (geçerli: kabul, red, yanitsiz, null)" % (self.sonuc,))
        if not isinstance(self.ie, dict):
            raise OlayHatasi("ie bir sözlük olmalı")

    @property
    def mesaj_n(self) -> str:
        return ad_normal(self.mesaj)

    def sozluk(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("sira", None)
        return {k: v for k, v in d.items() if v not in (None, {}) or k in ("protokol", "mesaj", "yon")}

    @classmethod
    def sozlukten(cls, d: dict[str, Any]) -> "Olay":
        if not isinstance(d, dict):
            raise OlayHatasi("olay bir JSON nesnesi olmalı")
        bilinen = {"protokol", "mesaj", "yon", "ue", "es", "zaman", "ie", "sonuc", "kaynak"}
        fazla = set(d) - bilinen
        if fazla:
            raise OlayHatasi("bilinmeyen alan(lar): %s" % ", ".join(sorted(fazla)))
        eksik = [k for k in ("protokol", "mesaj", "yon") if k not in d]
        if eksik:
            raise OlayHatasi("zorunlu alan(lar) eksik: %s" % ", ".join(eksik))
        z = d.get("zaman")
        return cls(protokol=d["protokol"], mesaj=d["mesaj"], yon=d["yon"],
                   ue=None if d.get("ue") is None else str(d["ue"]),
                   es=None if d.get("es") is None else str(d["es"]),
                   zaman=None if z is None else float(z), ie=dict(d.get("ie") or {}),
                   sonuc=d.get("sonuc"), kaynak=d.get("kaynak"))


def jsonl_oku(satirlar: Iterable[str]) -> list[Olay]:
    """JSON satırı akışını olaylara çevirir. Boş satır ve '#' ile başlayan satır atlanır. Hatalı satır açık hata verir
    (satır numarasıyla): yarım okunan bir kayıt sessizce 'ihlal yok' sonucuna dönüşmemeli."""
    out = []
    for n, s in enumerate(satirlar, 1):
        s = s.strip()
        if not s or s.startswith("#"):
            continue
        try:
            out.append(Olay.sozlukten(json.loads(s)))
        except (json.JSONDecodeError, OlayHatasi, TypeError, ValueError) as e:
            raise OlayHatasi("satır %d: %s" % (n, e)) from None
    return out


def jsonl_dosya_oku(yol: str) -> list[Olay]:
    with open(yol, encoding="utf-8") as f:
        return jsonl_oku(f)


def jsonl_yaz(olaylar: Iterable[Olay]) -> Iterator[str]:
    for o in olaylar:
        yield json.dumps(o.sozluk(), ensure_ascii=False, sort_keys=True)
