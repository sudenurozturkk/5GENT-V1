#!/usr/bin/env bash
#
# kos_ve_siniflandir.sh — Open5GS'in gerçek in-tree libFuzzer koşum takımından
# birini ASan altında belirli bir süre koşturur, çıktısını 5GENT hattının
# [4] sınıflandırıcı + [5] doğrulayıcı bileşenlerine verir.
#
# Hat akışı: [3] fuzzing motoru (gerçek Open5GS ayrıştırıcısı) → [4] sınıflandır
#            → [5] doğrula (gerçek-aday / yanlış-alarm).
#
# Kullanım:
#   ./kos_ve_siniflandir.sh <build_fuzz_dizini> [fuzzer_adi] [saniye]
# Örn:
#   ./kos_ve_siniflandir.sh /tmp/open5gs_fuzz_build/open5gs/build_fuzz pfcp_message_fuzz 90
#
# NOT: yamalı güncel 2.8.0'da çökme beklenmez (temiz = "bulamadık ≠ yok").
# Gerçek çökme yolu için bkz. ../open5gs_gercek/ (yamasız #1247 part[8] sınıfı).
set -euo pipefail

BUILD="${1:?build_fuzz dizini gerekli}"
FUZZER="${2:-pfcp_message_fuzz}"
SURE="${3:-60}"
BURADA="$(cd "$(dirname "$0")" && pwd)"

BIN="$BUILD/tests/fuzzing/$FUZZER"
[ -x "$BIN" ] || { echo "HATA: $BIN yok (önce ./derle_fuzz.sh)"; exit 1; }

# tohum corpus: kaynak ağacındaki <fuzzer>_seed_corpus.zip
SRCFUZZ="$(cd "$BUILD/.." && pwd)/tests/fuzzing"
CORPZIP="$SRCFUZZ/${FUZZER%_fuzz}_fuzz_seed_corpus.zip"
WORK="$(mktemp -d)"
CORP="$WORK/corpus"; mkdir -p "$CORP"
[ -f "$CORPZIP" ] && unzip -o -q "$CORPZIP" -d "$CORP" || true
LOG="$WORK/$FUZZER.log"

echo "[3] $FUZZER $SURE s koşuyor (ASan, tohum=$(find "$CORP" -type f|wc -l))..."
set +e
ASAN_OPTIONS=detect_leaks=0:abort_on_error=1 \
  "$BIN" -max_total_time="$SURE" -print_final_stats=1 "$CORP" >"$LOG" 2>&1
RC=$?
set -e

echo "[3] bitiş kodu=$RC"
grep -E "Done .* runs|stat::average_exec_per_sec|cov: [0-9]" "$LOG" | tail -3 || true

# Çökme oldu mu? (libFuzzer crash artefaktı ya da ASan SUMMARY)
CRASH=$(ls crash-* 2>/dev/null | head -1 || true)
if grep -q "ERROR: AddressSanitizer" "$LOG" || [ -n "$CRASH" ]; then
  echo "[3] ÇÖKME yakalandı → [4]/[5]'e veriliyor"
  python3 "$BURADA/siniflandir_dogrula.py" "$LOG" || true
else
  echo "[4] ASan çökme imzası yok → TEMİZ."
  echo "    ($FUZZER, güncel yamalı sürüm, $SURE s bütçe: çökme görülmedi."
  echo "     'bulamadık ≠ yok' — bu, ayrıştırıcıda açık YOKTUR anlamına gelmez.)"
fi
rm -rf "$WORK"
