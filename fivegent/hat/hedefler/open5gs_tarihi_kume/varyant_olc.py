#!/usr/bin/env python3
"""5GENT — tarihi küme: varyant tarayıcının yeniden bulma oranı.

Her düzeltme commit'i C için:
  - C^ (hatalı) ve C (düzeltilmiş) ağaçları git archive ile çıkarılır,
  - varyant_tara.py her ikisinde çalıştırılır,
  - "yeniden bulundu" = C'nin değiştirdiği bir dosyada, C'nin dokunduğu
    satırlara (±PAY) yakın bir aday C^'de var ve C'de aynı (dosya, serbest
    bırakma satırı metni) adayı yok.
Ayrıca her ağaçtaki toplam aday sayısı (yanlış alarm yükü) kaydedilir.

Kullanım: varyant_olc.py <open5gs_git> <kume.json> <cikti.json>
"""
import json, os, re, subprocess, sys, tempfile

PAY = 12
TARA = os.path.join(os.path.dirname(__file__), "..", "open5gs_varyant", "varyant_tara.py")


def agac(repo, rev, hedef):
    os.makedirs(hedef, exist_ok=True)
    a = subprocess.run(["git", "-C", repo, "archive", rev, "lib", "src"], capture_output=True)
    subprocess.run(["tar", "-x", "-C", hedef], input=a.stdout, check=True)


def tara(kok):
    p = subprocess.run([sys.executable, TARA, kok, "8"], capture_output=True, text=True)
    out = []
    for x in json.loads(p.stdout or "[]"):
        x["goreli"] = os.path.relpath(x["dosya"], kok)
        out.append(x)
    return out


def dokunulan_satirlar(repo, c):
    """C^ tarafındaki değişen satır aralıkları: {dosya: [(bas, son)]}"""
    d = subprocess.run(["git", "-C", repo, "diff", "-U0", c + "^", c, "--", "*.c"],
                       capture_output=True, text=True).stdout
    r, dosya = {}, None
    for s in d.split("\n"):
        if s.startswith("--- a/"):
            dosya = s[6:]
        m = re.match(r"^@@ -(\d+)(?:,(\d+))?", s)
        if m and dosya:
            bas = int(m.group(1)); n = int(m.group(2) or 1)
            r.setdefault(dosya, []).append((bas, bas + max(n, 1) - 1))
    return r


def main():
    repo, kume_yolu, cikti = sys.argv[1:4]
    kume = json.load(open(kume_yolu))
    sonuc = []
    for k in kume:
        c = k["commit"]
        with tempfile.TemporaryDirectory() as t:
            agac(repo, c + "^", os.path.join(t, "once"))
            agac(repo, c, os.path.join(t, "sonra"))
            once, sonra = tara(os.path.join(t, "once")), tara(os.path.join(t, "sonra"))
        satir = dokunulan_satirlar(repo, c)
        sonra_imza = {(x["goreli"], x["serbest"], x["kullanim"]) for x in sonra}
        isabet = []
        for x in once:
            for bas, son in satir.get(x["goreli"], []):
                if bas - PAY <= x["satir_serbest"] <= son + PAY and \
                        (x["goreli"], x["serbest"], x["kullanim"]) not in sonra_imza:
                    isabet.append({"dosya": x["goreli"], "satir": x["satir_serbest"]})
                    break
        sonuc.append({**k, "yeniden_bulundu": bool(isabet), "isabet": isabet,
                      "aday_once": len(once), "aday_sonra": len(sonra)})
        print(f'{c} {k["sinif"]:12} {"BULDU" if isabet else "-":6} aday(önce/sonra)={len(once)}/{len(sonra)}  {k["ozet"][:55]}', flush=True)
    json.dump(sonuc, open(cikti, "w"), ensure_ascii=False, indent=1)
    b = sum(1 for s in sonuc if s["yeniden_bulundu"])
    print(f"==> yeniden bulunan: {b}/{len(sonuc)}")


if __name__ == "__main__":
    main()
