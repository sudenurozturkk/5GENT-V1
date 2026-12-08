# Yol haritası

Odak (Aralık 2026 – Ocak 2027): yeni özellik değil; yeniden üretilebilirlik, bağımsız ölçüm ve yönetişim.

## Yapıldı (v0.1.0, 8 Aralık 2026)
- Tek komutlu kurulum (`make kur`, `make test`), kilitli bağımlılıklar, Dockerfile
- CI: lint, biçim, tip denetimi, testler (tam yalıtım zorunlu), sır ve bağımlılık taraması
- Fail-closed yalıtım kapısı: tam yalıtım yoksa model üretimli kod çalışmaz
- Üçüncü taraf lisans bildirimleri, güvenlik politikası, platform matrisi
- Model sağlayıcı kapısı: izinli uç nokta listesi, yönlendirme yasağı, yanıt şeması ve boyut sınırı, içeriksiz denetim kaydı
- Kör sınav v2 ön kaydı (küme, bu ön kayıttan sonra düzeltilen hatalardan oluşacak)

## Sırada
- **Kör sınav v2** ([`docs/benchmark/ON-KAYIT.md`](docs/benchmark/ON-KAYIT.md)): 4 Ocak 2027'de küme seçimi, 5–10 Ocak koşum,
  12 Ocak sonuç raporu; dört kol (Open5GS in-tree harness'leri, modelsiz tarama, kapısız tek model, 5GENT)
- Model sağlayıcı: sertifika sabitleme (isteğe bağlı)
- Go modül kopyası bütünlüğü (tehdit modelindeki açık iş)

## Sonra
- Ön-kayıtlı kör ölçümün koşulması ve sonuçların olumsuz olanlar dahil yayımlanması
- Depo düzeni: kaynak, testler, belgeler, ham sonuçlar ve görsellerin ayrılması
- Ek hedefler (free5GC, nghttp2) için aynı kapılarla tekrar ölçüm
- Lisans stratejisinin gözden geçirilmesi (başvuru sonrası)
