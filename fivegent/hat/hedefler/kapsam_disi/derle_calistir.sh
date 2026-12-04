#!/usr/bin/env bash
# derle_calistir.sh — 5GENT [2] ajanı OSS-Fuzz KAPSAMI DIŞI demo (uçtan uca).
#
# Gösterir: [2] harness-üreten ajan, "doğrudan" OLMAYAN (çıktı-argümanlı) bir
# imza için harness'i OTOMATİK üretir ve derler; sonra o harness YAMASIZ hedefte
# yığın-taşmasını libFuzzer ile yeniden-bulur, YAMALI hedefte bulmaz (regresyon
# ayracı). Hedef SENTETİK'tir (gerçek Open5GS değil) — bkz. tlv_ayikla.h.
#
# İzole sandbox; gerçek operatör ağına dokunulmaz. Araç: clang+ASan+libFuzzer.
# Gerekirse: apt-get update && apt-get install -y libclang-rt-18-dev
set -euo pipefail
cd "$(dirname "$0")"
HAT_KOK="$(cd ../.. && pwd)"
IS="$(mktemp -d)"
trap 'rm -rf "$IS"' EXIT

echo "== [2] ajanı: çıktı-argümanlı imza için harness üret+derle =="
python3 "$HAT_KOK/harness_ajani.py" tlv_ayikla.c tlv_ayikla.h

# Ajanın ürettiği harness'i yeniden üretip iki kipte derle (ajan .c/.h'yi okur).
python3 - "$HAT_KOK" <<'PY' > "$IS/harness.c"
import sys; sys.path.insert(0, sys.argv[1])
import harness_ajani as h
c = h.fonksiyon_cozumle("tlv_ayikla.h")
sys.stdout.write(h.uret(c, "tlv_ayikla.h"))
PY
echo "== üretilen harness: =="; sed 's/^/   /' "$IS/harness.c"

mkdir -p tohum
[ -f tohum/kucuk_tlv.bin ] || printf '\x01\x00\x02AB' > tohum/kucuk_tlv.bin
# Yazılabilir korpus geçicidir; tohum/ yalnız-okunur tohum olarak kalır.
KORPUS="$IS/korpus"; mkdir -p "$KORPUS"; cp tohum/* "$KORPUS"/ 2>/dev/null || true

echo; echo "== YAMASIZ (sınır denetimsiz): libFuzzer çökme arıyor =="
clang -g -O1 -fsanitize=address,fuzzer -I. "$IS/harness.c" tlv_ayikla.c -o "$IS/fuzz_yamasiz"
set +e
"$IS/fuzz_yamasiz" -runs=200000 -max_len=64 "$KORPUS" > "$IS/yamasiz.log" 2>&1
RC=$?
set -e
if grep -q "buffer-overflow\|AddressSanitizer" "$IS/yamasiz.log"; then
  echo "  SONUÇ: çökme yeniden-bulundu (beklenen)"
  grep -m1 "ERROR: AddressSanitizer" "$IS/yamasiz.log" | sed 's/^/   /'
else
  echo "  SONUÇ: çökme bulunamadı (BEKLENMEDİK) rc=$RC"; tail -5 "$IS/yamasiz.log"; exit 1
fi

echo; echo "== YAMALI (guard'lı): aynı harness, çökme OLMAMALI =="
clang -g -O1 -DTLV_YAMALI -fsanitize=address,fuzzer -I. "$IS/harness.c" tlv_ayikla.c -o "$IS/fuzz_yamali"
set +e
"$IS/fuzz_yamali" -runs=200000 -max_len=64 "$KORPUS" > "$IS/yamali.log" 2>&1
set -e
if grep -q "buffer-overflow\|AddressSanitizer" "$IS/yamali.log"; then
  echo "  SONUÇ: YAMALI çöktü (BEKLENMEDİK)"; tail -5 "$IS/yamali.log"; exit 1
else
  echo "  SONUÇ: YAMALI temiz (guard çalışıyor) = regresyon ayracı"
fi
echo; echo "TAMAM: [2] ajanı kapsam-dışı çıktı-argümanlı imzayı uçtan uca harness'ledi."
