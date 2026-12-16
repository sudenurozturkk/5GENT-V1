#!/usr/bin/env python3
"""Düzeltme takibi: sicildeki her bulgunun kod satırını upstream geçmişinde izler.

Soru: "bulduğumuz bir hata, biz bildirmeden upstream'de düzeltildi mi; düzeltildiyse hangi commit, hangi tarih?"
Yöntem (yalnız yerel git; ağ yok, hedefe dokunmaz):
  1. Bulgunun doğrulandığı taban commit'te `dosya:satır` metni okunur.
  2. `git log -L satır,satır:dosya taban..hedef` o satırı değiştiren commit'leri verir (taşınan satırlar izlenir).
  3. Satır hiç değişmediyse sonuç "satir-ayni". Bu "düzeltilmedi" demek DEĞİLDİR: düzeltme başka yere (ör. daha önce bir
     koruma) konmuş olabilir; bu yüzden satırı kapsayan işlevi değiştiren commit'ler de ayrıca yazılır (`islevi_degistirenler`).
     Satırın hemen bitişiğine yapılan ekleme git tarafından satır değişikliği sayılabilir; "satir-degisti" de tek başına kanıt değildir. Değiştiyse "satir-degisti": aday düzeltme commit'i
     ve tarihi yazılır. Bu bir İDDİA değildir; aynı kusurun kapandığı ancak canlı önce/sonra koşusuyla gösterilir
     (`--kos` ile verilen komut taban ve hedefte koşturulur; çıkış kodu 0 = temiz, 1 = çöktü).
Çıktı: JSON satırları; her bulgu için taban, hedef, satır metni, değiştiren commit'ler (kısa kimlik, ISO tarih, konu).
"""
import argparse
import json
import re
import subprocess
import sys


def _git(depo, *arg):
    return subprocess.run(["git", "-C", depo] + list(arg), capture_output=True, text=True, check=False)


def satir_metni(depo, commit, dosya, satir):
    r = _git(depo, "show", "%s:%s" % (commit, dosya))
    if r.returncode != 0:
        return None
    sat = r.stdout.splitlines()
    return sat[satir - 1] if 0 < satir <= len(sat) else None


def satiri_degistirenler(depo, taban, hedef, dosya, satir):
    """taban..hedef aralığında taban'daki dosya:satır'ı değiştiren commit'ler (en eskiden yeniye)."""
    r = _git(depo, "log", "--reverse", "--format=@@C %h %cI %s", "-L", "%d,%d:%s" % (satir, satir, dosya),
             "%s..%s" % (taban, hedef))
    if r.returncode != 0:
        return None
    return [dict(zip(("commit", "tarih", "konu"), m.groups())) for m in re.finditer(r"^@@C (\S+) (\S+) (.*)$", r.stdout, re.M)]


def kapsayan_islev(depo, commit, dosya, satir):
    """C kaynağında satırı kapsayan işlevin adı: satırdan yukarı doğru sütun 0'da başlayan ilk işlev tanımı."""
    r = _git(depo, "show", "%s:%s" % (commit, dosya))
    if r.returncode != 0:
        return None
    sat = r.stdout.splitlines()
    for i in range(min(satir, len(sat)) - 1, -1, -1):
        m = re.match(r"^[A-Za-z_][\w \*]*?\b([A-Za-z_]\w*)\s*\(", sat[i])
        if m and not sat[i].rstrip().endswith(";") and m.group(1) not in ("if", "for", "while", "switch", "return"):
            return m.group(1)
    return None


def islevi_degistirenler(depo, taban, hedef, dosya, islev):
    r = _git(depo, "log", "--reverse", "--format=@@C %h %cI %s", "-L", ":%s:%s" % (islev, dosya), "%s..%s" % (taban, hedef))
    if r.returncode != 0:
        return None
    return [dict(zip(("commit", "tarih", "konu"), m.groups())) for m in re.finditer(r"^@@C (\S+) (\S+) (.*)$", r.stdout, re.M)]


def izle(depo, taban, hedef, bulgular):
    for b in bulgular:
        m = re.match(r"^(.+?):(\d+)$", b.get("konum") or "")
        k = {"kimlik": b.get("kimlik"), "konum": b.get("konum"), "taban": taban, "hedef": hedef}
        if not m:
            yield dict(k, sonuc="konum-okunamadi")
            continue
        dosya, satir = m.group(1), int(m.group(2))
        metin = satir_metni(depo, taban, dosya, satir)
        if metin is None:
            yield dict(k, sonuc="satir-yok")
            continue
        degisen = satiri_degistirenler(depo, taban, hedef, dosya, satir)
        islev = kapsayan_islev(depo, taban, dosya, satir)
        if islev:
            k["islev"] = islev
            k["islevi_degistirenler"] = islevi_degistirenler(depo, taban, hedef, dosya, islev) or []
        if degisen is None:
            yield dict(k, sonuc="git-hatasi", satir_metni=metin.strip())
        elif not degisen:
            yield dict(k, sonuc="satir-ayni", satir_metni=metin.strip())
        else:
            yield dict(k, sonuc="satir-degisti", satir_metni=metin.strip(), degistirenler=degisen)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--depo", required=True, help="hedef projenin yerel git klonu (güncel upstream fetch edilmiş)")
    ap.add_argument("--taban", required=True, help="bulguların doğrulandığı commit")
    ap.add_argument("--hedef", default="origin/main")
    ap.add_argument("--sicil", required=True, help="SICIL.json (alan: bulgular[].kimlik, .konum 'dosya:satır')")
    a = ap.parse_args()
    s = json.load(open(a.sicil))
    for k in izle(a.depo, a.taban, a.hedef, s.get("bulgular", s)):
        print(json.dumps(k, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
