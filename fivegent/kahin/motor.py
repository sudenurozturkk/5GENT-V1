"""Mantık kâhini: gözlenen olay dizisi kurallara uydu mu?

Çökme kâhini (ASan/UBSan/assert) "süreç öldü mü?" diye sorar; bu kâhin "ağ fonksiyonu kuralın yasakladığı bir şeyi
KABUL ETTİ mi?" diye sorar. Karar deterministiktir: aynı olay dizisi her zaman aynı ihlalleri verir. Model çağrısı yoktur.

Genel denetleyiciler (kurallar.py TURLER):
  once_gerekli    hedef olaydan ÖNCE aynı bağlamda gerekli olay(lar) görülmüş olmalı (ör. kimlik doğrulamadan önce
                  Registration Accept; dernek kurulmadan oturum kabulü)
  yasak_deger     hedef olayda bir IE yasak bir değer taşımamalı (ör. SMC'de NIA0), yapılandırma izin vermiyorsa
  korumasiz_kabul bütünlük korumasız mesaj, izinli istisnalar dışında kabul edilmemeli (güvenli değişimden önce/sonra
                  ayrı istisna listeleri)
  artan_sayac     aynı güvenlik bağlamında aynı sayaç değeri (NAS COUNT) ikinci kez kabul edilmemeli (yeniden oynatma)
  sonra_yasak     bir bağlamı bitiren olaydan sonra o bağlama başvuran olay kabul edilmemeli (silinmiş oturum,
                  deregistration sonrası bağlam)
  sahiplik        bir eşin kurduğu bağlama (SEID, UE IP) başka bir eşin erişimi kabul edilmemeli
  benzersiz_kimlik bir bağlamdaki kural kimlikleri (PDR ID) benzersiz olmalı; yinelenen kimlikli kural kabul edilmemeli

Değerlendirilemeyen olay (kuralın baktığı alan eksik) 'degerlendirilemedi' sayacına yazılır; "ihlal yok" ile
"bakılamadı" ayrılır.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Iterable

from .kurallar import Kural, _uyar_deger, ad_normal, filtre_uyar, kapsam_anahtari, kurallari_yukle
from .olay import Olay


@dataclass
class Ihlal:
    kural_id: str
    kural_ad: str
    onem: str
    olay_sira: int
    olay_mesaj: str
    olay_kaynak: str | None
    aciklama: str
    atiflar: list[str]
    baglam: Any = None

    @property
    def imza(self) -> str:
        """Yeniden üretim karşılaştırması için koşumdan bağımsız imza: kural + dizideki yer + mesaj."""
        return "%s@%d:%s" % (self.kural_id, self.olay_sira, ad_normal(self.olay_mesaj))

    def sozluk(self) -> dict[str, Any]:
        return {"kural": self.kural_id, "ad": self.kural_ad, "onem": self.onem, "olay": self.olay_sira,
                "mesaj": self.olay_mesaj, "kaynak": self.olay_kaynak, "aciklama": self.aciklama, "atiflar": self.atiflar,
                "baglam": self.baglam, "imza": self.imza}


@dataclass
class Sonuc:
    ihlaller: list[Ihlal]
    degerlendirilemedi: dict[str, int]
    uygulanan: list[str]
    atlanan: dict[str, str]
    olay_sayisi: int

    @property
    def imzalar(self) -> set[str]:
        return {i.imza for i in self.ihlaller}

    def sozluk(self) -> dict[str, Any]:
        return {"ihlaller": [i.sozluk() for i in self.ihlaller], "degerlendirilemedi": self.degerlendirilemedi,
                "uygulanan_kurallar": self.uygulanan, "atlanan_kurallar": self.atlanan, "olay_sayisi": self.olay_sayisi}

    def ozet(self) -> str:
        if not self.ihlaller:
            s = "ihlal yok (%d kural, %d olay)" % (len(self.uygulanan), self.olay_sayisi)
        else:
            s = "%d ihlal: %s" % (len(self.ihlaller), "; ".join("%s olay %d (%s)" % (i.kural_id, i.olay_sira, i.olay_mesaj)
                                                                 for i in self.ihlaller[:6]))
        eksik = {k: v for k, v in self.degerlendirilemedi.items() if v}
        if eksik:
            s += "; değerlendirilemeyen: %s" % ", ".join("%s×%d" % kv for kv in sorted(eksik.items()))
        return s


class _Baglam:
    """Kural başına, bağlam anahtarına göre durum."""

    def __init__(self) -> None:
        self.d: dict[Any, dict[str, Any]] = {}

    def al(self, anahtar: Any) -> dict[str, Any]:
        return self.d.setdefault(anahtar, {})


def _ihlal(k: Kural, o: Olay, aciklama: str, baglam: Any = None) -> Ihlal:
    return Ihlal(k.id, k.ad, k.onem, o.sira, o.mesaj, o.kaynak, aciklama, [a.metin() for a in k.atiflar], baglam)


def _p(k: Kural, ad: str, varsayilan: Any = None) -> Any:
    return k.parametre.get(ad, varsayilan)


def _varsa_uyar(f: dict[str, Any] | None, o: Olay) -> bool:
    """İsteğe bağlı filtre (sifirla, istisna, birakan): tanımlı DEĞİLSE hiçbir olaya uymaz.
    (filtre_uyar boş filtreyi 'her şeye uyar' sayar; 8 Aralık canlı koşumunda sifirla'sız K-PFCP-06 bağlamı her olayda
    sıfırlanıyor ve kontrol dizilerinde yanlış alarm veriyordu.)"""
    return f is not None and filtre_uyar(f, o)


# ----------------------------------------------------------------------------- denetleyiciler
def _once_gerekli(k: Kural, olaylar: list[Olay], yap: dict[str, Any]) -> tuple[list[Ihlal], int]:
    kapsam = _p(k, "kapsam", "ue")
    alternatifler = _p(k, "gerekli")
    if alternatifler and isinstance(alternatifler[0], dict):
        alternatifler = [alternatifler]               # tek alternatif (VE listesi) kısaltması
    b, out, eksik = _Baglam(), [], 0
    for o in olaylar:
        if _varsa_uyar(_p(k, "sifirla"), o):
            a = kapsam_anahtari(kapsam, o)
            if a is not None:
                b.al(a)["gorulen"] = set()
        if filtre_uyar(k.parametre["hedef"], o):
            a = kapsam_anahtari(kapsam, o)
            if a is None:
                eksik += 1
            elif not (_varsa_uyar(_p(k, "istisna"), o)):
                gorulen = b.al(a).get("gorulen", set())
                if not _alternatif_sagli(alternatifler, gorulen):
                    out.append(_ihlal(k, o, "%s: bağlamda gerekli önceki olay(lar) yok (%s)" % (
                        o.mesaj, " YA DA ".join(" + ".join(_f_metin(f) for f in alt) for alt in alternatifler)), a))
        for ai, alt in enumerate(alternatifler):
            for fi, f in enumerate(alt):
                if filtre_uyar(f, o):
                    # gerekli olayın bağlam anahtarı hedeften farklı alandan okunabilir (ör. hedef Mod'un başlık SEID'i,
                    # gerekli Est yanıtının UP SEID'i)
                    a = kapsam_anahtari(_p(k, "gerekli_anahtar", kapsam), o)
                    if a is not None:
                        b.al(a).setdefault("gorulen", set()).add((ai, fi))
    return out, eksik


def _alternatif_sagli(alternatifler: list[list[dict]], gorulen: set) -> bool:
    return any(all((ai, fi) in gorulen for fi in range(len(alt))) for ai, alt in enumerate(alternatifler))


def _f_metin(f: dict[str, Any]) -> str:
    m = f.get("mesaj")
    m = "/".join(m) if isinstance(m, list) else (m or "?")
    ek = []
    if f.get("sonuc"):
        ek.append(str(f["sonuc"]))
    if f.get("ie"):
        ek.append(",".join("%s=%s" % kv for kv in f["ie"].items()))
    return m + ("[%s]" % ";".join(ek) if ek else "")


def _yasak_deger(k: Kural, olaylar: list[Olay], yap: dict[str, Any]) -> tuple[list[Ihlal], int]:
    out, eksik = [], 0
    alan, yasak = k.parametre["alan"], k.parametre["yasak"]
    for o in olaylar:
        if not filtre_uyar(k.parametre["hedef"], o):
            continue
        if _varsa_uyar(_p(k, "istisna"), o):
            continue
        v = o.ie.get(alan)
        if v is None:
            eksik += 1
        elif v in yasak:
            out.append(_ihlal(k, o, "%s: %s = %s (yasak: %s)" % (o.mesaj, alan, v, "/".join(map(str, yasak))), o.ue or o.es))
    return out, eksik


def _korumasiz_kabul(k: Kural, olaylar: list[Olay], yap: dict[str, Any]) -> tuple[list[Ihlal], int]:
    kapsam = _p(k, "kapsam", "ue")
    alan, korumasiz = k.parametre["koruma_alani"], k.parametre["korumasiz_deger"]
    once = {ad_normal(x) for x in k.parametre["istisna_once"]}
    sonra = {ad_normal(x) for x in _p(k, "istisna_sonra", [])}
    b, out, eksik = _Baglam(), [], 0
    for o in olaylar:
        a = kapsam_anahtari(kapsam, o)
        if _varsa_uyar(_p(k, "sifirla"), o) and a is not None:
            b.al(a)["guvenli"] = False
        if filtre_uyar(k.parametre["hedef"], o):
            v = o.ie.get(alan)
            if a is None or v is None:
                eksik += 1
            elif v in korumasiz:
                guvenli = b.al(a).get("guvenli", False)
                izinli = sonra if guvenli else once
                if o.mesaj_n not in izinli:
                    out.append(_ihlal(k, o, "%s bütünlük korumasız (%s=%s) kabul edildi; güvenli NAS değişimi %s" % (
                        o.mesaj, alan, v, "KURULMUŞKEN" if guvenli else "kurulmadan, istisna listesinde değil"), a))
        if filtre_uyar(k.parametre["guvenli_baslangic"], o) and a is not None:
            b.al(a)["guvenli"] = True
    return out, eksik


def _artan_sayac(k: Kural, olaylar: list[Olay], yap: dict[str, Any]) -> tuple[list[Ihlal], int]:
    kapsam = _p(k, "kapsam", "ue")
    sayac = k.parametre["sayac"]
    ek_alanlar = _p(k, "alt_kapsam", [])
    istisna_ie = _p(k, "sifirla_ie_istisna") or {}
    b, out, eksik = _Baglam(), [], 0
    for o in olaylar:
        a = kapsam_anahtari(kapsam, o)
        if _varsa_uyar(_p(k, "sifirla"), o) and a is not None:
            d = b.al(a)
            d["gorulen"] = {}
            # sıfırlayan olay (ör. NIA0 seçen SMC) kuralı uygulanmaz kılıyorsa (yeniden oynatma koruması NIA0'da yok)
            d["devre_disi"] = bool(istisna_ie) and all(_uyar_deger(v, o.ie.get(f)) for f, v in istisna_ie.items())
        if not filtre_uyar(k.parametre["hedef"], o):
            continue
        v = o.ie.get(sayac)
        if a is None or v is None:
            eksik += 1
            continue
        d = b.al(a)
        if d.get("devre_disi"):
            continue
        alt = tuple(o.ie.get(x) for x in ek_alanlar)
        g = d.setdefault("gorulen", {}).setdefault(alt, {})
        if v in g:
            out.append(_ihlal(k, o, "%s: %s=%s bu güvenlik bağlamında ikinci kez kabul edildi (ilk: olay %d)" % (
                o.mesaj, sayac, v, g[v]), a))
        else:
            g[v] = o.sira
    return out, eksik


def _sonra_yasak(k: Kural, olaylar: list[Olay], yap: dict[str, Any]) -> tuple[list[Ihlal], int]:
    kapsam = _p(k, "kapsam", "ue")
    ta, ya, sa = _p(k, "tetik_anahtar", kapsam), _p(k, "yasak_anahtar", kapsam), _p(k, "sifirla_anahtar", kapsam)
    bitmis: dict[Any, int] = {}
    out, eksik = [], 0
    for o in olaylar:
        if filtre_uyar(k.parametre["yasak"], o):
            a = kapsam_anahtari(ya, o)
            if a is None:
                eksik += 1
            elif a in bitmis:
                out.append(_ihlal(k, o, "%s, bağlam (%s) olay %d'de sona erdikten sonra kabul edildi" % (
                    o.mesaj, a, bitmis[a]), a))
        if _varsa_uyar(_p(k, "sifirla"), o):
            a = kapsam_anahtari(sa, o)
            if a is not None:
                bitmis.pop(a, None)
        if filtre_uyar(k.parametre["tetik"], o):
            a = kapsam_anahtari(ta, o)
            if a is not None:
                bitmis[a] = o.sira
    return out, eksik


def _sahiplik(k: Kural, olaylar: list[Olay], yap: dict[str, Any]) -> tuple[list[Ihlal], int]:
    sahip: dict[Any, tuple[str, int]] = {}
    out, eksik = [], 0
    for o in olaylar:
        if filtre_uyar(k.parametre["erisim"], o):
            a = kapsam_anahtari(k.parametre["erisim_anahtar"], o)
            if a is None or o.es is None:
                eksik += 1
            elif a in sahip and sahip[a][0] != o.es:
                out.append(_ihlal(k, o, "%s: '%s' eşi, '%s' eşinin olay %d'de kurduğu bağlama (%s) erişti ve kabul edildi" % (
                    o.mesaj, o.es, sahip[a][0], sahip[a][1], a), a))
        if _varsa_uyar(_p(k, "birakan"), o):
            a = kapsam_anahtari(_p(k, "birakan_anahtar", k.parametre["erisim_anahtar"]), o)
            if a is not None and a in sahip and sahip[a][0] == o.es:
                sahip.pop(a)
        if filtre_uyar(k.parametre["kurucu"], o):
            a = kapsam_anahtari(k.parametre["kurucu_anahtar"], o)
            if a is not None and o.es is not None:
                sahip[a] = (o.es, o.sira)
    return out, eksik


def _red_sonrasi_tutarlilik(k: Kural, olaylar: list[Olay], yap: dict[str, Any]) -> tuple[list[Ihlal], int]:
    """Reddedilen bir istek bağlamın durumunu değiştirmemeli. Gözlem yolu: aynı bağlamda daha önce KABUL edilen aynı
    içerikli istek (imza_alani), aradaki tek durum değiştirici olay reddedilen bir 'bozucu' istekse, şimdi REDDEDİLİYORSA
    ihlal. Aradaki herhangi bir kabul edilmiş istek (meşru durum değişikliği) işareti siler."""
    kapsam = _p(k, "kapsam", "ue")
    alan = k.parametre["imza_alani"]
    gecmis: dict[Any, dict[Any, str]] = {}
    isaret: dict[Any, int] = {}
    out, eksik = [], 0
    for o in olaylar:
        a = kapsam_anahtari(kapsam, o)
        if filtre_uyar(k.parametre["hedef"], o):
            imza = o.ie.get(alan)
            if a is None or imza is None:
                eksik += 1
            else:
                g = gecmis.setdefault(a, {})
                if a in isaret and g.get(imza) == "kabul" and o.sonuc == "red":
                    out.append(_ihlal(k, o, "%s: daha önce kabul edilen aynı istek, olay %d'deki REDDEDİLEN isteğin ardından "
                                            "reddedildi; reddedilen istek bağlamın (%s) durumunu değiştirmiş" % (
                                                o.mesaj, isaret[a], a), a))
                if o.sonuc in ("kabul", "red"):
                    g[imza] = o.sonuc
        if a is not None and o.sonuc == "kabul":
            isaret.pop(a, None)
        if filtre_uyar(k.parametre["bozucu"], o) and a is not None:
            isaret[a] = o.sira
    return out, eksik


def _izin_listesi(k: Kural, olaylar: list[Olay], yap: dict[str, Any]) -> tuple[list[Ihlal], int]:
    """Kurucu olay bir nesneyi (ör. NF profili) izin listesiyle (ör. allowedNfTypes) kaydeder; hedef olayın yanıtındaki
    nesne listesi (ör. keşif sonucu), istek sahibinin türüne izin VERMEYEN bir nesne içeriyorsa ihlal. Boş ya da yok
    izin listesi = herkese açık (TS 29.510 varsayılanı)."""
    izin: dict[Any, list] = {}
    out, eksik = [], 0
    for o in olaylar:
        if filtre_uyar(k.parametre["hedef"], o):
            istek, liste = o.ie.get(k.parametre["istek_alani"]), o.ie.get(k.parametre["sonuc_listesi_alani"])
            if istek is None or liste is None:
                eksik += 1
            else:
                for nid in liste:
                    l_ = izin.get(nid)
                    if l_ and istek not in l_:
                        out.append(_ihlal(k, o, "%s: '%s' türündeki istek sahibine, izin listesi %s olan '%s' döndürüldü" % (
                            o.mesaj, istek, "/".join(map(str, l_)), nid), nid))
        if _varsa_uyar(_p(k, "birakan"), o):
            izin.pop(kapsam_anahtari(_p(k, "birakan_anahtar", k.parametre["kurucu_anahtar"]), o), None)
        if filtre_uyar(k.parametre["kurucu"], o):
            a = kapsam_anahtari(k.parametre["kurucu_anahtar"], o)
            if a is not None:
                izin[a] = list(o.ie.get(k.parametre["izin_alani"]) or [])
    return out, eksik


def _benzersiz_kimlik(k: Kural, olaylar: list[Olay], yap: dict[str, Any]) -> tuple[list[Ihlal], int]:
    """Bir bağlamdaki (ör. PFCP oturumu) kural kimlikleri (ör. PDR ID) benzersiz olmalı. Kurucu olay (Establishment)
    bağlamı açar, erişim olayı (Modification) aynı bağlama kimlik ekler; ikisi de KABUL edildiyse eklenen kimlikler
    hem kendi içinde hem bağlamda zaten var olanlarla çakışmamalı. Aynı istekteki kaldırılanlar (kaldir_alani) önce
    düşülür. Birakan olay (Deletion kabul) bağlamı kapatır. Bağlamı bilinmeyen erişim (kurulumu görülmemiş SEID)
    değerlendirilemedi sayılır: o oturumda hangi kimliklerin olduğu bilinmez."""
    liste_alani, kaldir_alani = k.parametre["liste_alani"], _p(k, "kaldir_alani")
    bag: dict[Any, dict[Any, int]] = {}
    out, eksik = [], 0
    for o in olaylar:
        kurucu = filtre_uyar(k.parametre["kurucu"], o)
        erisim = not kurucu and filtre_uyar(k.parametre["erisim"], o)
        if kurucu or erisim:
            a = kapsam_anahtari(k.parametre["kurucu_anahtar" if kurucu else "erisim_anahtar"], o)
            yeni = list(o.ie.get(liste_alani) or [])
            if a is None or (erisim and a not in bag):
                if yeni:
                    eksik += 1
            else:
                mevcut = {} if kurucu else bag[a]
                for x in o.ie.get(kaldir_alani) or [] if kaldir_alani else []:
                    mevcut.pop(x, None)
                ilk: dict[Any, int] = {}
                for x in yeni:
                    if x in ilk:
                        out.append(_ihlal(k, o, "%s: aynı istekte %s=%s iki kez geldi ve istek kabul edildi" % (
                            o.mesaj, liste_alani, x), a))
                    elif x in mevcut:
                        out.append(_ihlal(k, o, "%s: %s=%s bağlamda (%s) olay %d'den beri var; aynı kimlikle yeni kural kabul "
                                                "edildi" % (o.mesaj, liste_alani, x, a, mevcut[x]), a))
                    ilk.setdefault(x, o.sira)
                mevcut.update({x: s for x, s in ilk.items() if x not in mevcut})
                bag[a] = mevcut
        if _varsa_uyar(_p(k, "birakan"), o):
            a = kapsam_anahtari(_p(k, "birakan_anahtar", k.parametre["erisim_anahtar"]), o)
            bag.pop(a, None)
    return out, eksik


DENETLEYICI: dict[str, Callable[[Kural, list[Olay], dict[str, Any]], tuple[list[Ihlal], int]]] = {
    "once_gerekli": _once_gerekli, "yasak_deger": _yasak_deger, "korumasiz_kabul": _korumasiz_kabul,
    "artan_sayac": _artan_sayac, "sonra_yasak": _sonra_yasak, "sahiplik": _sahiplik,
    "red_sonrasi_tutarlilik": _red_sonrasi_tutarlilik, "izin_listesi": _izin_listesi, "benzersiz_kimlik": _benzersiz_kimlik}


class Kahin:
    """kurallar: Kural listesi (varsayılan: kurallar.json). yapilandirma: sınanan NF'in güvenlik yapılandırması
    (ör. {"nia0_izinli": false}); bir kuralın yapilandirma_izni anahtarı true ise o kural ATLANIR ve atlandığı yazılır."""

    def __init__(self, kurallar: list[Kural] | None = None, yapilandirma: dict[str, Any] | None = None,
                 protokoller: Iterable[str] | None = None) -> None:
        self.kurallar = kurallar if kurallar is not None else kurallari_yukle()
        self.yapilandirma = dict(yapilandirma or {})
        self.protokoller = {ad_normal(p) for p in protokoller} if protokoller else None

    def degerlendir(self, olaylar: Iterable[Olay]) -> Sonuc:
        liste = list(olaylar)
        for i, o in enumerate(liste):
            o.sira = i
        ihlaller: list[Ihlal] = []
        eksik: dict[str, int] = {}
        uygulanan: list[str] = []
        atlanan: dict[str, str] = {}
        for k in self.kurallar:
            if self.protokoller is not None and ad_normal(k.protokol) not in self.protokoller:
                continue
            if k.yapilandirma_gerekli and not self.yapilandirma.get(k.yapilandirma_gerekli):
                atlanan[k.id] = "yalnız şu yapılandırmada uygulanır: %s" % k.yapilandirma_gerekli
                continue
            if k.yapilandirma_izni and self.yapilandirma.get(k.yapilandirma_izni):
                atlanan[k.id] = "yapılandırma izin veriyor: %s" % k.yapilandirma_izni
                continue
            ilgili = [o for o in liste if ad_normal(o.protokol) == ad_normal(k.protokol)]
            i, e = DENETLEYICI[k.tur](k, ilgili, self.yapilandirma)
            ihlaller += i
            eksik[k.id] = e
            uygulanan.append(k.id)
        ihlaller.sort(key=lambda x: (x.olay_sira, x.kural_id))
        return Sonuc(ihlaller, eksik, uygulanan, atlanan, len(liste))
