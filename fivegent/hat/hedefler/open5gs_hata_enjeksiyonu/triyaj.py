#!/usr/bin/env python3
"""5GENT — hata enjeksiyonu taraması çıktılarının triyajı.

sonuclar/ozet.json'daki her ASan/UBSan/SEGV koşumunu 5GENT'ın kendi
siniflandirici.siniflandir() + dogrulayici.dogrula() adımlarından geçirir ve
(hata_sinifi, suclu_cerceve, kaynak_konum) üçlüsüne göre TEKİLLEŞTİRİR:
aynı kök nedene giden onlarca enjeksiyon noktası tek bir bulgu olur.

Kullanım: triyaj.py <sonuclar_dizini> [cikti.json]
"""
import json, os, re, sys

HAT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, HAT)
import siniflandirici, dogrulayici  # noqa: E402

# Open5GS kaynak ağacındaki dosyalar "hedef"; shim ve sanitizer çalışma zamanı değil
HEDEF = ["/lib/core/", "/lib/sbi/", "/lib/pfcp/", "/lib/gtp/", "/lib/app/",
         "/lib/sctp/", "/lib/proto/", "/lib/nas/", "/lib/ngap/", "/src/"]
HARNESS = ["hata_enjekte.c", "LLVMFuzzerTestOneInput"]


def kisa(yol):
    m = re.search(r"/(lib|src)/.*", yol or "")
    return m.group(0).lstrip("/") if m else (yol or "?")


def main():
    d = sys.argv[1]
    cikti = sys.argv[2] if len(sys.argv) > 2 else os.path.join(d, "triyaj.json")
    ozet = json.load(open(os.path.join(d, "ozet.json")))
    hepsi = [k for k in ozet if k["sinif"].startswith(("ASAN", "UBSAN", "SEGV"))]
    gruplar = {}
    for k in hepsi:
        metin = open(k["log"], errors="replace").read()
        s = siniflandirici.siniflandir(metin)
        v = dogrulayici.dogrula(s, hedef_isaretleri=HEDEF, harness_isaretleri=HARNESS)
        anahtar = (s.get("hata_sinifi"), s.get("suclu_cerceve"), kisa(s.get("kaynak_konum")))
        g = gruplar.setdefault(anahtar, {
            "hata_sinifi": anahtar[0], "suclu_cerceve": anahtar[1],
            "kaynak_konum": anahtar[2], "etiket": v.get("etiket"),
            "guven": v.get("guven"), "tetikleyiciler": [], "ornek_log": k["log"]})
        g["tetikleyiciler"].append(f'{k["nf"]}:{k["fonksiyon"]}#{k["n"]}')
    sonuc = {
        "toplam_kosum": len(ozet),
        "sinif_dagilimi": {},
        "ham_cokme_sayisi": len(hepsi),
        "tekil_bulgu_sayisi": len(gruplar),
        "bulgular": sorted(gruplar.values(), key=lambda g: -len(g["tetikleyiciler"])),
    }
    for k in ozet:
        sinif = k["sinif"].split(":")[0]
        sonuc["sinif_dagilimi"][sinif] = sonuc["sinif_dagilimi"].get(sinif, 0) + 1
    json.dump(sonuc, open(cikti, "w"), ensure_ascii=False, indent=1)
    print(f"koşum={sonuc['toplam_kosum']} dagilim={sonuc['sinif_dagilimi']} "
          f"ham_cokme={sonuc['ham_cokme_sayisi']} tekil={sonuc['tekil_bulgu_sayisi']}")
    for g in sonuc["bulgular"]:
        print(f"- {g['hata_sinifi']} @ {g['suclu_cerceve']} ({g['kaynak_konum']}) "
              f"etiket={g['etiket']}/{g['guven']} tetik={len(g['tetikleyiciler'])}: "
              f"{', '.join(g['tetikleyiciler'][:6])}")


if __name__ == "__main__":
    main()
