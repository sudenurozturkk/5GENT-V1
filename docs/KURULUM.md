# Kurulum ve test

Bu belgedeki her komut 8 Aralık 2026'da bulut Linux kum havuzunda (Ubuntu 24.04 tabanlı imaj, Python 3.13) ve
Docker imajında (Ubuntu 24.04, Python 3.12, clang 18.1.3) denendi. Denenmeyen yol "denenmedi" diye işaretlidir.

## Hızlı yol: Docker

```bash
docker build -t fivegent:0.1.0 .
docker run --rm --security-opt seccomp=unconfined --security-opt apparmor=unconfined \
  --security-opt systempaths=unconfined fivegent:0.1.0
```

Beklenen son satır: `17 dosya, 0 başarısız` (Open5GS derleme ağacı, Go hedefi ve AALpy gerektiren testler kendini
`[ATLANDI]` diye yazar; atlanan test geçmiş sayılmaz).

**Neden üç `--security-opt`?** 5GENT, modelin ürettiği kodu bubblewrap ile yalıtır (salt okunur kök, ağsız, ayrı süreç ad
alanı). bubblewrap'in kapsayıcı içinde kullanıcı ad alanı açıp yeni `/proc` bağlayabilmesi için Docker'ın varsayılan
seccomp/AppArmor profilleri ve `/proc` maskesi gevşetilmelidir. Bu bayraklar kapsayıcının ana makineye karşı yalıtımını
zayıflatır; yalnız güvendiğiniz bir makinede ve yalnız açık kaynak hedeflerle kullanın.

Bayraklar olmadan `docker run --rm fivegent:0.1.0` çalıştırılırsa 5GENT model üretimli kodu **çalıştırmaz** ve neden
çalıştırmadığını yazar (bkz. [Yalıtım politikası](#yalıtım-politikası)). Bu beklenen davranıştır.

Vekil sunucu arkasında derliyorsanız kurum CA'sını gizli olarak verin:
`docker build --secret id=ek_ca,src=/yol/ca.crt -t fivegent:0.1.0 .`

## Doğrudan makinede (Ubuntu 24.04)

```bash
sudo ./scripts/sistem_paketleri.sh   # clang-18 + ASan/libFuzzer çalışma zamanı, bubblewrap, meson/ninja, Open5GS derleme bağımlılıkları
make kur                             # .venv + geliştirme araçları (ruff, mypy)
make test                            # hızlı testler
make denetim                         # lint + tip denetimi + testler
```

Python bağımlılıkları: çekirdek yalnız standart kütüphaneyi kullanır. Sürümler `pyproject.toml` ve `uv.lock` içinde
sabitlidir; isteğe bağlı otomat öğrenmesi için `pip install -e ".[ogrenme]"` (AALpy).

## Ağır testler: Open5GS derleme ağacı

```bash
make agir-hazirla    # Open5GS'i klonlar, ASan + libFuzzer ile derler (/tmp/open5gs_fuzz_build)
make test-agir
```

Ölçülen süre (15 Kasım 2026, 2 çekirdek): üç fuzz hedefinin derlemesi ~14 sn; tüm ağ fonksiyonları ASan ile ~6,4 dk.
8 Aralık'ta yeniden denenmedi. Canlı lab ve otomat öğrenmesi için ek hedefler gerekir; ayrıntı `fivegent/README.md`.

## Yalıtım politikası

| Makinenin sağlayabildiği | Varsayılan | `FIVEGENT_YALITIM=kismi` | `FIVEGENT_YALITIM=kapali` |
|---|---|---|---|
| tam (bubblewrap) | çalışır | çalışır (yine tam) | çalışır (yine tam) |
| kısmi (yalnız ağsız ad alanı) | **reddedilir** | uyarıyla çalışır | uyarıyla çalışır |
| yok | **reddedilir** | **reddedilir** | uyarıyla, yalıtımsız çalışır |

İzin hiçbir zaman var olan güçlü yalıtımı düşürmez. Kısmi yalıtımda dosya sistemi yalıtımı YOKTUR.
Testler: `fivegent/guvenlik/test_yalitim_politikasi.py`, `fivegent/guvenlik/test_oz_denetim.py`.

## Model sağlayıcı ve kullanım takibi

Model katmanı OpenAI uyumlu bir sohbet uç noktasıyla çalışır. Ayarlar yalnız ortam değişkeninden okunur; anahtar dosyaya
ya da kayda yazılmaz:

| Değişken | Anlamı |
|---|---|
| `FIVEGENT_MODEL_UC` | sohbet uç noktası (https; http yalnız 127.0.0.1/localhost) |
| `FIVEGENT_MODEL_ANAHTAR` | API anahtarı |
| `FIVEGENT_MODEL_AD` | model adı |
| `FIVEGENT_MODEL_IZINLI_UCLAR` | (önerilir) izinli ana makineler, virgülle |
| `FIVEGENT_DENETIM_KAYDI` | denetim kaydı yolu (varsayılan `~/.fivegent/model-denetim.jsonl`, `kapali` ile kapanır) |

Eski adla (`CATLAK_MODEL_*`) tanımlı ayarlar da okunur; yeni ad ayarlıysa o geçerlidir.

Her çağrı denetim kaydına bir satır ekler: model, çağıran bileşen, girdi/çıktı/düşünme token sayıları ve sağlayıcı
kredi bildiriyorsa harcanan ve kalan kredi. İstem ve yanıt metni yazılmaz. Model ve bileşen başına özet:

```
python3 scripts/model_kullanim.py            # varsayılan kayıt
python3 scripts/model_kullanim.py yol/kayit.jsonl
```

## AMF labı (NGAP/NAS-5GS ve PDU oturumu)

Çekirdekte SCTP olmayan ortamlarda AMF, gömülü usrsctp ile UDP üstünden NGAP konuşur (`fivegent/lab/amf_derle.sh`).
Abone verisi için MongoDB ya da MongoDB uyumlu FerretDB gerekir. FerretDB, Go modül deposundan kurulabilir
(SQLite arka ucu, yalnız `127.0.0.1:27017`):

```
go install github.com/FerretDB/FerretDB/cmd/ferretdb@v1.24.0   # sürüm dosyası için kaynaktan da derlenebilir
pip install -e .[amf-lab]
python3 -m fivegent.lab.amf_lab --insa <open5gs>/build-lab --mongod <yol>/ferretdb          # kayıt akışı
python3 -m fivegent.lab.amf_lab --insa <open5gs>/build-lab --mongod <yol>/ferretdb --pdu    # + SMF, sahte UPF, PDU oturumu
python3 -m fivegent.lab.amf_tarama --insa <open5gs>/build-lab --mongod <yol>/ferretdb --siniflar pdu
```

## Desteklenen platformlar

5GENT Linux'a özgü çekirdek özelliklerine dayanır: yalıtım için kullanıcı/ağ/süreç ad alanları (bubblewrap, `unshare`),
arayüzün süreç izlemesi için `/proc`, derleme için clang'ın ASan/libFuzzer çalışma zamanı.

| Platform | Durum | Not |
|---|---|---|
| Ubuntu 24.04, x86_64, doğrudan makine | Denendi (8 Aralık 2026, bulut Linux kum havuzu, root) | Tam yalıtım (bubblewrap) |
| Ubuntu 24.04 Docker imajı, root olmayan kullanıcı | Denendi (8 Aralık 2026) | Üç `--security-opt` ile tam yalıtım; bayraksız çalıştırmada model kodu reddedilir |
| GitHub Actions `ubuntu-24.04` | CI'da koşar | `kernel.apparmor_restrict_unprivileged_userns=0` gerekir (Ubuntu 24.04 AppArmor kısıtı) |
| Diğer Linux dağıtımları (Debian 12, Fedora…) | Denenmedi | Gereken: bubblewrap, clang + compiler-rt, Python ≥ 3.11, kullanıcı ad alanları açık |
| WSL2 | Denenmedi | Kullanıcı ad alanları çekirdek yapılandırmasına bağlı |
| macOS, Windows (doğrudan) | Desteklenmiyor | Ad alanı ve `/proc` yok; yalıtım kurulamayacağı için model kodu çalışmaz. Docker Desktop içindeki Linux imajı denenmedi |
| ARM64 (aarch64) Linux | Denenmedi | Yazılım mimariye bağlı değil; Open5GS derlemesi ayrıca denenmeli |
