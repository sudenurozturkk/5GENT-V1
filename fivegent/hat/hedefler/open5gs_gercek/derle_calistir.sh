#!/usr/bin/env bash
# derle_calistir.sh — 5GENT: GERÇEK Open5GS SBI multipart ayrıştırıcısını
# ASan + libFuzzer ile derler ve #1247 (part[8]) taşmasını izole sandbox'ta
# yeniden-bulur. Regresyon ayracı: YAMASIZ çöker, YAMALI çökmez.
#
# Gereksinim: clang + compiler-rt (libclang-rt-18-dev: libFuzzer+ASan runtime),
#             python3. Open5GS'in TAMAMI derlenmez; yalnız gerçek ayrıştırıcı +
#             gerçek geri çağrımlar izole edilir (bkz. README.md).
#
# Kurallara uyum: yalnız açık kaynak hedef, izole sandbox, gerçek operatör ağına
# dokunulmaz. "Yeni açık" iddiası yoktur; bilinen, yamalı bir sınıf (#1247,
# v2.4.0'da düzeldi) kaynaktan yeniden üretilir.
set -u
cd "$(dirname "$0")"
CLANG="${CLANG:-clang}"
SRC="parse_multipart_harness.c open5gs_kaynak/multipart_parser.c"
OUT="${OUT:-/tmp/fivegent_gercek}"
mkdir -p "$OUT" tohum
SINIF="../../siniflandirici.py"

echo "== [0] toolchain =="
$CLANG --version | head -1
ls /usr/lib/llvm-*/lib/clang/*/lib/linux/ 2>/dev/null | grep -q fuzzer \
  && echo "libFuzzer/ASan runtime: VAR" || { echo "HATA: compiler-rt yok (apt: libclang-rt-18-dev)"; exit 1; }

echo "== [1] tohum üret (3 ve 9 bölüm) =="
python3 tohum_uret.py 3 tohum/multipart_3part.bin
python3 tohum_uret.py 9 tohum/multipart_9part.bin

echo "== [2] derle: YAMASIZ (d919b274^) ve YAMALI (v2.7.2), hem replay hem fuzzer =="
$CLANG -I. -g -O1 -fsanitize=address -DFIVEGENT_REPLAY               $SRC -o "$OUT/replay_yamasiz" || exit 1
$CLANG -I. -g -O1 -fsanitize=address -DFIVEGENT_REPLAY -DFIVEGENT_YAMALI $SRC -o "$OUT/replay_yamali"  || exit 1
$CLANG -I. -g -O1 -fsanitize=address,fuzzer                        $SRC -o "$OUT/fuzz_yamasiz"  || exit 1
$CLANG -I. -g -O1 -fsanitize=address,fuzzer -DFIVEGENT_YAMALI        $SRC -o "$OUT/fuzz_yamali"   || exit 1
echo "derleme tamam"

echo "== [3] REPLAY doğrulama (deterministik) =="
echo "-- YAMALI, 3 bölüm (beklenen: num_of_part=3, çökme yok):"
ASAN_OPTIONS=detect_leaks=0 "$OUT/replay_yamali" tohum/multipart_3part.bin
echo "-- YAMALI, 9 bölüm (beklenen: 8'de kapanır, ÇÖKME YOK = guard çalışır):"
ASAN_OPTIONS=detect_leaks=0 "$OUT/replay_yamali" tohum/multipart_9part.bin
echo "-- YAMASIZ, 9 bölüm (beklenen: ASan stack-buffer-overflow):"
ASAN_OPTIONS=detect_leaks=0 "$OUT/replay_yamasiz" tohum/multipart_9part.bin > "$OUT/asan_yamasiz.txt" 2>&1
grep -E 'ERROR: AddressSanitizer|SUMMARY' "$OUT/asan_yamasiz.txt" | head -2

echo "== [4] libFuzzer YAMASIZ: tohumdan yeniden-bul (garantili demo) =="
cp tohum/*.bin "$OUT/"
ASAN_OPTIONS=detect_leaks=0 "$OUT/fuzz_yamasiz" -runs=300000 -max_total_time=40 \
   -artifact_prefix="$OUT/crash_" "$OUT" 2>&1 | grep -E 'AddressSanitizer|SUMMARY|Test unit written' | head -4

echo "== [5] hat bileşeni [4] (sınıflandırıcı) GERÇEK çökme üstünde =="
python3 "$SINIF" "$OUT/asan_yamasiz.txt"

echo "== [NOT] YAMALI serbest-mutasyon gözlemi (ayrı sınıf) =="
echo "   libFuzzer YAMALI yapıyı mutasyonla ogs_assert'e düşürür (yinelenen"
echo "   Content-Type başlığı -> abort). Bu BELLEK BOZULMASI DEĞİL; iddialı bir"
echo "   güvenlik bulgusu için [5] doğrulamasının eleyeceği aday. Bkz. README.md."
echo "== bitti =="
