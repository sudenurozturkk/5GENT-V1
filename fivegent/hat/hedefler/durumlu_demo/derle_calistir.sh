#!/usr/bin/env bash
# derle_calistir.sh — durumlu (stateful) demo: durumlu vs durumsuz sürücü karşıtlığı.
#
# Kanıtlar:
#   (1) DURUMLU sürücü + YAMASIZ hedef + ulaşma-dizisi tohumu -> ASan taşması.
#   (2) DURUMLU sürücü + YAMALI hedef -> çökme yok (regresyon ayracı).
#   (3) DURUMSUZ sürücü + YAMASIZ hedef -> çökme yok (derin duruma ulaşılamaz).
#
# Gereksinim: clang + libFuzzer/ASan runtime (libclang-rt-18-dev).
# Taze sandbox'ta runtime yoksa: sudo apt-get update && \
#   sudo apt-get install -y libclang-rt-18-dev
set -u
BURASI="$(cd "$(dirname "$0")" && pwd)"
IS="$(mktemp -d)"
trap 'rm -rf "$IS"' EXIT
cd "$IS"

CC=${CC:-clang}
BAYRAK="-g -O1 -fsanitize=address,fuzzer -I $BURASI"

echo "== [0] Ulaşma-dizisi tohumları üretiliyor (durum_dizileyici.py) =="
python3 "$BURASI/durum_dizileyici.py" 64 "$IS/tohum_tasma.bin"   # >32 -> taşma
python3 "$BURASI/durum_dizileyici.py" 16 "$IS/tohum_guvenli.bin" # <=32 -> güvenli

echo
echo "== [1] DURUMLU sürücü + YAMASIZ hedef (taşma beklenir) =="
$CC $BAYRAK "$BURASI/nf_harness.c" "$BURASI/nf_oturum.c" -o durumlu_yamasiz || exit 2
./durumlu_yamasiz -runs=0 "$IS/tohum_tasma.bin" 2>&1 | grep -E "AddressSanitizer|SUMMARY|overflow" | head -4
echo "exit: ${PIPESTATUS[0]}  (0 = çökme yok, !=0 = çökme)"

echo
echo "== [2] DURUMLU sürücü + YAMALI hedef (çökme beklenmez) =="
$CC $BAYRAK -DNF_YAMALI "$BURASI/nf_harness.c" "$BURASI/nf_oturum.c" -o durumlu_yamali || exit 2
./durumlu_yamali -runs=0 "$IS/tohum_tasma.bin" >/dev/null 2>&1
echo "exit: $?  (0 = çökme yok = guard çalıştı)"

echo
echo "== [3] DURUMSUZ sürücü + YAMASIZ hedef (çökme beklenmez: derin duruma ulaşılamaz) =="
$CC $BAYRAK -DDURUMSUZ "$BURASI/nf_harness.c" "$BURASI/nf_oturum.c" -o durumsuz_yamasiz || exit 2
# Durumsuz sürücüye düz 64 baytlık profil ver; tek mesaj INIT'te reddedilir.
python3 -c "open('$IS/duz64.bin','wb').write(b'A'*64)"
./durumsuz_yamasiz -runs=0 "$IS/duz64.bin" >/dev/null 2>&1
echo "exit: $?  (0 = çökme yok = durumsuz fuzzing bu hatayı kaçırır)"

echo
echo "== [4] DURUMLU sürücü, libFuzzer tohumdan keşif (kısa bütçe) =="
cp "$IS/tohum_tasma.bin" "$IS/corpus_seed.bin"
./durumlu_yamasiz -runs=200000 -artifact_prefix="$IS/crash-" "$IS/corpus_seed.bin" 2>&1 | grep -E "AddressSanitizer|SUMMARY" | head -2
echo "exit: ${PIPESTATUS[0]}"
