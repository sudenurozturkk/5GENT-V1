#!/usr/bin/env bash
# 5GENT — Open5GS tam NF suite ASan derleme reçetesi (fizibilite kanıtı)
# İzole bulut sandbox'ta 15 Kasım 2026 koşumuyla doğrulandı:
#   clang 18.1.3, meson 1.12.1, ninja 1.11.1, 2 çekirdek -> 4721 hedef ~6,4 dk.
#   12 adet 5G NF ikilisi (amf/smf/upf/nrf/ausf/udm/udr/pcf/bsf/nssf/scp/sepp)
#   __asan_init ile instrumented üretildi.
# Ölçülen koşum logu: testlogs/open5gs-nf-asan-derleme-2026-11-15.log
#
# KURAL: yalnız açık kaynak hedef, izole sandbox, gerçek operatör ağına dokunma.
# Bu script Open5GS'i YALNIZ DERLER; hiçbir NF'yi çalıştırmaz (çalıştırma MongoDB +
# netns + UERANSIM ister; ayrı ve gözetimli adım).
set -euo pipefail

WORK="${1:-$(pwd)/open5gs-asan-build}"
JOBS="$(nproc)"
mkdir -p "$WORK"; cd "$WORK"

echo "[1/4] Araç zinciri + derleme bağımlılıkları (apt/pip) ..."
# clang zaten varsayılır. meson + ASan runtime + Open5GS bağımlılıkları:
apt-get update -q
apt-get install -y -q \
  clang libclang-rt-18-dev ninja-build pkg-config cmake flex bison \
  build-essential libsctp-dev libgnutls28-dev libgcrypt-dev libssl-dev \
  libidn11-dev libmongoc-dev libbson-dev libyaml-dev libnghttp2-dev \
  libmicrohttpd-dev libcurl4-gnutls-dev libtins-dev libtalloc-dev libc-ares-dev
pip install --break-system-packages meson || pip install meson

echo "[2/4] Open5GS klonu (depth 1) ..."
[ -d open5gs ] || git clone --depth 1 https://github.com/open5gs/open5gs.git
cd open5gs

echo "[3/4] meson setup (ASan) ..."
export CC=clang CXX=clang++
# b_lundef=false: clang+ASan ile paylaşımlı kütüphane linki için gerekli (meson uyarır).
# c_args suppress: freeDiameter (4G Diameter subproject) clang'ın
#   -Werror,-Wcompound-token-split-by-macro hatasında durur; bu uyarıyı bastırır.
#   (5G NF'lerini etkilemez; yalnız 4G EPC yığını.)
meson setup build-asan \
  -Db_sanitize=address \
  -Db_lundef=false \
  -Dbuildtype=debugoptimized \
  -Dc_args="-Wno-compound-token-split-by-macro -Wno-error=compound-token-split-by-macro"

echo "[4/4] ninja derleme ($JOBS çekirdek) ..."
time ninja -C build-asan

echo "=== 5G NF ikilileri ==="
for nf in amf smf upf nrf ausf udm udr pcf bsf nssf scp sepp; do
  find build-asan -type f -name "open5gs-${nf}d" -printf "  %p\n"
done
echo "=== ASan teyidi (amfd) ==="
nm "$(find build-asan -name open5gs-amfd | head -1)" | grep -c __asan_init \
  | sed 's/^/  __asan_init sembolü: /'
echo "BİTTİ. Gerçek SBI parse_multipart: lib/sbi/message.c (guard'lı 2.8.0)."
