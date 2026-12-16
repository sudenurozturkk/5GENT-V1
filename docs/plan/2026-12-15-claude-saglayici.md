# Plan: Claude'u EVREN'in yanına ikinci model sağlayıcı olarak eklemek (15 Aralık 2026)

Durum: uygulandı (15 Aralık 2026, `fivegent/ajan/llm_claude.py`, testler `test_llm_claude.py`). Seçilen model: Opus 5.5.
Varsayılan toplam sınır 20 USD (`FIVEGENT_CLAUDE_TOPLAM_USD` ile değişir).

## Bugünkü katman
- `fivegent/ajan/llm.py` → `LLM`: OpenAI uyumlu `/chat/completions` istemcisi. Uç, anahtar ve model ortamdan okunuyor
  (`FIVEGENT_MODEL_UC`, `FIVEGENT_MODEL_ANAHTAR`, `FIVEGENT_MODEL_AD`). İstek `guvenlik/model_uc.post_json` üzerinden gidiyor;
  bu yol uç politikasını (yalnız https, `FIVEGENT_MODEL_IZINLI_UCLAR`) ve içeriksiz denetim kaydını uyguluyor.
- `YedekliLLM`: sıralı model zinciri; birincil düşünce sıradakine geçiyor. Zincirdeki bütün modeller **aynı uca** gidiyor.
- `Butce`: koşum geneli token bütçesi (dolar değil).
- Rol bazında model seçimi zaten var: `tarama.py` (`--model-triaj`), `varyant.py` ve `canli_operasyon.py` (`--model-denetci`),
  `capraz_varyant.py` (`--model`).
- `hat/model_saglayici.py`: harness üretimi ve doğrulama notu için ayrı, ortamla açılan yuva.

Sonuç: Claude'u eklemek için ikinci bir uç ve ikinci bir istek biçimi gerekiyor. Rol seçimi hazır olduğu için çağrı yerlerinin
çoğu değişmeden kalabilir.

## Tasarım
1. **Yeni sınıf `ClaudeLLM`** (`fivegent/ajan/llm_claude.py`): `LLM` ile aynı arayüz (`sohbet(mesajlar, araclar)`,
   `kullanim`, `model`). Resmî `anthropic` Python SDK'sı ile Messages API çağrılır; OpenAI uyumluluk katmanı kullanılmaz.
   Çeviri sınıfın içinde kalır:
   - `system` iletisi ayrı alana; `tools` → `name/description/input_schema`;
   - yanıttaki `tool_use` blokları → `tool_calls` (girdi `json.dumps` ile, dize eşleme yok);
   - `role: tool` iletileri → tek bir `user` iletisinde `tool_result` blokları (paralel çağrıların hepsi aynı iletide);
   - `usage.input_tokens / output_tokens` → `kullanim["girdi"/"cikti"]`.
2. **Karışık zincir**: `YedekliLLM` model adı `claude:` ile başlıyorsa `ClaudeLLM` örnekler. Örnek:
   `--model-triaj claude:claude-opus-5-5` ya da `--model-denetci claude:...`. EVREN zinciri olduğu gibi kalır ve yedek olur.
3. **Claude'a giden adımlar** (yalnız kalitenin belirlediği az sayıda çağrı): aday triyajı (`llm_triaj`, varyant modülünün
   model ayıklaması) ve denetçi / son rapor (`model_denetci`). Ana keşif döngüsü ve toplu taramalar EVREN'de kalır.

## Kurallar (değişmez)
- **Gizlilik:** "Henüz bildirilmemiş bulguların ayrıntısı harici modele gönderilmez" kuralı Claude için de geçerli. Claude'a
  yalnız açık kaynak hedefin kod parçası ve aday satırı gider; `docs/guvenlik/` altındaki aday/bulgu metinleri, yeniden üretim
  dizileri ve kanıt dosyaları istemlere girmez. Uygulamada: istem kurucusu bu yollardan okunan metni reddeden bir kapıdan geçer
  ve bunun için bir öz denetim testi eklenir.
- **Anahtar:** yalnız ortamdan (`FIVEGENT_CLAUDE_ANAHTAR`, SDK'ya `api_key=` ile verilir). Dosyaya, günlüğe, hata iletisine
  yazılmaz. Commit öncesi `git grep -cF` denetimine bu değişken de eklenir.
- **Uç:** istemcinin adresi `https://api.anthropic.com` olarak sabit (`ANTHROPIC_BASE_URL` ile yönlendirilemez). `FIVEGENT_MODEL_IZINLI_UCLAR` doluysa `api.anthropic.com` bu listede olmalı; liste boşken bugünkü politika gibi yalnız https denetlenir. SDK `model_uc.post_json`'u
  kullanmadığı için `ClaudeLLM` her çağrıda `model_uc.denetim_yaz` ile aynı içeriksiz kaydı (ana makine, model, token, süre)
  kendisi yazar.
- Model çıktısındaki kod yine yalnız `guvenlik/yalitim.py` üzerinden çalışır.

## Kredi sınırı
- **Dolar bütçesi:** `ClaudeButce`, her yanıttaki token sayısını fiyat tablosuyla dolara çevirir ve kalıcı bir dosyada
  (`~/.fivegent/claude_harcama.json`, depo dışında) toplar. İki sınır: koşum başına (`FIVEGENT_CLAUDE_KOSU_USD`) ve toplam
  (`FIVEGENT_CLAUDE_TOPLAM_USD`, kredinin altında bir pay bırakılır). Sınıra gelince Claude çağrılmaz, zincir EVREN'e düşer
  ve bu kayda geçer.
- Fiyatlar (Anthropic, 1M token başına, girdi / çıktı): Opus 5.5 $4 / $20, Sonnet 5.5 $2 / $10, Haiku 5.5 $0.10 / $0.50.
  Örnek: 6 bin girdi + 1 bin çıktılık bir triyaj çağrısı Opus 5.5'te yaklaşık $0.044, Haiku 5.5'te yaklaşık $0.0011.
- Kodun dışındaki güvence: Anthropic Console'da hesap için harcama sınırı. Bunu hesap sahibi ayarlar.

## Model davranışı
- Varsayılan model önerisi: triyaj ve rapor için `claude-opus-5-5`; çok sayıda kısa ayıklama gerekirse `claude-haiku-5-5`.
  Seçim hesap sahibinindir.
- Opus 5.5'te düşünme kapatılamıyor; derinlik `output_config.effort` ile ayarlanır (varsayılanı `medium`).
- Güvenlik sınıflandırıcıları isteği reddedebilir (`stop_reason: "refusal"`, kategori `cyber` olabilir). `ClaudeLLM` önce
  `stop_reason`'a bakar; reddi `ModelHatasi` olarak bildirir, zincir EVREN'e geçer ve ret kategorisi kaydedilir. API'nin sunucu
  tarafı yedek model seçeneği kullanılmadı: yedek zaten EVREN zinciri ve başka bir Claude modeline geçiş bütçe hesabını değiştirirdi.
- Düşünme blokları geçmişte geri gönderilmez (orkestratör geçmişi sıkıştırdığı için); yalnız metin ve araç çağrıları taşınır.
- Uzun yanıtlarda akışlı istek (`stream` + son ileti) kullanılır.

## Uygulama sırası
1. `ClaudeLLM` + çeviri testleri (ağsız, SDK yanıtı taklit edilir).
2. `YedekliLLM` karışık zincir + test.
3. `ClaudeButce` + test (sınırda EVREN'e düşme).
4. İzin listesi, denetim kaydı, gizlilik kapısı ve öz denetim testi.
5. Anahtar ortamda varken triyaj rolünde küçük bir deneme; sonucu `docs/veri/kosular.jsonl` şemasına (model, token, dolar) yaz.

## Hesap sahibine kalan kararlar
- Hangi model ya da modeller; koşum başına ve toplam dolar sınırı.
- Anahtarın ortama konması ve Console'daki harcama sınırı.
