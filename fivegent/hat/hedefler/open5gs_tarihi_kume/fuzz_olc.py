#!/usr/bin/env python3
"""5GENT — tarihi küme: ayrıştırıcı hatalarının fuzzing ile yeniden bulunması.

Magma tarzı "hata geri ekleme": güncel upstream main ağacına bir düzeltme
commit'i TERS uygulanır, ilgili upstream harness'i yeniden derlenir ve BOŞ
korpusla (tohum yanlılığı olmasın) sabit süre fuzzing yapılır.

  bulundu = süre içinde çökme VE çökmenin konumu (5GENT sınıflandırıcısına
            göre) geri alınan dosyalardan birinde / yığında geri alınan bir
            fonksiyon var.

Çökme girdileri depoya KONMAZ; yalnız sonuç bilgisi (süre, sınıf, konum)
kaydedilir.

Kullanım: fuzz_olc.py <kume.json> <cikti.json> [sure_sn]
"""
import json, os, re, signal, subprocess, sys, time

HAT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, HAT)
import siniflandirici  # noqa: E402

W = os.path.expanduser("~/bench/o5gs")
REF = os.path.expanduser("~/open5gs-src")
CALISMA = os.environ.get("FO_CALISMA", os.path.expanduser("~/bench/calisma"))
SURE = int(sys.argv[3]) if len(sys.argv) > 3 else 600


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, **kw)


def temizle():
    sh(f"git -C {W} checkout -- lib src")


def kos(bug):
    c, h = bug["commit"], bug["harness"]
    temizle()
    dosyalar = " ".join(bug.get("dosyalar", ["lib/*.c", "lib/*.h", "src/*.c", "src/*.h"]))
    diff = f"/tmp/fix-{c}.diff"
    sh(f"git -C {REF} show {c} -- {dosyalar} > {diff}")
    r = sh(f"git -C {W} apply -R {diff}")
    if r.returncode != 0:
        return {"durum": "geri-alinamadi", "hata": r.stderr.strip()[:200]}
    degisen = sorted(set(re.findall(r"^\+\+\+ b/(\S+)", open(diff).read(), re.M)))
    fonks = sorted(set(re.findall(r"^@@.*?([a-z_0-9]+)\(", open(diff).read(), re.M)))
    b = sh(f"ninja -C {W}/build-fuzz tests/fuzzing/{h}", timeout=900)
    if b.returncode != 0:
        temizle()
        return {"durum": "derlenemedi", "hata": b.stdout[-300:]}
    ikili = f"{W}/build-fuzz/tests/fuzzing/{h}"
    dict_ = f"{W}/tests/fuzzing/{h}.dict"
    d = os.path.join(CALISMA, c); os.makedirs(d, exist_ok=True)
    surecler = []
    bas = time.time()
    for i in "ab":
        k = os.path.join(d, f"korpus-{i}"); os.makedirs(k, exist_ok=True)
        a = os.path.join(d, f"cokme-{i}"); os.makedirs(a, exist_ok=True)
        ek = f"-dict={dict_}" if os.path.exists(dict_) else ""
        log = open(os.path.join(d, f"log-{i}.txt"), "w")
        # harness'ler her girdide log basıyor (GTP'de 8 dk'da ~10 GB gördük):
        # yalnız libFuzzer durum satırları + sanitizer raporu saklanır.
        suzgec = ("grep -a --line-buffered -E '^#[0-9]+[[:space:]]+(pulse|INITED|DONE)|"
                  "ERROR: AddressSanitizer|ERROR: libFuzzer|SUMMARY|^    #[0-9]+ |FATAL|Assertion|==[0-9]+=='")
        p = subprocess.Popen(f"{ikili} {k} -max_total_time={SURE} -timeout=10 -rss_limit_mb=2048 "
                             f"-artifact_prefix={a}/ {ek} 2>&1 | {suzgec}", shell=True, stdout=log,
                             stderr=subprocess.STDOUT, cwd=d, start_new_session=True,
                             env={**os.environ, "ASAN_OPTIONS": "detect_leaks=0:halt_on_error=1"})
        surecler.append((i, p, log))
    ilk = None
    while any(p.poll() is None for _, p, _ in surecler):
        time.sleep(5)
        for i, p, _ in surecler:
            if ilk is None and os.listdir(os.path.join(d, f"cokme-{i}")):
                ilk = (i, time.time() - bas)
                time.sleep(3)                 # raporun günlüğe yazılması için
                for _, q, _ in surecler:      # biri bulduysa diğerini de durdur
                    if q.poll() is None:
                        try:
                            os.killpg(q.pid, 15)
                        except ProcessLookupError:
                            pass
    for _, p, lg in surecler:
        p.wait(); lg.close()
    temizle()
    if ilk is None:
        return {"durum": "bulunamadi", "sure_sn": SURE, "degisen": degisen}
    metin = open(os.path.join(d, f"log-{ilk[0]}.txt"), errors="replace").read()
    s = siniflandirici.siniflandir(metin)
    konum = s.get("kaynak_konum") or ""
    yigin = " ".join(f for f, _ in siniflandirici._cerceveler(metin))
    eslesti = any(f in konum for f in degisen) or any(re.search(r"\b" + fn + r"\b", yigin) for fn in fonks)
    return {"durum": "bulundu" if eslesti else "ilgisiz-cokme",
            "sure_sn": round(ilk[1]), "hata_sinifi": s.get("hata_sinifi"),
            "kategori": s.get("kategori"), "suclu_cerceve": s.get("suclu_cerceve"),
            "kaynak_konum": re.sub(r"^.*?/(lib|src)/", r"\1/", konum), "degisen": degisen}


def main():
    kume = json.load(open(sys.argv[1])); cikti = sys.argv[2]
    sonuc = json.load(open(cikti)) if os.path.exists(cikti) else []
    yapildi = {s["commit"] for s in sonuc}
    adet = int(os.environ.get("FO_ADET", "0"))
    for bug in kume:
        if bug["commit"] in yapildi:
            continue
        if adet and sum(1 for b in kume if b["commit"] not in yapildi) and adet <= 0:
            break
        r = kos(bug)
        sonuc.append({**bug, **r})
        json.dump(sonuc, open(cikti, "w"), ensure_ascii=False, indent=1)
        adet -= 1
        print(f'{bug["commit"]} {bug["harness"]:24} {r["durum"]:14} {r.get("sure_sn","")}s '
              f'{r.get("hata_sinifi","") or ""} {r.get("kaynak_konum","") or ""}', flush=True)
        if os.environ.get("FO_ADET") and adet <= 0:
            break


if __name__ == "__main__":
    main()
