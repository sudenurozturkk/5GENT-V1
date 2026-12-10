#!/usr/bin/env bash
# 5GENT — GTPv2-C canlı labı için Open5GS derlemesi (ASan + UBSan + kaynak tabanlı kapsam).
#
# Kullanım: bash fivegent/lab/gtpc_derle.sh <çalışma_dizini> [open5gs_rev]
# Çıktı: <çalışma_dizini>/open5gs/build-gtpc/src/{sgwc,sgwu,upf,smf}/open5gs-*d
#
# SGW-C/SGW-U SCTP kullanmaz; AMF labındaki usrsctp yerel değişikliği burada gerekmez. Kaynak değiştirilmez.
set -euo pipefail
WORK="${1:?çalışma dizini}"; REV="${2:-main}"; INSA="${INSA:-build-gtpc}"
mkdir -p "$WORK"; cd "$WORK"
[ -d open5gs ] || git clone -q https://github.com/open5gs/open5gs.git
cd open5gs
git checkout -q "$REV"
echo "open5gs: $(git log -1 --format='%H %cd')"
export CC=clang CXX=clang++
C_ARGS="-fno-sanitize=alignment,function -fno-sanitize-recover=undefined -g -O1 \
 -Wno-error=compound-token-split-by-macro -Wno-compound-token-split-by-macro \
 -fprofile-instr-generate -fcoverage-mapping"
[ -d "$INSA" ] || meson setup "$INSA" -Db_sanitize=address,undefined -Db_lundef=false -Dbuildtype=debug \
  -Dc_args="$C_ARGS" -Dc_link_args=-fprofile-instr-generate -Dcpp_link_args=-fprofile-instr-generate
ninja -C "$INSA" -j"$(nproc)" src/sgwc/open5gs-sgwcd src/sgwu/open5gs-sgwud src/upf/open5gs-upfd src/smf/open5gs-smfd
for nf in sgwc sgwu upf smf; do ls -la "$INSA/src/$nf/open5gs-${nf}d"; done
