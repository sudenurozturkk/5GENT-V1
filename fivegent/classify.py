#!/usr/bin/env python3
"""
classify.py — 5GENT hat bileşeni [4] (Çökme Sınıflandırıcı) referans prototipi.

Bir AddressSanitizer çökme çıktısını (stdin veya dosya) okur, yapılandırılmış
bir bulguya çevirir: hata sınıfı, erişim türü (READ/WRITE), hata adresi, suçlu
çerçeve (fonksiyon + kaynak konumu) ve dedup için stack-hash. Bu, "çökme ->
yapılandırılmış bulgu" adımının çalıştığını gösterir.

NOT: CVSS "taslak" alanı yalnızca kaba bir yer tutucudur; gerçek skorlama
bileşeni [5] (doğrulama) sonrası, bağlamla yapılır. Burada otomatik skorlama
iddiası yoktur.
"""
import sys, re, hashlib, json

def classify(text: str) -> dict:
    out = {
        "arac": "AddressSanitizer",
        "hata_sinifi": None,      # ör. heap-buffer-overflow
        "erisim": None,           # READ / WRITE
        "eri_boyut_bayt": None,
        "suclu_cerceve": None,    # fonksiyon
        "kaynak_konum": None,     # dosya:satir
        "stack_hash": None,
        "ham_ilk_satir": None,
    }
    # Hata sınıfı: SUMMARY satırının interceptor'a (__asan_memcpy) işaret eden
    # kuyruğu güvenilmez; sadece sınıf adını al.
    m = re.search(r"SUMMARY:\s*AddressSanitizer:\s*([\w-]+)", text)
    if m:
        out["hata_sinifi"] = m.group(1)
    # Erişim türü + boyut: "WRITE of size 200 at 0x..."
    a = re.search(r"\b(READ|WRITE)\s+of\s+size\s+(\d+)", text)
    if a:
        out["erisim"] = a.group(1)
        out["eri_boyut_bayt"] = int(a.group(2))
    # Çökme başlık satırı
    h = re.search(r"ERROR:\s*AddressSanitizer:.*", text)
    if h:
        out["ham_ilk_satir"] = h.group(0).strip()

    # Çerçeveleri topla: (fonksiyon, kaynak_konum|None). Sanitizer interceptor
    # çerçevelerini (__asan_*, __sanitizer_*) atla; ilk uygulama çerçevesi =
    # suçlu (ClusterFuzz/Igor deseni — gürültülü üst çerçeveyi elemek).
    frame_re = re.compile(r"#\d+\s+0x[0-9a-f]+\s+in\s+(\S+)\s+(.+)")
    INTERCEPTOR = re.compile(r"^(__asan|__sanitizer|__interceptor|operator new|malloc|memcpy$)")
    app_frames = []
    for fn, loc in frame_re.findall(text):
        if INTERCEPTOR.search(fn):
            continue
        # loc "dosya:satir:sutun" ya da "(bin+0x..) (BuildId..)" olabilir; yol
        # içeren (/ taşıyan ve BuildId olmayan) gerçek kaynak konumunu say.
        src = loc.split()[0] if loc else ""
        has_src = ("/" in src and "BuildId" not in loc and src.startswith("/"))
        app_frames.append((fn, src if has_src else None))
    # suçlu = kaynak konumu olan ilk uygulama çerçevesi, yoksa ilk uygulama çerçevesi
    culprit = next((f for f in app_frames if f[1]), app_frames[0] if app_frames else None)
    if culprit:
        out["suclu_cerceve"] = culprit[0]
        out["kaynak_konum"] = culprit[1]
    # stack-hash: ilk 3 uygulama çerçevesinin fonksiyon adlarından (konum gürültüsü hariç)
    if app_frames:
        top = "|".join(fn for fn, _ in app_frames[:3])
        out["stack_hash"] = hashlib.sha1(top.encode(), usedforsecurity=False).hexdigest()[:12]
    return out

def main():
    text = open(sys.argv[1]).read() if len(sys.argv) > 1 else sys.stdin.read()
    finding = classify(text)
    gercek_veri = finding["hata_sinifi"] is not None
    print(json.dumps(finding, ensure_ascii=False, indent=2))
    if gercek_veri:
        print("\n[sinifladi] {sinif} ({erisim}, {boyut} bayt) @ {konum}  dedup={hash}".format(
            sinif=finding["hata_sinifi"], erisim=finding["erisim"],
            boyut=finding["eri_boyut_bayt"], konum=finding["kaynak_konum"],
            hash=finding["stack_hash"]))
        sys.exit(0)
    else:
        print("[sinifladi] ASan çökme imzası bulunamadı (temiz çıktı ya da farklı hata).")
        sys.exit(2)

if __name__ == "__main__":
    main()
