#!/usr/bin/env bash
# 5GENT Diameter harness'i kurulum: Open5GS ağacına harness'i ekler, derler,
# 3GPP sözlüklerini yükleyen asgari freeDiameter yapılandırması ve tohumları üretir.
# Kullanım: kur.sh <open5gs_agaci (build-fuzz yapılandırılmış)> <calisma_dizini>
set -euo pipefail
O="${1:?open5gs agaci}"; D="${2:?calisma dizini}"; H="$(cd "$(dirname "$0")" && pwd)"
cp "$H/diameter-message-fuzz.c" "$O/tests/fuzzing/"
grep -q diameter_message_fuzz "$O/tests/fuzzing/meson.build" || cat >> "$O/tests/fuzzing/meson.build" << 'MESON'

# 5GENT: Diameter mesaj harness'i (yerel ekleme, upstream'de yok)
executable(
    'diameter_message_fuzz',
    sources : files('diameter-message-fuzz.c'),
    c_args : [testunit_core_cc_flags],
    dependencies : [libdiameter_s6a_dep, libdiameter_gx_dep, libdiameter_gy_dep,
                    libdiameter_rx_dep, libdiameter_cx_dep, libdiameter_swx_dep,
                    libdiameter_s6b_dep, libdiameter_s13_dep, libdiameter_common_dep],
    link_args: lib_fuzzing_engine
)
MESON
E="$O/build-fuzz/subprojects/freeDiameter/extensions"
ninja -C "$O/build-fuzz" tests/fuzzing/diameter_message_fuzz \
  $(ninja -C "$O/build-fuzz" -t targets all | grep -oE "subprojects/freeDiameter/extensions/[a-z0-9_/]*\.fdx" | sort -u | grep -E "dict_(dcca|nasreq|rfc5777|mip6i|nas_mipv6)\.fdx|dict_dcca_3gpp\.fdx")
mkdir -p "$D/cokme"
[ -f "$D/cert.pem" ] || openssl req -x509 -newkey rsa:2048 -nodes -keyout "$D/key.pem" -out "$D/cert.pem" -days 30 -subj "/CN=fuzz.localdomain" 2>/dev/null
cat > "$D/fuzz.conf" << CONF
Identity = "fuzz.localdomain";
Realm = "localdomain";
ListenOn = "127.0.0.99";
NoRelay;
TLS_Cred = "$D/cert.pem", "$D/key.pem";
TLS_CA = "$D/cert.pem";
LoadExtension = "$E/dict_nasreq.fdx";
LoadExtension = "$E/dict_rfc5777.fdx";
LoadExtension = "$E/dict_mip6i.fdx";
LoadExtension = "$E/dict_nas_mipv6.fdx";
LoadExtension = "$E/dict_dcca.fdx";
LoadExtension = "$E/dict_dcca_3gpp/dict_dcca_3gpp.fdx";
CONF
python3 "$H/tohum_uret.py" "$D/korpus"
echo "hazir: FIVEGENT_FD_CONF=$D/fuzz.conf $O/build-fuzz/tests/fuzzing/diameter_message_fuzz $D/korpus"
