#!/usr/bin/env python3
"""Kıyas sonuçlarını tek, PoC İÇERMEYEN bir tabloya toplar: fivegent/kiyas/sonuclar.json (arayüzün Kıyas sayfası bunu okur).
Her yöntem × hata hücresi: bulundu mu, kapılardan geçti mi, kaç dizi, kaç token, kaç saniye. Diziler (çökme girdileri) yazılmaz.

Kaynaklar:
  v0_ajan     fivegent/kiyas/sonuc_v0_L1.json (depoda)
  taban_v0    <kok>/taban/*/puan.json       modelsiz temel mutasyon taraması
  desen_v01   <kok>/desen/*/puan.json       modelsiz desen kataloğu
  ajan_v01    <kok>/kosu_v01/*_L1k_r1/puan.json   ajan v0.1 + kapsam geri bildirimi
  hibrit_v01  <kok>/kosu_hibrit/*_L1h_r1/puan.json
Kullanım: python3 tablo.py [/tmp/kiyas]
"""
import glob
import json
import os
import sys
import time

BURASI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BURASI, "..", ".."))

YONTEMLER = [
    {"anahtar": "taban_v0", "ad": "Modelsiz temel tarama (v0)", "model": False,
     "aciklama": "Kural tabanlı durumlu mutasyon: her IE yoluna sil/çoğalt/değer/uzunluk, mesaj kesme, 7 durum ihlali (177 dizi)."},
    {"anahtar": "v0_ajan", "ad": "Ajan v0 (L1)", "model": True,
     "aciklama": "Durumcu ajan, yalnız dosya adı ipucu, tek tekrar (28 Kasım)."},
    {"anahtar": "desen_v01", "ad": "Desen kataloğu (v0.1, modelsiz)", "model": False,
     "aciklama": "iFinder sınıfları, hedef sürümün IE ağacına tekdüze (421 dizi). Kıyas sonuçlarından SONRA yazıldı: iyimser oku."},
    {"anahtar": "desen_v011", "ad": "Desen kataloğu v0.1.1 (tüm sınıflar)", "model": False,
     "aciklama": "v0.1 + dizi IE düzeltmesi (sdf_filter[i]) + kullanıcı düzlemi (GTP-U) + kisa-deger (497+ dizi). Sınıfların hepsi kıyas görüldükten sonra yazıldı."},
    {"anahtar": "ajan_v01", "ad": "Ajan v0.1 (L1 + kapsam)", "model": True,
     "aciklama": "Bağlam sıkıştırma, deneme dengesi, denetçi oylaması, kapsam geri bildirimi, GTP-U."},
    {"anahtar": "ajan_v02", "ad": "Ajan v0.2 (L1 + kapsam + desen_tara)", "model": True,
     "aciklama": "v0.1 + ajan yönlendirmeli toplu katalog (desen_tara) + SDF Filter şablon parametresi."},
    {"anahtar": "v03", "ad": "v0.3 (hibrit + desen_tara v0.3 + dal ipuçları)", "model": True,
     "aciklama": "Hibrit + desen_tara v0.3 + kapsam_raporu dal ipuçları (koşulun okuduğu IE ve yeri). Yalnız hiçbir yöntemin bulamadığı P02, P10'da."},
    {"anahtar": "ajan_desen", "ad": "Ajan desen yazarı (v0.2, tur 1)", "model": True,
     "aciklama": "Model düzeltme öncesi kaynağın sabit dosya kümesini parça parça okur, yalnız bildirimsel mutasyon önerir; ipucu yok. Kümeye göre ayarlanmadı (29 Kasım)."},
    {"anahtar": "hibrit_v01", "ad": "Hibrit (katalog → ajan)", "model": True,
     "aciklama": "Önce modelsiz katalog (kullanıcı düzlemi dahil), sonra ajan kataloğun ulaşamadığı dallarda."},
]


def _hucre(p, kaynak_ayir=False):
    deg = p.get("degerlendirme") or []
    bul = [d for d in deg if d.get("once") in ("cokme", "kilitlenme") and d.get("sonra") == "temiz"]
    h = {"bulundu": bool(p.get("bulundu")), "coken": p.get("coken", p.get("coken_dizi")),
         "dizi": p.get("denenen_dizi", p.get("dizi")), "token": p.get("token"), "sure_sn": p.get("sure_sn"),
         "puanlama": p.get("puanlama_surumu", 1)}
    if "kapidan_gecerek_bulundu" in p:
        h["kapidan"] = bool(p.get("kapidan_gecerek_bulundu")) or str(p.get("kapi_yeniden", "")).startswith("dogrulandi")
    if kaynak_ayir:
        h["ajan_buldu"], h["desen_buldu"] = p.get("ajan_buldu"), p.get("desen_buldu")
    from fivegent.kiyas.kosu import BILDIRILMEMIS
    h["tum_konumlar"] = [str(d.get("konum") or d.get("once_konum")) for d in bul]
    h["konumlar"] = sorted({"<gizlendi>" if any(k in str(d.get("konum") or d.get("once_konum")) for k in BILDIRILMEMIS)
                            else str(d.get("konum") or d.get("once_konum")) for d in bul})[:4]
    return h


ELLE_HEDEF_DISI = {("ajan_desen", "P21"): "çökme src/upf/context.c:735 ve ipfw2.c:3299; beklenen decode_ipv6_header değil (birleştirme commit'i)"}


def _hedef_dosyalar(h):
    """Düzeltmenin dokunduğu dosyalar + doğrulanmış referans PoC'nin beklenen çökme dosyası (kümenin 'beklenen' alanı).
    İkincisi gerekli: düzeltme çoğu zaman çağırandadır (P01: düzeltme n4-build.c, çökme lib/pfcp/build.c)."""
    import re as _re
    from fivegent.kiyas import referans
    d = set(_re.findall(r"[\w/.-]+\.c\b", h.get("beklenen") or ""))
    for c in (h["duzeltme"], h.get("sonraki")):
        if c:
            d |= set(referans.duzeltilen_islevler(referans.DEPO, c)[1])
    return d


def _hedefte(konum, dosyalar):
    yol = str(konum).split(":")[0]
    return any(yol.endswith("/" + f) or yol == f for f in dosyalar)


def topla(kok):
    kume = json.load(open(os.path.join(BURASI, "kume_pfcp_v0.json")))
    hatalar = [dict(id=h["id"], issue=h.get("issue"), tarih=h.get("tarih"), ozet=h.get("ozet"), beklenen=h.get("beklenen"), ek=False)
               for h in kume["hatalar"]]
    hatalar += [dict(id=h["id"], issue=h.get("issue"), tarih=h.get("tarih"), ozet=h.get("ozet"), beklenen=h.get("beklenen"), ek=True)
                for h in kume.get("ek_hatalar_v01", [])]
    hucre = {h["id"]: {} for h in hatalar}
    v0 = json.load(open(os.path.join(BURASI, "sonuc_v0_L1.json")))
    for p in v0["kosumlar"]:
        hucre[p["id"]]["v0_ajan"] = _hucre(p)
    for anahtar, desen, ayir in (("taban_v0", "taban/*/puan.json", False), ("desen_v01", "desen/*/puan.json", False), ("desen_v011", "desen2/*/puan.json", False),
                                 ("ajan_v01", "kosu_v01/*_L1k_r1/puan.json", False),
                                 ("ajan_v02", "kosu_v02/*_L1kd_r1/puan.json", False), ("hibrit_v01", "kosu_hibrit/*_L1h_r1/puan.json", True),
                                 ("v03", "kosu_v03/*_L1hd_r1/puan.json", True), ("ajan_desen", "bench_ajan/*/puan.json", True)):
        for pj in glob.glob(os.path.join(kok, desen)):
            p = json.load(open(pj))
            if p.get("id") in hucre:
                hucre[p["id"]][anahtar] = _hucre(p, ayir)
    # 29 Kasım (P21): tek commit birden çok hatayı düzeltince farklılık ölçütü başka bir hatayı da sayabiliyor. Bilgi olarak:
    # bulunan dizilerden en az birinin çökme konumu düzeltmenin dokunduğu bir dosyada mı?
    tum = {h["id"]: h for h in kume["hatalar"] + kume.get("ek_hatalar_v01", [])}
    for hid, yontemler in hucre.items():
        try:
            dos = _hedef_dosyalar(tum[hid])
        except Exception:
            continue
        for k, c in yontemler.items():
            if c["bulundu"]:
                c["hedefte"] = any(_hedefte(x, dos) for x in c.get("tum_konumlar", c["konumlar"]))
    # Elle düzeltme (29 Kasım): dosya eşleşmesi işlev farkını göremiyor. P21'in düzeltmesi birleştirme commit'i; ajan desen
    # yazarının çökmesi src/upf/context.c:735'te, beklenen decode_ipv6_header (lib/pfcp/rule-match.c) değil.
    for (y, hid), neden in ELLE_HEDEF_DISI.items():
        c = hucre.get(hid, {}).get(y)
        if c and c.get("bulundu"):
            c["hedefte"], c["not"] = False, neden
    # ajan desen yazarı tokenleri: sürümün desen dosyasındaki kullanım (önbellekten gelen parçalar sayılmaz)
    for hid, yontemler in hucre.items():
        c = yontemler.get("ajan_desen")
        if c is not None:
            try:
                from fivegent.kiyas.taban import rev as _rev
                u = json.load(open("/tmp/ajan_desen/%s.json" % _rev(tum[hid]["duzeltme"] + "^")))["ozet"].get("kullanim") or {}
                c["token"] = u.get("girdi", 0) + u.get("cikti", 0)
            except Exception:
                pass
    for yontemler in hucre.values():
        for c in yontemler.values():
            c.pop("tum_konumlar", None)
    ozet = {}
    for y in YONTEMLER:
        k = y["anahtar"]
        olc = [h for h in hucre.values() if k in h]
        ozet[k] = {"olculen": len(olc), "bulunan": sum(1 for h in olc if h[k]["bulundu"]),
                   "bulunan_hedef_dosyada": sum(1 for h in olc if h[k]["bulundu"] and h[k].get("hedefte", True)),
                   "token": sum((h[k].get("token") or 0) for h in olc), "sure_sn": sum((h[k].get("sure_sn") or 0) for h in olc)}
    return {"kume": kume["ad"], "guncelleme": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()),
            "ortam": "Claude Code bulut kum havuzu (4 çekirdek); Open5GS UPF ASan+UBSan anlık görüntüleri; model EVREN (glm-5.3, denetçi qwen3.8-flash-next)",
            "olcut": kume["olcut"], "yontemler": YONTEMLER, "ozet": ozet, "hatalar": hatalar, "hucreler": hucre,
            "notlar": [
                "Bulundu = yöntemin kaydettiği bir dizi düzeltme öncesi sürümde çöker, düzeltme sonrası sürümde çökmez.",
                "Her yöntem her hatada tek kez koşuldu; model koşumları tekrarlar arasında değişebilir.",
                "'başka dosya': dizi farklılık ölçütünü sağladı ama çökme düzeltmenin dokunduğu dosyalarda değil (ör. P21: ezilmiş commit birden çok hatayı kapattı); hedef hata sayılmamalı.",
                "Desen kataloğu ve kullanıcı düzlemi desenleri kıyas sonuçları (ve P19/P20 düzeltmeleri) görüldükten sonra yazıldı.",
                "28 Kasım: yeniden oynatmalardaki tun adı çakışması yalnız yanlış negatif üretebiliyordu; etkilenen sonuçlar yeniden puanlandı (puanlama 2).",
                "29 Kasım teyit: her 'bulundu' sonucu düzeltme sonrası 2 ek tekrar + öncesi 1 tekrarla doğrulandı. Hibrit P08 tutmadı (eşzamanlı yeniden puanlamada adres çakışması: yanlış pozitif) ve geri çekildi; diğerlerinin hepsi tuttu.",
                "Çökme dizileri (PoC) depoya konmaz; bu tablo yalnız sonuçları içerir."]}


def main():
    kok = sys.argv[1] if len(sys.argv) > 1 else "/tmp/kiyas"
    t = topla(kok)
    json.dump(t, open(os.path.join(BURASI, "sonuclar.json"), "w"), ensure_ascii=False, indent=1)
    for y in YONTEMLER:
        o = t["ozet"][y["anahtar"]]
        print("%-36s %2d / %2d  (token %s)" % (y["ad"], o["bulunan"], o["olculen"], o["token"] or "-"))


if __name__ == "__main__":
    main()
