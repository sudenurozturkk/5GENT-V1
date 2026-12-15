# Değişiklik günlüğü

## Yayımlanmamış
- lab (düzeltme): SBI adımındaki `{oturum}` tahmini, hedef çekirdek fonksiyonu tarama sırasında yeniden başladıktan sonra tutmuyordu; aday aralığı genişletildi. Tarama kaydına hazırlık SBI kodları (`sbi`) ve `hazirlik_gecersiz` alanı eklendi: hazırlığı tutmayan dizi artık "temiz" içinde görünür biçimde işaretlenir.
- lab: sahte UPF tam sessizlik (`sessiz={"*": True}`; kalp atışı kaybı / eş kaybı yolu), EPC lablarında `{"yon": "up", "sessiz": {...}}` adımı; AMF labında `bekle` adımı üst sınırı 30 sn.
- lab: Bearer Resource Command şablonunda `tad_hex` ve `hedef_ebi` parametreleri; PGW-C labında `komut_seq` (Command iletilerinde sıra numarasının en yüksek biti, TS 29.274 §7.6); sahte UPF'te isteğe bağlı ham ileti kaydı (`SahteUP.ham_kayit`).
- lab: sahte UPF "yeniden başladı" davranışı (`SahteUP.yeniden_basla`, adım `up_yeniden_basla`; EPC lablarında `{"yon": "up", "yeniden_basla": true}`): yeni Recovery Time Stamp ile geri yükleme (restoration) yolu.
- lab: SBI adımında çok parçalı gövde (`parcalar`: ikili N1/N2 parçaları) ve istemci süresi (`zaman`).
- lab: gecikme vekilinde "yanıt gelmeden kes" (`GecikmeVekili.kes`, adım `vekil_ayar`): yanıtı beklemeden kapanan SBI istemcisi benzetimi.
- lab: sahte UPF paket kaybı benzetimi (`SahteUP.dusur`): sıradaki N oturum isteği yanıtsız kalır, çekirdek yeniden gönderir.
- lab: seçici gecikme vekili (`fivegent/lab/gecikme_vekili.py`): tek bir NF'nin SBI bağlantısını sabit süre geciktirir (NF dondurmanın ince ayarlı karşılığı).
- lab: sahte UPF'in FTUP özellik biti düzeltildi (0x10).
- lab: sahte UPF oturum yanıtlarına sabit gecikme (`up_ayar` adımında `gecikme_ms`); tarayıcıda `--vekil` ile NF başına SBI gecikmesi.
- lab: gerçek UPF kipi (`AmfLab(gercek_upf=True)`, tarayıcıda `--gercek-upf`): sahte UPF yerine `open5gs-upfd`; yalıtılmış ağ ad alanında `ogstun` kurulur. Sahte UPF'nin "her şeyi kabul et" davranışına bağlı sonuçları ayıklamak ve UPF N4 işleyicilerine UE konumundan ulaşmak için.
- lab: sahte PCRF'ye CCA gecikmesi (`SahtePCRF.gecikme`), sahte MME'ye S11 yanıt gecikmesi (`GtpcLab.mme_gecikme`): yavaş arka uç / geç yanıt senaryoları.
- lab: NGAP PDU oturum listelerinde öğe yineleme (`parametre.liste_kopya`); SBI adımında `{oturum}` yer tutucusu.
### Eklendi
- `fivegent/lab/prosedur.py`: durumlu prosedür üreteci (durum × ileti, yarış, PFCP, SBI, zamanlayıcı, NF geciktirme; 1538 dizi)
  ve geçiş haritası; `test_prosedur.py`
- `fivegent/lab/paralel_tarama.sh`; `amf_tarama`: `--parca`, `--devam`, `--bellek-siniri-mb`, `--dizi-dosyasi`
- AMF labı: sahte UPF ayar/rapor adımları, komşu NF rolünde SBI adımı, NF dondur/çöz, kısaltılabilir NAS zamanlayıcıları,
  5GSM ek IE'leri, dizi başına bellek ölçümü
- `testlogs/durumlu-tarama-2026-12-14.md`

### Düzeltildi
- Ortamın bellek sınırıyla öldürdüğü süreç artık çökme bulgusu sayılmıyor (`ortam_oldurme`)
- AMF labında gNB havuzu küçültüldü (ASan altında 1,9 GB'a varan bellek → ~475 MB)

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
