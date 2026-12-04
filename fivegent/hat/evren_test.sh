#!/usr/bin/env bash
# EVREN (OpenAI uyumlu) bağlantı testi. Anahtar ASLA dosyaya yazılmaz;
# ortam değişkeninden okunur (claude.ai ortam ayarı > "Ortam değişkenleri"):
#   FIVEGENT_MODEL=http
#   FIVEGENT_MODEL_UC=https://model-api.example/v1/chat/completions
#     (web ön yüzü API değildir)
#     (model_saglayici.py bu adrese doğrudan POST atar; tam yol olmalı)
#   FIVEGENT_MODEL_ANAHTAR=<anahtar>
#   FIVEGENT_MODEL_AD=<model adı; /models çıktısından seçilir>
# Kullanım: ./evren_test.sh
set -u
TAM="${FIVEGENT_MODEL_UC:-https://model-api.example/v1/chat/completions}"
UC="${TAM%/chat/completions}"
HOST="$(echo "$UC" | sed -E 's#https?://([^/]+).*#\1#')"

echo "[1] Ağ (anahtarsız): $HOST"
for i in 1 2 3 4; do  # geçici "Connection reset" için yeniden dene
  kod=$(curl -sS -m 25 -o /dev/null -w "%{http_code}" "https://$HOST/" 2>/tmp/evren_err.txt)
  [ "$kod" != "000" ] && break; sleep 2
done
if [ "$kod" = "000" ]; then
  echo "    BAĞLANAMADI: $(tail -1 /tmp/evren_err.txt)"
  grep -q "403" /tmp/evren_err.txt && echo "    -> proxy 403: bu oturumun ortamı host'a çıkış izni vermiyor. Anahtar sorunu DEĞİL."
  exit 1
fi
echo "    erişildi (HTTP $kod)"

[ -n "${FIVEGENT_MODEL_ANAHTAR:-}" ] || { echo "[2] FIVEGENT_MODEL_ANAHTAR yok; anahtar testi atlandı"; exit 2; }
echo "[2] Kimlik doğrulama: GET $UC/models"
kod=$(curl -sS -m 30 -o /tmp/evren_models.json -w "%{http_code}" \
  -H "Authorization: Bearer $FIVEGENT_MODEL_ANAHTAR" "$UC/models")
echo "    HTTP $kod"
python3 -c "import json;d=json.load(open('/tmp/evren_models.json'));print('    modeller:',[m.get('id') for m in d.get('data',[])][:15])" 2>/dev/null \
  || head -c 300 /tmp/evren_models.json
grep -q terms_not_accepted /tmp/evren_models.json && echo "    -> anahtar GEÇERLİ ama kullanım şartları onaylanmamış (EVREN Test Alanı veya POST /v1/terms/accept)"
[ "$kod" = "200" ] || exit 3
python3 -c "import json;json.load(open('/tmp/evren_models.json'))" 2>/dev/null \
  || { echo "    UYARI: 200 ama gövde JSON değil (muhtemelen web ön yüzü); API adresi yanlış"; exit 4; }

[ -n "${FIVEGENT_MODEL_AD:-}" ] || { echo "[3] FIVEGENT_MODEL_AD yok; sohbet testi atlandı"; exit 0; }
echo "[3] Kısa sohbet çağrısı ($FIVEGENT_MODEL_AD)"
curl -sS -m 60 -H "Authorization: Bearer $FIVEGENT_MODEL_ANAHTAR" -H "Content-Type: application/json" \
  -d "{\"model\":\"$FIVEGENT_MODEL_AD\",\"max_tokens\":2048,\"messages\":[{\"role\":\"user\",\"content\":\"Yalnız TAMAM yaz.\"}]}" \
  "$TAM" | head -c 400; echo
