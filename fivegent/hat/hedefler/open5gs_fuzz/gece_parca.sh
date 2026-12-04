#!/usr/bin/env bash
# 5GENT — tek hedefi iki paralel libFuzzer süreciyle, ortak korpusla koşturur
# (libFuzzer süreçleri ortak korpus dizinini periyodik yeniden yükler).
# Kullanım: gece_parca.sh <parca_no> <sure_sn> <hedef>
set -uo pipefail
N="$1"; SURE="$2"; t="$3"
F=/home/claude/fivegent-canli/open5gs-asan-build/open5gs/build-fuzz/tests/fuzzing
S=/home/claude/fivegent-canli/open5gs-asan-build/open5gs/tests/fuzzing
W=/home/claude/fivegent-canli/fuzz-calisma
export ASAN_OPTIONS=detect_leaks=0:halt_on_error=1
mkdir -p "$W/$t/uzun" "$W/$t/crash"
ek=(); [ -f "$S/$t.dict" ] && ek+=("-dict=$S/$t.dict")
for i in a b; do
  ( cd "$W/$t" && "$F/$t" corpus -max_total_time="$SURE" -timeout=10 -rss_limit_mb=3000 \
      -reload=1 -print_final_stats=1 -artifact_prefix="$W/$t/crash/" "${ek[@]}" 2>&1 \
      | grep -a --line-buffered -E '^#[0-9]+[[:space:]]+(pulse|INITED|DONE)|stat::|ERROR: AddressSanitizer|SUMMARY:|==[0-9]+==' \
      > "$W/$t/uzun/gece-$N-$i.log" ) &
done
wait
echo "[$t] gece $N: a=$(grep -aE '^#[0-9]+' "$W/$t/uzun/gece-$N-a.log" | tail -1 | grep -oE 'cov: [0-9]+') b=$(grep -aE '^#[0-9]+' "$W/$t/uzun/gece-$N-b.log" | tail -1 | grep -oE 'cov: [0-9]+') korpus=$(ls "$W/$t/corpus" | wc -l) cokme=$(ls "$W/$t/crash" | wc -l)"
