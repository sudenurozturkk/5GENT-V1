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
WORK="${1:?çalışma dizini}"; REV="${2:-main}"; INSA="${INSA:-build-lab}"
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
# pointer-overflow kurtarılabilir: vendored asn1c'nin aper_opentype.c:43'teki NULL+0 işaretçi aritmetiği (bellek erişimi
# yok) sıfır uzunluklu her açık türde süreci durduruyordu; lab bunu UBSAN suppressions ile YALNIZ o dosyada bastırır
# (amf_lab.UBSAN_BASTIR). Diğer tüm UBSan denetimleri ölümcül kalır.
C_ARGS="-fno-sanitize=alignment,function -fno-sanitize-recover=undefined -fsanitize-recover=pointer-overflow -g -O1 \
 -Wno-error=compound-token-split-by-macro -Wno-compound-token-split-by-macro \
 -fprofile-instr-generate -fcoverage-mapping"
[ -d "$INSA" ] || meson setup "$INSA" -Db_sanitize=address,undefined -Db_lundef=false -Dbuildtype=debug \
  -Dc_args="$C_ARGS" -Dc_link_args=-fprofile-instr-generate -Dcpp_link_args=-fprofile-instr-generate
ninja -C "$INSA" -j"$(nproc)" src/amf/open5gs-amfd src/nrf/open5gs-nrfd src/ausf/open5gs-ausfd \
  src/udm/open5gs-udmd src/udr/open5gs-udrd src/pcf/open5gs-pcfd src/nssf/open5gs-nssfd
for nf in amf nrf ausf udm udr pcf nssf; do ls -la "$INSA/src/$nf/open5gs-${nf}d"; done
