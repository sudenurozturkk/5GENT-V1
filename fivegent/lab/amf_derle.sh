#!/usr/bin/env bash
# 5GENT — AMF NGAP/NAS canlı labı için Open5GS derlemesi (ASan + UBSan + kaynak tabanlı kapsam).
#
# Kullanım: bash fivegent/lab/amf_derle.sh <çalışma_dizini> [open5gs_rev]
# Çıktı: <çalışma_dizini>/open5gs/build-lab/src/{amf,nrf,ausf,udm,udr}/open5gs-*d
#
# Kum havuzu çekirdeğinde SCTP yok (CONFIG_IP_SCTP unset). Open5GS'in kendi gömülü usrsctp arka ucu
# (lib/sctp/ogs-usrsctp.c; upstream'de yalnız darwin'de seçilir) YALNIZ bu yerel derlemede Linux için de
# seçilir: SCTP paketleri RFC 6951 UDP kapsüllemesiyle 127.0.0.x:9899 üzerinden taşınır. Bu değişiklik
# upstream'e gönderilmez; NGAP/NAS işleyen AMF kodu (src/amf, lib/ngap, lib/nas) değişmez.
set -euo pipefail
WORK="${1:?çalışma dizini}"; REV="${2:-main}"
mkdir -p "$WORK"; cd "$WORK"
[ -d open5gs ] || git clone -q https://github.com/open5gs/open5gs.git
cd open5gs
git checkout -q "$REV"
echo "open5gs: $(git log -1 --format='%H %cd')"
# usrsctp arka ucunu Linux'ta da seç (yerel, geri alınabilir: git checkout lib/sctp/meson.build)
sed -i "s/^if host_system == 'darwin'$/if true  # 5GENT yerel: çekirdekte SCTP yok -> usrsctp/" lib/sctp/meson.build
grep -q "5GENT yerel" lib/sctp/meson.build
meson subprojects download usrsctp >/dev/null
export CC=clang CXX=clang++
C_ARGS="-fno-sanitize=alignment,function -fno-sanitize-recover=undefined -g -O1 \
 -Wno-error=compound-token-split-by-macro -Wno-compound-token-split-by-macro \
 -fprofile-instr-generate -fcoverage-mapping"
[ -d build-lab ] || meson setup build-lab -Db_sanitize=address,undefined -Db_lundef=false -Dbuildtype=debug \
  -Dc_args="$C_ARGS" -Dc_link_args=-fprofile-instr-generate -Dcpp_link_args=-fprofile-instr-generate
ninja -C build-lab -j"$(nproc)" src/amf/open5gs-amfd src/nrf/open5gs-nrfd src/ausf/open5gs-ausfd \
  src/udm/open5gs-udmd src/udr/open5gs-udrd src/pcf/open5gs-pcfd src/nssf/open5gs-nssfd
for nf in amf nrf ausf udm udr pcf nssf; do ls -la "build-lab/src/$nf/open5gs-${nf}d"; done
