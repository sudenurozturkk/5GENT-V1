#!/usr/bin/env bash
# Ubuntu 24.04 için sistem paketleri. Hızlı testler için ilk satır yeter;
# Open5GS derlemesi (make agir-hazirla) için ikinci grup da gerekir.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update
# Çekirdek: Python, derleyici + ASan/libFuzzer çalışma zamanı, yalıtım, git
apt-get install -y --no-install-recommends \
  python3 python3-venv python3-pip clang-18 libclang-rt-18-dev llvm-18 \
  bubblewrap util-linux git make ca-certificates
# Open5GS derlemesi
apt-get install -y --no-install-recommends \
  meson ninja-build flex bison pkg-config \
  libtalloc-dev libsctp-dev libgnutls28-dev libgcrypt-dev libssl-dev libidn11-dev \
  libmongoc-dev libbson-dev libyaml-dev libnghttp2-dev libmicrohttpd-dev \
  libcurl4-gnutls-dev libtins-dev
# clang adı yoksa clang-18'e bağla
command -v clang >/dev/null || ln -s "$(command -v clang-18)" /usr/local/bin/clang
# Ubuntu LLVM araçlarını sürüm ekiyle kurar; 5GENT sürümsüz adları arar
for arac in llvm-profdata llvm-cov llvm-symbolizer; do
  command -v "$arac" >/dev/null || ln -s "$(command -v "$arac-18")" "/usr/local/bin/$arac"
done
