#!/usr/bin/env bash
# build_and_run.sh — 5GENT pipeline mekaniği uçtan uca doğrulama.
#
# Adımlar (hat bileşenleriyle eşleşir):
#   [2] harness derle (libFuzzer + ASan)
#   [3] fuzz çalıştır -> çökme üret
#   [4] çökmeyi küçült (-minimize_crash) + sınıflandır (classify.py)
#
# Hedef: SENTETİK demo_parser (Open5GS DEĞİL). Yalnız izole sandbox.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"
OUT="${1:-/tmp/fivegent_run}"
mkdir -p "$OUT/corpus" "$OUT/artifacts"

echo "== [2] Harness derleniyor (clang -fsanitize=address,fuzzer) =="
clang -g -O1 -fsanitize=address,fuzzer \
    demo_parser/harness.c demo_parser/tlv_parser.c -o "$OUT/fuzz_tlv" || { echo "DERLEME BAŞARISIZ"; exit 1; }
echo "   derlendi: $OUT/fuzz_tlv"

echo "== [3] Fuzzing (en çok 60 sn / 200k koşum, çökünce durur) =="
# Belirlenebilirlik için tohum; çökme düşünce libFuzzer çıkışı != 0 verir.
"$OUT/fuzz_tlv" -max_total_time=60 -runs=200000 -seed=1 \
    -artifact_prefix="$OUT/artifacts/" "$OUT/corpus" > "$OUT/fuzz.log" 2>&1
RC=$?
echo "   libFuzzer çıkış kodu: $RC"
grep -oE "Done [0-9]+ runs|heap-buffer-overflow|stack-buffer-overflow" "$OUT/fuzz.log" | tail -3

CRASH=$(ls -1 "$OUT/artifacts"/crash-* 2>/dev/null | head -1)
if [ -z "$CRASH" ]; then
    echo "SONUÇ: çökme ÜRETİLEMEDİ (bu sentetik hedefte beklenmedik) — log: $OUT/fuzz.log"
    exit 3
fi
echo "   çökme girdisi: $CRASH ($(wc -c < "$CRASH") bayt)"

echo "== [4a] Çökme küçültülüyor (-minimize_crash) =="
"$OUT/fuzz_tlv" -minimize_crash=1 -runs=5000 \
    -exact_artifact_path="$OUT/artifacts/min-crash" "$CRASH" > "$OUT/min.log" 2>&1
MIN="$OUT/artifacts/min-crash"
[ -f "$MIN" ] && echo "   küçültülmüş: $MIN ($(wc -c < "$MIN") bayt)" || MIN="$CRASH"

echo "== [4b] Çökme yeniden üretiliyor + sınıflandırılıyor =="
"$OUT/fuzz_tlv" "$MIN" > "$OUT/repro.log" 2>&1
echo "--- sınıflandırıcı çıktısı ---"
python3 classify.py "$OUT/repro.log"
CLS=$?
echo "----------------------------"
echo "== [5] not: yanlış-alarm/doğrulama ajanı bu demoda yer tutucu; gerçek hatta ayrı bileşen. =="
exit $CLS
