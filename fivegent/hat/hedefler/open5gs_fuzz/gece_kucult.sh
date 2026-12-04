#!/usr/bin/env bash
# Korpusu libFuzzer -merge ile küçültür (kapsamı koruyan en küçük alt küme).
set -uo pipefail
t="${1:?hedef}"
F=/home/claude/fivegent-canli/open5gs-asan-build/open5gs/build-fuzz/tests/fuzzing
W=/home/claude/fivegent-canli/fuzz-calisma
export ASAN_OPTIONS=detect_leaks=0
once=$(ls "$W/$t/corpus" | wc -l)
mkdir -p "$W/$t/corpus.yeni"
( cd "$W/$t" && "$F/$t" -merge=1 corpus.yeni corpus > "$W/$t/uzun/merge.log" 2>&1 )
sonra=$(ls "$W/$t/corpus.yeni" | wc -l)
if [ "$sonra" -gt 0 ]; then
  mv "$W/$t/corpus" "$W/$t/corpus.eski" && mv "$W/$t/corpus.yeni" "$W/$t/corpus"
  rm -rf "${W:?}/${t:?}/corpus.eski"
fi
echo "kucultme: $once -> $sonra dosya"
