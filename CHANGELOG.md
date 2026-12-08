# Değişiklik günlüğü

## 0.1.0 — 8 Aralık 2026
İlk sürümlenmiş vitrin sürümü.

### Eklendi
- `pyproject.toml`, `uv.lock`, `Makefile` (`kur`, `test`, `denetim`, `agir-hazirla`, `test-agir`, `docker`)
- `scripts/testleri_kos.py`: tüm test dosyalarını koşar, yalıtım politikasını baştan denetler
- `scripts/sistem_paketleri.sh`, `Dockerfile`, `docs/KURULUM.md` (platform matrisi dahil)
- GitHub Actions: lint, biçim, tip, testler, gitleaks, pip-audit; elle tetiklenen ağır testler
- `THIRD_PARTY_NOTICES.md`, `LICENSES/` (AGPL-3.0, MIT), `SECURITY.md`, `CONTRIBUTING.md`, `ROADMAP.md`
- `fivegent/guvenlik/test_yalitim_politikasi.py`
- `fivegent/guvenlik/model_uc.py`: model sağlayıcı kapısı (uç nokta politikası, izinli liste, yönlendirme yasağı,
  yanıt şeması/boyut sınırı, içeriksiz denetim kaydı) ve `test_model_uc.py`
- `docs/benchmark/ON-KAYIT.md`: kör sınav v2 ön kaydı

### Değişti
- Yalıtım politikası fail-closed: tam yalıtım yoksa model üretimli kod çalışmaz; `FIVEGENT_YALITIM=kismi|kapali` açık izin
- Model uç noktası: uzak şifresiz http artık reddedilir (yalnız yerel http); ajan istemcisi, harness sağlayıcısı ve
  arayüzün model listesi aynı kapıdan geçer
- Root olmayan kullanıcıda ağsız ad alanı `unshare -rn` ile kurulur (önceden root varsayılıyordu)
- `LICENSE`: telif ve kullanım bildirimi genişletildi

### Düzeltildi
- `test_oz_denetim.py` derleme ağacı yokken çöküyordu; artık atlıyor
- Kullanılmayan içe aktarma ve değişkenler (ruff)
