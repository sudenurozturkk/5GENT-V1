#!/usr/bin/env bash
#
# derle_fuzz.sh — Open5GS'in KENDİ in-tree libFuzzer koşum takımlarını
# (tests/fuzzing/) ASan + libFuzzer ile izole sandbox'ta derler.
#
# ÖNEMLİ BULGU (15 Kasım 2026 gece turu 4): Open5GS deposu, 5G çekirdek
# protokol ayrıştırıcıları için BAKIMLI libFuzzer koşum takımları ZATEN
# içeriyor (tests/fuzzing/: pfcp-message-fuzz.c, nas-5gs-message-fuzz.c,
# gtp-message-fuzz.c, ngap, s1ap, sbi-*). Ayrıca .github/workflows/cifuzz.yml
# ile OSS-Fuzz/CIFuzz entegrasyonu var. Yani "Open5GS ayrıştırıcılarına
# harness yazmak" ZATEN yapılmış durumda ("bulamadık ≠ yok"). 5GENT'ın
# [2] harness-üreten ajanının değeri, bu kapsamın DIŞINDA kalan yerlerdir
# (bkz. README.md "Özgünlük/kapsam" bölümü).
#
# Bu betik yalnız DERLER (çalıştırmaz). Çalıştırma + sınıflandırma:
# kos_ve_siniflandir.sh.
#
# Kurallara uyum: yalnız açık kaynak hedef, izole sandbox, gerçek operatör
# ağına dokunma yok, sorumlu ifşa, depo gizli (proje kuralları). Yasak terim yok.
#
# Ölçülen ortam (15 Kasım 2026): izole bulut sandbox, 2 çekirdek, clang
# 18.1.3, Ubuntu 24.04. Open5GS HEAD 117fd26b (2.8.0).
set -euo pipefail

ISDIZIN="${1:-/tmp/open5gs_fuzz_build}"
OPEN5GS_REPO="${OPEN5GS_REPO:-https://github.com/open5gs/open5gs.git}"
HEDEFLER=(pfcp_message_fuzz nas_5gs_message_fuzz gtp_message_fuzz)

echo "[*] Araç uygunluğu (bu sandbox'ta standart depolardan tamamlanır):"
echo "    apt: libclang-rt-18-dev libtalloc-dev libsctp-dev libgnutls28-dev \\"
echo "         libgcrypt-dev libssl-dev libidn11-dev libmongoc-dev libbson-dev \\"
echo "         libyaml-dev libnghttp2-dev libmicrohttpd-dev libcurl4-gnutls-dev \\"
echo "         libtins-dev flex bison"
echo "    pip: meson (ninja apt'ten)"

mkdir -p "$ISDIZIN" && cd "$ISDIZIN"
if [ ! -d open5gs/.git ]; then
  echo "[*] Open5GS klonlanıyor (depth 1)..."
  git clone --depth 1 "$OPEN5GS_REPO" open5gs
fi
cd open5gs
echo "[*] HEAD: $(git rev-parse HEAD)  ($(git log -1 --format=%ci))"

export CC=clang CXX=clang++
rm -rf build_fuzz
# -Dfuzzing=true            : tests/fuzzing/ hedeflerini etkinleştirir
# -Dlib_fuzzing_engine      : standalone libFuzzer motoru (-fsanitize=fuzzer)
# -Db_sanitize=address      : ASan
# -Db_lundef=false          : clang+ASan paylaşımlı kitaplık linkinde gerekli
# -fsanitize=fuzzer-no-link : TÜM derleme birimlerini SanitizerCoverage ile
#                             örnekle (kapsam güdümlü fuzzing için şart)
# -Wno-...compound-token    : clang'ın freeDiameter (4G) üzerindeki Werror'u
#                             (pfcp/nas/gtp hedefleri bunu çekmez; yine de güvenli)
meson setup build_fuzz \
  -Dfuzzing=true \
  -Dlib_fuzzing_engine=-fsanitize=fuzzer \
  -Db_sanitize=address \
  -Db_lundef=false \
  -Dc_args='-fsanitize=fuzzer-no-link -Wno-error=compound-token-split-by-macro -Wno-compound-token-split-by-macro -g -O1' \
  -Dcpp_args='-fsanitize=fuzzer-no-link -g -O1'

echo "[*] Hedefler derleniyor: ${HEDEFLER[*]}"
NINJA_HEDEF=()
for h in "${HEDEFLER[@]}"; do NINJA_HEDEF+=("tests/fuzzing/$h"); done
t0=$(date +%s)
ninja -C build_fuzz "${NINJA_HEDEF[@]}"
echo "[*] Derleme süresi: $(( $(date +%s) - t0 )) s (ölçüm: 2 çekirdekte ~14 s)"

for h in "${HEDEFLER[@]}"; do
  f="build_fuzz/tests/fuzzing/$h"
  [ -x "$f" ] && echo "    ✓ $f  ($(du -h "$f"|cut -f1), asan_init=$(nm "$f"|grep -c __asan_init))" \
             || { echo "    ✗ $h YOK"; exit 1; }
done
echo "[*] Tamam. Çalıştırma: ./kos_ve_siniflandir.sh $ISDIZIN/open5gs/build_fuzz"
