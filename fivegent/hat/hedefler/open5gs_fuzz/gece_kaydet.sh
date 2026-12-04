#!/usr/bin/env bash
# Gece koşumu günlüklerini depoya süzerek kopyalar ve commit+push eder.
set -uo pipefail
t=sbi_request_fuzz
W=/home/claude/fivegent-canli/fuzz-calisma
O=/work/5gent/fivegent/hat/hedefler/open5gs_fuzz/gece-2026-11-26
mkdir -p "$O"
for f in "$W/$t"/uzun/gece-*.log; do
  grep -aE '^#[0-9]+[[:space:]]+(pulse|INITED|DONE)|stat::|SUMMARY' "$f" > "$O/$(basename "$f")"
done
ls "$W/$t/crash" > "$O/cokmeler.txt"
cp "$W/$t"/crash/* "$O/" 2>/dev/null || true
cd /work/5gent
git add fivegent/hat/hedefler/open5gs_fuzz/gece_parca.sh fivegent/hat/hedefler/open5gs_fuzz/gece_kaydet.sh "$O"
git commit -q -m "fivegent: gece koşumu ara kayıt ($(date +%H:%M))

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01Hhn7ec6BJmD1LmMgRsSDEb" && git push -q 2>&1 | grep -v "moved\|new location\|gelistirme-deposu.git"
git log --oneline -1
