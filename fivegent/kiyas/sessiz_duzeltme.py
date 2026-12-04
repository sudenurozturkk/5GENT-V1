#!/usr/bin/env python3
"""Sessiz düzeltme madencisi: güvenlik düzeltmesi gibi GÖRÜNEN değişiklikleri commit iletisine değil FARKA bakarak bulur.

Neden (28 Kasım 2026): Bench-v0 adayları commit iletisindeki anahtar sözcüklerle (fix, crash, overflow, DoS, sec…) seçilmişti.
Desen kataloğu düzeltme öncesi sürümlerde, kesik IPv6 iç paketle `decode_ipv6_header` içinde bir heap-buffer-overflow
okuması buldu. Düzeltme `21ef6bd35` ("merge main branch", 9 Haziran 2026) adlı ezilmiş bir commit'in içindeydi; iletide hiçbir
iz yoktu, bu yüzden kümeye girmemişti.

Puan (eklenen satırlara bakar, yalnız seçilen dizinlerde):
  +3  ogs_assert/ogs_fatal silinip aynı işlevde hata dönüşü eklenmiş (assert -> zarif hata)
  +2  uzunluk/sınır denetimi eklenmiş: if (... len|length|size|sizeof ... <|>|<=|>= ...)  ya da  ... >= OGS_MAX_...
  +1  "too short|truncated|invalid|exceed|overflow|out of range" içeren yeni ogs_error
  +1  yeni NULL denetimi (if (!x) / == NULL) ardından return
İleti anahtar sözcük içeriyorsa "iletide_iz": true. Sessiz adaylar = yüksek puan + iletide iz yok.
Kullanım: python3 sessiz_duzeltme.py <depo> <başlangıç>..<bitiş> [lib/pfcp src/upf lib/gtp]
"""
import re
import subprocess
import sys

ILETI = re.compile(r"\b(fix|crash|overflow|dos|sec|security|assert|abort|oob|out[- ]of[- ]bounds|cve|harden|bound|validate|"
                   r"reject|malformed|invalid|null)\b", re.I)
SINIR = re.compile(r"^\+.*\bif\s*\(.*\b(len|length|size|sizeof|remaining|buflen|plen)\b.*(<|>|<=|>=).*\)|^\+.*\bif\s*\(.*>=?\s*OGS_MAX_", re.I)
HATA_ILETI = re.compile(r"^\+.*ogs_error\(.*(too short|truncated|invalid|exceed|overflow|out of range|malformed)", re.I)
NULL_DENETIM = re.compile(r"^\+\s*if\s*\(\s*(!\s*\w|\w+(->\w+)*\s*==\s*NULL)")
ASSERT_SIL = re.compile(r"^-\s*ogs_(assert|fatal|expect_or_return)\b")
HATA_DONUS = re.compile(r"^\+\s*return\s+(OGS_ERROR|NULL|false|-1|OGS_PFCP_CAUSE_\w+)\s*;")


def git(depo, *a):
    return subprocess.run(["git", "-C", depo] + list(a), capture_output=True, text=True, errors="replace").stdout


def puanla(fark):
    p, neden = 0, []
    satirlar = fark.splitlines()
    sil = sum(1 for l in satirlar if ASSERT_SIL.match(l))
    don = sum(1 for l in satirlar if HATA_DONUS.match(l))
    if sil and don:
        p += 3 * min(sil, don); neden.append("assert->hata x%d" % min(sil, don))
    s = sum(1 for l in satirlar if SINIR.match(l))
    if s:
        p += 2 * s; neden.append("sınır denetimi x%d" % s)
    h = sum(1 for l in satirlar if HATA_ILETI.match(l))
    if h:
        p += h; neden.append("hata iletisi x%d" % h)
    n = sum(1 for l in satirlar if NULL_DENETIM.match(l))
    if n:
        p += n; neden.append("NULL denetimi x%d" % n)
    return p, neden


def tara(depo, aralik, dizinler=("lib/pfcp", "src/upf", "lib/gtp")):
    out = []
    for satir in git(depo, "log", "--format=%h%x09%ad%x09%s", "--date=short", aralik, "--", *dizinler).splitlines():
        h, tarih, konu = satir.split("\t", 2)
        fark = git(depo, "show", "--format=", "-U0", h, "--", *dizinler)
        p, neden = puanla(fark)
        if p:
            out.append({"commit": h, "tarih": tarih, "konu": konu, "puan": p, "neden": neden,
                        "iletide_iz": bool(ILETI.search(konu + " " + git(depo, "log", "-1", "--format=%b", h)))})
    return sorted(out, key=lambda x: -x["puan"])


if __name__ == "__main__":
    depo, aralik = sys.argv[1], sys.argv[2]
    d = sys.argv[3:] or ("lib/pfcp", "src/upf", "lib/gtp")
    r = tara(depo, aralik, d)
    print("aday: %d, iletide iz OLMAYAN: %d" % (len(r), sum(1 for x in r if not x["iletide_iz"])))
    for x in [x for x in r if not x["iletide_iz"]][:25]:
        print("  %s %s p=%d %-45s %s" % (x["commit"], x["tarih"], x["puan"], x["konu"][:45], ", ".join(x["neden"])))
