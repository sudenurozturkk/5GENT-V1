#!/usr/bin/env bash
# 5GENT — uzun koşumu parçalar halinde yürütme (oturum kısıtlı ortamlar için).
# Her çağrı, verilen hedefleri PARALEL olarak SURE saniye koşturur; korpus
# kalıcı olduğu için ardışık parçalar kesintisiz bir koşuma eşdeğerdir.
# Her parçanın süzülmüş günlüğü uzun/<hedef>/parca-<n>.log olarak saklanır.
# Kullanım: parca_kosum.sh <parca_no> <sure_sn> <hedef...>
set -uo pipefail
N="$1"; SURE="$2"; shift 2
F=/home/claude/fivegent-canli/open5gs-asan-build/open5gs/build-fuzz/tests/fuzzing
S=/home/claude/fivegent-canli/open5gs-asan-build/open5gs/tests/fuzzing
W=/home/claude/fivegent-canli/fuzz-calisma
export ASAN_OPTIONS=detect_leaks=0:halt_on_error=1
for t in "$@"; do
  mkdir -p "$W/$t/uzun" "$W/$t/crash"
  ek=(); [ -f "$S/$t.dict" ] && ek+=("-dict=$S/$t.dict")
  ( cd "$W/$t" && "$F/$t" corpus -max_total_time="$SURE" -timeout=10 -rss_limit_mb=4096 \
      -print_final_stats=1 -artifact_prefix="$W/$t/crash/" "${ek[@]}" 2>&1 \
      | grep -a --line-buffered -E '^#[0-9]+[[:space:]]+(NEW|REDUCE|pulse|INITED|DONE)|stat::|ERROR: AddressSanitizer|SUMMARY:|==[0-9]+==' \
      > "$W/$t/uzun/parca-$N.log" ) &
done
wait
for t in "$@"; do
  L="$W/$t/uzun/parca-$N.log"
  echo "[$t] parca $N: $(grep -aE '^#[0-9]+' "$L" | tail -1 | grep -oE 'cov: [0-9]+ ft: [0-9]+ corp: [0-9]+') cokme=$(ls "$W/$t/crash" | wc -l)"
done
