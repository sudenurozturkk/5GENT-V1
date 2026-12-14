#!/usr/bin/env bash
# 5GENT — AMF taramasını N ayrı ağ ad alanında paralel koşar (her parça kendi lo arayüzü, kendi NF'leri, kendi veritabanı).
# Lab adresleri sabit (127.0.0.x, 27017) olduğu için aynı ad alanında iki lab çalışamaz; `unshare -n` bunu çözer.
#
# Kullanım: bash fivegent/lab/paralel_tarama.sh <insa> <mongod|ferretdb> <çıktı_dizini> <N> <sınıflar> [ek amf_tarama seçenekleri]
# Çıktı: <çıktı_dizini>/p<k>/{kayit.jsonl,iz.jsonl,sonuc.json,cikti.log}
set -euo pipefail
INSA="$1"; MONGO="$2"; CIKTI="$3"; N="$4"; SINIF="$5"; shift 5
KOK="$(cd "$(dirname "$0")/../.." && pwd)"
mkdir -p "$CIKTI"
for k in $(seq 0 $((N - 1))); do
  mkdir -p "$CIKTI/p$k"
  unshare -n bash -c "ip link set lo up && cd '$KOK' && exec python3 -m fivegent.lab.amf_tarama --insa '$INSA' \
    --kaynak '$(dirname "$INSA")' --mongod '$MONGO' --calisma '$CIKTI/p$k' --siniflar '$SINIF' --parca $k/$N $*" \
    > "$CIKTI/p$k/cikti.log" 2>&1 &
done
wait
