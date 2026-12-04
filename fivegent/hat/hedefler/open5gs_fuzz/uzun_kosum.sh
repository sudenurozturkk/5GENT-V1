#!/usr/bin/env bash
# 5GENT — upstream libFuzzer harness'lerinin havuz-zehirlemeli ASan derlemesiyle
# eşit süreli koşumu + kapsam (cov/ft) eğrisinin kaydı.
# Not: harness'ler her girdide Open5GS log'u basıyor (6,9 GB/6 dk gördük);
# çıktı yalnız libFuzzer durum satırları + sanitizer raporlarına süzülür.
# Kullanım: uzun_kosum.sh <sure_sn> <hedef1> [hedef2 ...]   (ikişer ikişer paralel)
set -uo pipefail
SURE="${1:?sure}"; shift
F=/home/claude/fivegent-canli/open5gs-asan-build/open5gs/build-fuzz/tests/fuzzing
S=/home/claude/fivegent-canli/open5gs-asan-build/open5gs/tests/fuzzing
W=/home/claude/fivegent-canli/fuzz-calisma
export ASAN_OPTIONS=detect_leaks=0:halt_on_error=1
kos() {
  local t="$1"; local ek=()
  [ -f "$S/$t.dict" ] && ek+=("-dict=$S/$t.dict")
  ( cd "$W/$t" && "$F/$t" corpus -max_total_time="$SURE" -timeout=10 -rss_limit_mb=2048 \
      -print_final_stats=1 -artifact_prefix="$W/$t/crash/" "${ek[@]}" 2>&1 \
      | grep -a --line-buffered -E '^#[0-9]+[[:space:]]+(NEW|REDUCE|pulse|INITED|DONE)|stat::|ERROR: AddressSanitizer|SUMMARY:|^    #[0-9]+ |==[0-9]+==' \
      > "$W/$t/kosum.log" )
  echo "[$t] bitti: $(grep -aoE 'stat::number_of_executed_units: [0-9]+' "$W/$t/kosum.log") cokme=$(ls "$W/$t/crash" | wc -l)"
}
set -- "$@"
while [ $# -gt 0 ]; do
  kos "$1" & P1=$!; shift
  if [ $# -gt 0 ]; then kos "$1" & P2=$!; shift; wait $P2; fi
  wait $P1
done
echo HEPSI_BITTI
