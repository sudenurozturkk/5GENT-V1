# Yol haritası

Odak (Aralık 2026 – Ocak 2027): yeni özellik değil; yeniden üretilebilirlik, bağımsız ölçüm ve yönetişim.

## Yapıldı (v0.1.0, 8 Aralık 2026)
- Tek komutlu kurulum (`make kur`, `make test`), kilitli bağımlılıklar, Dockerfile
- CI: lint, biçim, tip denetimi, testler (tam yalıtım zorunlu), sır ve bağımlılık taraması
- Fail-closed yalıtım kapısı: tam yalıtım yoksa model üretimli kod çalışmaz
- Üçüncü taraf lisans bildirimleri, güvenlik politikası, platform matrisi

## Sırada
- **Benchmark ön-kaydı** ([`docs/benchmark/ON-KAYIT.md`](docs/benchmark/ON-KAYIT.md)): dondurulmuş, ayrı test kümesi;
  bağımsız tabanlar (düz libFuzzer, OSS-Fuzz harness'leri, kapısız tek model); sonuçlar ön-kayda göre raporlanır
- Model sağlayıcı sertleştirmesi: izinli uç nokta listesi, yanıt şeması doğrulaması, denetim kaydı
- Go modül kopyası bütünlüğü (tehdit modelindeki açık iş)

## Sonra
- Ön-kayıtlı kör ölçümün koşulması ve sonuçların olumsuz olanlar dahil yayımlanması
- Depo düzeni: kaynak, testler, belgeler, ham sonuçlar ve görsellerin ayrılması
- Ek hedefler (free5GC, nghttp2) için aynı kapılarla tekrar ölçüm
- Lisans stratejisinin gözden geçirilmesi (başvuru sonrası)
