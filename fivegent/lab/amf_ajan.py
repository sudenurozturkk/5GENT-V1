#!/usr/bin/env python3
"""Model destekli AMF dizi önerileri (isteğe bağlı, bütçe sınırlı).

Model yalnız BİLDİRİMSEL öneri verir: amf_lab dizi biçiminde JSON diziler. Hiçbir model çıktısı kod olarak
çalıştırılmaz; her dizi `dogrula()` şemasından geçer (izinli ileti/NAS adları, işlem adları, sayı ve uzunluk sınırları,
yalnız 127.x). Diziler canlı AMF'de koşulur; çökme olursa taze süreçte yeniden oynatılır, karar `amf_kapilar.py`'dedir.

Model çağrıları fivegent/guvenlik/model_uc.py kapısından geçer (izinli uç, denetim kaydı). Anahtar yalnız ortamdan
(FIVEGENT_MODEL_* ya da CATLAK_MODEL_*). Bütçe: denetim kaydındaki EVREN kredisi --kredi-siniri'ni aşınca durur.
"""
import argparse
import json
import os
import re
import sys
import time
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "guvenlik"))
from fivegent.lab import amf_lab, ngap   # noqa: E402

NAS_ADLARI = ("kayit_istegi", "kayit_istegi_guti", "kd_yaniti", "kd_hatasi", "gm_tamam", "gm_red", "kayit_tamam",
              "kimlik_yaniti", "kayit_silme", "ue_kayitsil_kabul", "hizmet_istegi", "yap_tamam", "gmm_durum", "ul_nas_pdu")
ILETILER = tuple(ngap.SABLONLAR) + ("bekle", "sctp_kapat", "sctp_abort", "ham")
NGAP_ISLEM = ("ie_sil", "cogalt", "ie_deger", "ie_bayt", "uzunluk_boz", "kritiklik", "ie_ekle", "sira_ters", "sayi_boz",
              "govde_uzunluk", "kod_boz", "secim_boz", "ek_bit")
NAS_ISLEM = ("ie_sil", "cogalt", "ie_deger", "uzunluk_boz", "ie_ekle", "tur_boz", "sira_ters")
ADIM_ALANLARI = {"gnb", "ue", "ileti", "nas", "nas_hex", "parametre", "mutasyon", "kes", "nas_mutasyon", "nas_kes", "koruma",
                 "sayac", "sht", "tekrar", "bekle", "hex"}
_HEX = re.compile(r"^(?:[0-9a-fA-F]{2}){0,2048}$")


def dogrula(dizi):
    """Model önerisini doğrular; hata varsa ValueError. Dönüş: temizlenmiş dizi."""
    if not isinstance(dizi, list) or not 1 <= len(dizi) <= 30:
        raise ValueError("dizi 1..30 adımlı liste olmalı")
    for i, a in enumerate(dizi):
        if not isinstance(a, dict) or set(a) - ADIM_ALANLARI:
            raise ValueError("adım %d: bilinmeyen alan %s" % (i, sorted(set(a) - ADIM_ALANLARI) if isinstance(a, dict) else a))
        if a.get("ileti") not in ILETILER:
            raise ValueError("adım %d: ileti %r izinli değil" % (i, a.get("ileti")))
        if a.get("nas") is not None and a["nas"] not in NAS_ADLARI:
            raise ValueError("adım %d: nas %r izinli değil" % (i, a["nas"]))
        for k in ("gnb", "ue"):
            if k in a and not (isinstance(a[k], int) and 0 <= a[k] <= 3):
                raise ValueError("adım %d: %s 0..3" % (i, k))
        for k in ("kes", "nas_kes", "sayac", "sht", "tekrar"):
            if k in a and not (isinstance(a[k], int) and 0 <= a[k] <= 0xFFFFFF):
                raise ValueError("adım %d: %s tamsayı olmalı" % (i, k))
        if "bekle" in a and not (isinstance(a["bekle"], (int, float)) and 0 <= a["bekle"] <= 5):
            raise ValueError("adım %d: bekle 0..5 sn" % i)
        for k in ("hex", "nas_hex"):
            if k in a and not (isinstance(a[k], str) and _HEX.match(a[k])):
                raise ValueError("adım %d: %s onaltılık olmalı" % (i, k))
        for k, izin in (("mutasyon", NGAP_ISLEM), ("nas_mutasyon", NAS_ISLEM)):
            for m in a.get(k) or []:
                if not isinstance(m, dict) or m.get("islem") not in izin:
                    raise ValueError("adım %d: %s işlemi izinli değil: %r" % (i, k, m))
                if "hex" in m and not (isinstance(m["hex"], str) and _HEX.match(m["hex"])):
                    raise ValueError("adım %d: mutasyon hex" % i)
        p = a.get("parametre")
        if p is not None and not (isinstance(p, dict) and all(isinstance(v, (int, str, bool)) for v in p.values())):
            raise ValueError("adım %d: parametre düz sözlük olmalı" % i)
        if a.get("koruma") not in (None, "oto", "duz", "mac_boz"):
            raise ValueError("adım %d: koruma" % i)
    return dizi


BELGE = """Canlı Open5GS AMF'e (ASan+UBSan) NGAP/NAS-5GS DİZİLERİ önereceksin. Amaç: aşağıda HİÇ ÇALIŞMAMIŞ işleyicilere ve dallara
ulaşmak; bellek hatası, assert (ogs_assert) ya da kilitlenme tetiklemek. Yalnız JSON döndür:
{"diziler": [{"ad": "kısa-ad", "gerekce": "bir cümle", "dizi": [ADIM, ...]}]}

ADIM alanları: ileti (zorunlu) | gnb 0..3 (SCTP derneği) | ue 0..3 | nas | parametre {} | mutasyon [] | nas_mutasyon [] |
kes n (NGAP baytını kes) | nas_kes n | koruma "oto"|"duz"|"mac_boz" | sayac n (NAS COUNT) | sht n | tekrar i (i. adımın baytlarını
aynen yeniden gönder) | bekle sn | hex (ileti="ham" için ham NGAP)
ileti: %s
nas (initial_ue/ul_nas/nas_iletilemedi ile): %s
parametre örnekleri: amf_ue_id, ran_ue_id, gnb_id, kayit_turu, ngksi, ea, ia, kimlik(hex), neden, auts(hex), kapanis, kismi, psi, dnn, sst
NGAP mutasyon: {"islem": ie_sil|cogalt|ie_deger(hex)|ie_bayt(konum,deger)|uzunluk_boz(uzunluk)|kritiklik(deger)|ie_ekle(id,kritiklik,hex)
  |sira_ters|sayi_boz(sayi)|govde_uzunluk(uzunluk)|kod_boz(kod)|secim_boz(secim)|ek_bit, "id": IE adı ya da numarası}
  IE adları: %s
NAS mutasyon: {"islem": ie_sil|cogalt|ie_deger(hex)|uzunluk_boz(uzunluk)|ie_ekle(iei,bicim TLV|TLV-E|TV1,hex)|tur_boz(tur)|sira_ters, "ad": IE adı}
Geçerli kayıt akışı (istemci RES*, NAS anahtarları ve MAC'i kendisi hesaplar; mutasyonlu NAS da doğru MAC'le gider):
%s
"""


def istem_belgesi():
    return BELGE % (", ".join(ILETILER), ", ".join(NAS_ADLARI), ", ".join(sorted(ngap.ID)),
                    json.dumps(amf_lab.YASAM, ensure_ascii=False))


def json_cikar(metin):
    m = re.search(r"\{.*\}", metin or "", re.S)
    if not m:
        raise ValueError("yanıtta JSON yok")
    return json.loads(m.group(0))


def harcanan_kredi(yol):
    t = Decimal(0)
    try:
        for satir in open(yol, encoding="utf-8"):
            try:
                t += Decimal(str(json.loads(satir).get("kredi_harcanan") or 0))
            except (ValueError, ArithmeticError):
                pass
    except OSError:
        pass
    return t


def main():
    ap = argparse.ArgumentParser(description="Model destekli AMF dizi önerileri (bütçe sınırlı)")
    ap.add_argument("--insa", required=True)
    ap.add_argument("--kaynak", required=True)
    ap.add_argument("--mongod", default=None)
    ap.add_argument("--calisma", default="/tmp/amf-ajan")
    ap.add_argument("--kapsam-ozeti", default=None, help="amf_kapsam.py --cikti dosyası (ulaşılmayan işlevler)")
    ap.add_argument("--tur", type=int, default=3)
    ap.add_argument("--kredi-siniri", type=float, default=4.0)
    ap.add_argument("--kapsam-dizini", default=None, help="AMF ham profil dizini (kapsam ölçümlü derleme)")
    a = ap.parse_args()
    import model_uc                     # fivegent/guvenlik (izinli uç + denetim kaydı kapısı)
    model_uc.eski_adlari_esle()
    from fivegent.ajan.llm import LLM
    denetim = os.environ.get("FIVEGENT_DENETIM_KAYDI") or os.path.join(a.calisma, "model-denetim.jsonl")
    os.environ["FIVEGENT_DENETIM_KAYDI"] = denetim
    os.makedirs(a.calisma, exist_ok=True)
    llm = LLM(max_tokens=6000, zaman_asimi=300, deneme=2)
    ulasilmayan = ""
    if a.kapsam_ozeti:
        o = json.load(open(a.kapsam_ozeti))["ozet"]["aileler"]
        ulasilmayan = "\n".join("%s: %s" % (k, ", ".join(v["ulasilmayan"][:40])) for k, v in o.items() if v["ulasilmayan"])
    lab = amf_lab.AmfLab(a.insa, a.calisma, a.mongod)
    lab.yanit_zaman = 0.8
    if a.kapsam_dizini:
        os.makedirs(a.kapsam_dizini, exist_ok=True)
        lab.kapsam_dizini = a.kapsam_dizini
    lab.altyapi_baslat()
    lab.baslat()
    kf = open(os.path.join(a.calisma, "kayit.jsonl"), "a")
    izf = open(os.path.join(a.calisma, "iz.jsonl"), "a")
    mesajlar = [{"role": "system", "content": istem_belgesi()},
                {"role": "user", "content": "ULAŞILMAYAN işlevler (kural tabanlı taramadan sonra):\n%s\n\n8 dizi öner." % ulasilmayan}]
    n, bulgular = 0, []
    for tur in range(a.tur):
        if harcanan_kredi(denetim) >= Decimal(str(a.kredi_siniri)):
            print("[bütçe] kredi sınırı: %s CR" % harcanan_kredi(denetim))
            break
        try:
            y = llm.sohbet(mesajlar)
        except Exception as e:                 # model hatası taramayı durdurur, labı değil
            print("[model] %s" % e)
            break
        mesajlar.append({"role": "assistant", "content": y["content"]})
        try:
            oneriler = json_cikar(y["content"]).get("diziler") or []
        except (ValueError, AttributeError) as e:
            kf.write(json.dumps({"ad": "ajan|t%d" % tur, "durum": "gecersiz-yanit", "neden": str(e)[:200]}, ensure_ascii=False) + "\n")
            mesajlar.append({"role": "user", "content": "Yanıt geçersiz (%s). Yalnız şemadaki JSON." % e})
            continue
        geri = []
        for o in oneriler[:10]:
            ad = "ajan|t%d|%s" % (tur, str(o.get("ad", "?"))[:50])
            try:
                dizi = dogrula(o.get("dizi"))
            except ValueError as e:
                geri.append({"ad": ad, "reddedildi": str(e)})
                kf.write(json.dumps({"ad": ad, "durum": "reddedildi", "neden": str(e)}, ensure_ascii=False) + "\n")
                continue
            n += 1
            r = lab.dizi_calistir(dizi, taze=False, kayit=lambda x, _ad=ad: izf.write(json.dumps(dict(x, dizi=_ad), default=str) + "\n"))
            olay = {"n": n, "ad": ad, "gerekce": o.get("gerekce"), "durum": r["durum"], "dizi": dizi,
                    "yanitlar": [[q.get("nas") or q.get("islem") for q in (s.get("yanit") or [])] or s.get("hata")
                                 for s in r.get("adimlar", [])]}
            if r["durum"] in ("cokme", "kilitlenme", "altyapi_cokme"):
                olay.update(nf=r.get("nf"), siniflandirma=r.get("siniflandirma"), ozet=(r.get("ozet") or "")[:2000])
                r2 = lab.dizi_calistir(dizi, taze=True)
                olay["k1"] = r2["durum"] == r["durum"] and (r2.get("siniflandirma") or {}).get("kaynak_konum") == \
                    (r.get("siniflandirma") or {}).get("kaynak_konum")
                olay["konum"] = (r.get("siniflandirma") or {}).get("kaynak_konum")
                bulgular.append(olay)
                lab.baslat()
            kf.write(json.dumps(olay, ensure_ascii=False, default=str) + "\n"); kf.flush()
            print("  %-60s %s" % (ad[:60], r["durum"]), flush=True)
            geri.append({"ad": ad, "durum": r["durum"], "yanitlar": olay["yanitlar"], "konum": olay.get("konum")})
        if a.kapsam_dizini:
            lab.baslat()                   # temiz yeniden başlatma: bu turun profili diske yazılır
        mesajlar.append({"role": "user", "content": "Sonuçlar (adım başına AMF yanıtları):\n%s\n\nBunlara bakarak 8 YENİ dizi öner; "
                         "reddedilenleri şemaya uydur." % json.dumps(geri, ensure_ascii=False)[:12000]})
        time.sleep(1)
    lab.durdur(hepsi=True)
    ozet = {"dizi": n, "bulgu": len(bulgular), "kredi_cr": str(harcanan_kredi(denetim)),
            "bulgular": [{k: b.get(k) for k in ("ad", "durum", "konum", "k1")} for b in bulgular]}
    json.dump({"ozet": ozet, "bulgular": bulgular}, open(os.path.join(a.calisma, "sonuc.json"), "w"), ensure_ascii=False,
              indent=1, default=str)
    print(json.dumps(ozet, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
