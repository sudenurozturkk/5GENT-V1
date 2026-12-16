# Mantık kâhini (`fivegent/kahin/`)

Çökme kâhini (ASan/UBSan/assert) "süreç öldü mü?" diye sorar. Bu kâhin "ağ fonksiyonu, kuralın yasakladığı bir şeyi
**kabul etti** mi?" diye sorar. Karar deterministiktir. Model çağrısı yoktur.

| Dosya | Ne yapar |
|---|---|
| `olay.py` | Protokolden bağımsız olay modeli ve JSON satırı biçimi (protokol, mesaj, yön, UE, eş, zaman, IE'ler, sonuç) |
| `kurallar.py`, `kurallar.json` | Bildirimsel kurallar: dokuz genel denetleyici türü ve 18 kural; her kural 3GPP atıflıdır |
| `motor.py` | `Kahin.degerlendir(olaylar)`: ihlaller, değerlendirilemeyen olaylar ve yapılandırma yüzünden atlanan kurallar |
| `pfcp_adaptor.py` | Canlı lab dizi kaydını (`lab/nf.py`) olaylara çevirir |
| `kapi.py` | K1m mantık kapısı: ihlal taze süreçte 2/2 yeniden üretilirse "bulundu" (PFCP ve protokolden bağımsız `olay_kapisi`) |
| `nas_ngap.py` | AMF labı için NGAP/NAS adaptör arayüzü ve alan sözleşmesi (lab ayrı dalda) |
| `pfcp_canli.py` | Canlı UPF'e karşı modelsiz PFCP mantık taraması (sondaj dizileri + kapı) |
| `sbi_adaptor.py`, `sbi_canli.py` | NRF'e HTTP/2 istekleri (curl, yalnız 127.x) ve canlı SBI taraması; `--mtls` geçici CA ile istemci doğrulaması |
| `ornekler/` | Kaydedilmiş gerçek canlı lab dizileri (adaptör testi için; çökme girdisi değil) |

## Kurallar

| Kimlik | Kural | Tür |
|---|---|---|
| K-NAS-01 | Kimlik doğrulama olmadan Registration Accept | once_gerekli |
| K-NAS-02 | Güvenlik modu tamamlanmadan Registration Accept | once_gerekli |
| K-NAS-03 | SMC'de NIA0 (yapılandırma izni yoksa) | yasak_deger |
| K-NAS-04 | SMC'de NEA0 (politika) | yasak_deger |
| K-NAS-05 | Bütünlük korumasız NAS mesajının kabulü (TS 24.501 §4.4.4.3 istisnaları dışında) | korumasiz_kabul |
| K-NAS-06 | Yeniden oynatılmış NAS COUNT kabulü | artan_sayac |
| K-NAS-07 | Deregistration sonrası bağlamın kullanılması | sonra_yasak |
| K-PFCP-01 | Başka CP eşinin oturumunu değiştirme/silme | sahiplik |
| K-PFCP-02 | Dernek kurulmadan oturum mesajının kabulü | once_gerekli |
| K-PFCP-03 | Silinmiş oturuma erişimin kabulü | sonra_yasak |
| K-PFCP-04 | CP F-SEID yeniden kullanımıyla oturum devralma | sahiplik |
| K-PFCP-05 | Başka eşin UE IP adresiyle oturum kurulması | sahiplik |
| K-PFCP-06 | Hiç kurulmamış oturuma erişimin kabulü | once_gerekli |
| K-PFCP-07 | Reddedilen tekrar kurulumun var olan oturumu değiştirmesi | red_sonrasi_tutarlilik |
| K-PFCP-08 | Yinelenen PDR kimliğiyle kural kabulü (aynı istekte ya da oturumda var olan) | benzersiz_kimlik |
| K-SBI-01 | Keşifte yetkisiz NF türüne profil döndürülmesi (allowedNfTypes) | izin_listesi |
| K-SBI-02 | Başka NF'in NRF profilini değiştirme/silme (yalnız mTLS yapılandırmasında) | sahiplik |
| K-SBI-03 | Belirteç zorunluyken belirteçsiz servis isteği kabulü (yalnız OAuth2 yapılandırmasında) | yasak_deger |

Atıflar ETSI yayınlarından okundu: TS 33.512 V19.1.0, TS 33.501 V19.7.0, TS 24.501 V19.8.0, TS 29.244 V19.6.0 ve
TS 29.510 V19.8.0. Bir kural `yapilandirma_gerekli` taşıyorsa yalnız o yapılandırmada uygulanır (ör. mTLS); aksi halde
"atlanan" olarak yazılır.
Her atıf bir doğrulama durumu taşır:
- `dogrulandi`: madde metni o sürümde okundu.
- `dogrulanmadi`: madde numarası ya da içeriği teyit edilmedi.
- `beklenti`: 3GPP metni bu davranışı açıkça yasaklamıyor; kural bir güvenlik beklentisidir.

## Kullanım

```bash
# canlı UPF'e karşı mantık taraması (yalnız 127.0.0.x, kendi başlattığımız süreç)
python3 fivegent/kahin/pfcp_canli.py --ikili <open5gs-upfd> --calisma /tmp/kahin [--zaman 1000000000]
# durumcu ajanla canlı operasyonda mantık kâhinini aç
python3 fivegent/lab/canli_operasyon.py ... --mantik
```

Bir dizide `"seid": "es:<adres>"` yazılırsa o eşin son UP SEID'i kullanılır; eşler arası senaryolar bununla kurulur.

## Sınırlar

- Kâhin yalnız gözlenen mesajlara bakar. "Kabul" kararını adaptör verir: PFCP'de bu Cause = 1 demektir. NAS'ta adaptörün
  çıkarımı belgelenmelidir.
- Kuralın baktığı alan olayda yoksa olay `degerlendirilemedi` sayılır. Bu, "ihlal yok" anlamına gelmez.
- "Bulundu", bir kural ihlalinin yeniden üretilebilir kanıtıdır. Etkinin değerlendirilmesi (zafiyet mi, yapılandırma mı)
  ayrıca ve insan tarafından yapılır.
