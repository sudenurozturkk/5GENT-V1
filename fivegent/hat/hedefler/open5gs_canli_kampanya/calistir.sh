#!/usr/bin/env bash
# 5GENT — canlı kampanya orkestrasyonu (dürüst kapsam, 23 Kasım 2026)
#
# Ne yapar: gerçek (ASan'lı) Open5GS NF ikililerini (NRF, AMF, AUSF, UDM, UDR)
# ve gerçek UERANSIM gNB/UE'yi gerçek NGAP/NAS bağlantısıyla çalıştırır.
# UDR, MongoDB olmadığı için (bu sandbox'ta kurulamıyor — bkz. README.md)
# abone verisi sorgusunda başarısız olacak; bu BEKLENEN ve belgelenen bir
# sınırdır, "başarılı" diye sunulmaz.
#
# Ne yapmaz: sahte/mock bir Mongo değil — gerçek udrd gerçek db_uri ile
# başlatılır ve gerçek bağlantı hatası üretir.
#
# NOT (23 Kasım 2026, 2. faz): AMF artık çekirdek SCTP değil, usrsctp
# (userspace SCTP) kullanıyor (bkz. open5gs/lib/sctp/meson.build'teki
# yerel not). usrsctp, çekirdeğin aksine bind adresinin GERÇEKTEN bir
# arayüze atanmış olmasını istiyor; bu yüzden aşağıda NF'lerin kullandığı
# 127.0.0.x adreslerini loopback'e açıkça ekliyoruz (sandbox yeniden
# başlayınca bu atamalar kaybolur, idempotent şekilde yeniden eklenir).
set -uo pipefail

KAMPANYA="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN=/home/claude/fivegent-canli/open5gs-asan-build/open5gs/build-asan/src
UERANSIM=/home/claude/UERANSIM/build
LOG="$KAMPANYA/loglar"
mkdir -p "$LOG"
rm -f "${LOG:?}"/*.log "${LOG:?}"/*.out 2>/dev/null

for ip in 127.0.0.5 127.0.0.10 127.0.0.11 127.0.0.12 127.0.0.20; do
  ip addr add "$ip/8" dev lo 2>/dev/null || true
done

PIDS=()
cleanup() {
  echo "--- temizlik: NF ve UERANSIM süreçleri sonlandırılıyor ---"
  for p in "${PIDS[@]}"; do kill "$p" 2>/dev/null; done
  sleep 1
  for p in "${PIDS[@]}"; do kill -9 "$p" 2>/dev/null; done
}
trap cleanup EXIT

baslat() {
  local ad="$1"; shift
  echo "[$ad] baslatiliyor: $*"
  ("$@") > "$LOG/${ad}.out" 2>&1 &
  PIDS+=("$!")
  echo "[$ad] pid=$!"
}

echo "=== 1/3: Çekirdek NF'ler (gerçek ASan ikilileri) ==="
baslat nrf  "$BIN/nrf/open5gs-nrfd"  -c "$KAMPANYA/configs/nrf.yaml"
sleep 2
baslat amf  "$BIN/amf/open5gs-amfd"  -c "$KAMPANYA/configs/amf.yaml"
baslat ausf "$BIN/ausf/open5gs-ausfd" -c "$KAMPANYA/configs/ausf.yaml"
baslat udm  "$BIN/udm/open5gs-udmd"  -c "$KAMPANYA/configs/udm.yaml"
baslat udr  "$BIN/udr/open5gs-udrd"  -c "$KAMPANYA/configs/udr.yaml"
sleep 3

echo ""
echo "=== NF süreç durumu ==="
for p in "${PIDS[@]}"; do
  if kill -0 "$p" 2>/dev/null; then
    echo "  pid $p: calisiyor"
  else
    echo "  pid $p: ÇIKTI (asagida log kontrol et)"
  fi
done

echo ""
echo "=== 2/3: UERANSIM gNB ==="
baslat gnb "$UERANSIM/nr-gnb" -c "$KAMPANYA/configs/ueransim-gnb.yaml"
sleep 2

echo ""
echo "=== 3/3: UERANSIM UE (NGAP+NAS kayit tetiklenecek) ==="
baslat ue "$UERANSIM/nr-ue" -c "$KAMPANYA/configs/ueransim-ue.yaml"

echo ""
echo "Kayit akisinin islenmesi icin 15s bekleniyor..."
sleep 15

echo ""
echo "=== AMF logundan NGAP/NAS satirlari ==="
grep -iE "ngap|nas|registration|initial.ue" "$LOG/amf.out" | tail -40

echo ""
echo "=== AUSF logu (kimlik dogrulama talebi AUSF'e ulasti mi) ==="
tail -30 "$LOG/ausf.out"

echo ""
echo "=== UDM logu (AUSF->UDM cagrisi, SBI multipart hedef yolu) ==="
tail -30 "$LOG/udm.out"

echo ""
echo "=== UDR logu (BEKLENEN: MongoDB baglanti hatasi) ==="
tail -30 "$LOG/udr.out"

echo ""
echo "=== gNB/UE logu ==="
echo "--- gnb ---"; tail -20 "$LOG/gnb.out"
echo "--- ue ---";  tail -20 "$LOG/ue.out"

echo ""
echo "Tum ham loglar: $LOG/"
