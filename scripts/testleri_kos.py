#!/usr/bin/env python3
"""5GENT test koşucusu: depodaki her test_*.py dosyasını kendi klasöründe koşar.

Her dosyanın çıkış kodunu ve özet satırını yazar; biri bile başarısızsa 1 ile çıkar.
Derleme ağacı, Open5GS ikilisi ya da isteğe bağlı paket gerektiren testler kendini
"[ATLANDI]" diye yazar; atlanan test geçmiş sayılmaz.

Kullanım: python3 scripts/testleri_kos.py [--zaman-asimi SN] [--suzgec ALT_DIZGE]
"""

import argparse
import os
import re
import subprocess
import sys
import time

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OZET = re.compile(r"(SON[UÇ]+.*|GECEN: *\d+ +KALAN: *\d+)", re.IGNORECASE)


def test_dosyalari(suzgec):
    for kok, dizinler, dosyalar in os.walk(KOK):
        dizinler[:] = sorted(d for d in dizinler if d not in (".git", "__pycache__", "node_modules", ".venv"))
        for f in sorted(dosyalar):
            if f.startswith("test_") and f.endswith(".py"):
                yol = os.path.join(kok, f)
                if suzgec is None or suzgec in yol:
                    yield yol


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zaman-asimi", type=int, default=900)
    ap.add_argument("--suzgec")
    a = ap.parse_args()
    kalan, toplam = [], 0
    for yol in test_dosyalari(a.suzgec):
        goreli = os.path.relpath(yol, KOK)
        bas = time.time()
        try:
            r = subprocess.run(
                [sys.executable, os.path.basename(yol)], cwd=os.path.dirname(yol), capture_output=True, text=True, timeout=a.zaman_asimi
            )
            cikti, kod = r.stdout + r.stderr, r.returncode
        except subprocess.TimeoutExpired:
            cikti, kod = "zaman aşımı", 124
        ozet = OZET.findall(cikti)
        atlanan = cikti.count("[ATLANDI]")
        print(
            "%-4s %-55s %5.1f sn  %s%s"
            % (
                "OK" if kod == 0 else "HATA",
                goreli,
                time.time() - bas,
                ozet[-1].strip() if ozet else "(özet yok)",
                "  [%d atlandı]" % atlanan if atlanan else "",
            )
        )
        toplam += 1
        if kod != 0:
            kalan.append(goreli)
            print("\n".join("     | " + s for s in cikti.strip().splitlines()[-15:]))
    print("\n%d dosya, %d başarısız" % (toplam, len(kalan)))
    return 1 if kalan or toplam == 0 else 0


if __name__ == "__main__":
    sys.exit(main())
