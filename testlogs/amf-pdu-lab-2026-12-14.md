# AMF labı: PDU oturumu ve yeni sürümde tekrar taraması (14 Aralık 2026)

Ortam: bulut Linux kum havuzu (çekirdek SCTP yok, NGAP gömülü usrsctp ile UDP üstünde), Open5GS `main` @ `f83bbcd34`
(14 Aralık 2026), ASan + UBSan. Abone verisi: FerretDB 1.24.0 (SQLite arka ucu, yalnız 127.0.0.1). PFCP eşi: sahte UPF
(`pfcp_up.SahteUP`, 127.0.0.7). Bütün süreçler yerel ve kendi başlattığımız; gerçek ağa dokunulmadı. Model kullanılmadı.

## Geçerli akışlar (canlı)
| Akış | Sonuç |
|---|---|
| Kayıt (`YASAM`) | temiz |
| Kayıt + PDU oturum kurma (`YASAM_PDU`) | temiz; SMF 10.45.0.2 atadı, AMF PDUSessionResourceSetupRequest gönderdi, kurulum yanıtı kabul edildi |
| Kayıt + kurma + UE tarafından bırakma (`YASAM_PDU_BIRAK`) | temiz; PDUSessionResourceReleaseCommand alındı, SMF oturumu sildi |

## Taramalar
| Tarama | Dizi | Süre | Sonuç |
|---|---|---|---|
| Tam kural tabanlı tarama (6 sınıf) | 1188 | 3374 sn | 1188 temiz (8 Aralık `57a80503` koşusuyla aynı sonuç) |
| `pdu` sınıfı (kurma yüzeyi) | 95 | ~9 dk | 94 temiz, 1 yalnız sanitizer derlemesinde görülen SMF uyarısı (sanitizersiz SMF ayakta kalıyor, sonraki geçerli akış temiz) |
| `pdu` sınıfı (kurulu oturum: bırakma, değiştirme, 5GSM durum) | 38 | ~4 dk | 38 temiz |

## Go çözücü taraması
`go_cozucu_tarama.py`, go-pfcp'nin alan erişim yöntemlerinde bilinen ve upstream'de düzeltilmiş panikleri (go-pfcp #142,
#145) bağımsız olarak yeniden buldu. Yeni bulgu yok.

## N4 yüzeyi (5GC kipinde SMF, sahte UPF)
UE bağlıyken ve AN bağlamı bırakılmışken (CM-IDLE) sahte UPF'den Downlink Data Report gönderildi: SMF raporu işledi,
AMF gNB'ye Paging gönderdi (uçtan uca doğrulandı). Tarama: kurma yanıtına 40, değiştirme yanıtına 6, rapora 16
mutasyon ve 5 durum dizisi (yanıtsız UPF, boşta art arda 20 rapor dahil). 67 dizinin hepsi temiz.

## QoS değiştirme (UE -> SMF) ve kapsam
Kapsam ölçümü (llvm-cov, SMF) iki boşluk gösterdi: N4 raporları SMF'nin rapor işleyicisine ulaşmıyordu (lab, silinmemiş
eski oturuma gönderiyordu; düzeltildi, Paging yolu doğrulandı) ve UE'nin QoS değiştirme isteği hiç işlenmiyordu (QoS kuralı
olmayan istek erken reddediliyor). QoS kuralı ve akış tanımı taşıyan 198 dizi koşuldu: hepsi temiz; 30'u
PDUSessionResourceModifyRequest'e kadar ilerledi.

| SMF dosyası | önce (satır) | sonra (satır) |
|---|---|---|
| src/smf/gsm-handler.c | 40/542 | 314/542 |
| src/smf/gsm-build.c | 206/611 | 348/611 |
| src/smf/n4-handler.c | 166/1349 | 263/1349 |
| lib/nas/5gs/types.c (QoS kuralı/akış çözücüsü) | — | 553/940 |

## Prosedürler arası geçişler (14 Aralık gece)
Kayıt, kimlik doğrulama, güvenlik kipi, bağlam bırakma, hizmet isteği, NG Reset, SCTP kopması ve ikinci gNB adımlarını
kurulmuş ya da kurulmakta olan PDU oturumuyla karıştıran 22 dizi (`pdu|gecis`): hepsi temiz.

AMF kapsamı, yalnız PDU taramaları (gecis + pdu + kurulu + n4 + qos, birleşik): `src/amf` 8730/25128 satır (%34),
`gmm_handle_*` 9/10, `gmm_state_*` 7/9, AMF'nin SMF/AUSF/UDM/PCF istemcileri 23/28. 8 Aralık tam taramasında
`gmm_handle_*` 8/10 idi; PDU yolu tek başına buna yakın bir AMF kapsamı veriyor.
