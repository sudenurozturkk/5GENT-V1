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
