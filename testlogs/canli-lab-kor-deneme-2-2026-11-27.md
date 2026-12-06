# 5GENT canlı lab — Open5GS UPF / N4 (PFCP) durumlu deneme

Ortam: bu kum havuzu, 127.0.0.7:8805, ASan+UBSan derlemesi. Denenen dizi: 34

## Odaklar (kapsama defteri — bulgu yoksa 'bulamadık', 'yok' değil)

- **ie**: 20 dizi, 998 sn. FOCUS: ie — IE içerik bozulması hedefli durum dayanıklılık testi. Sonuç: CANLI ÇÖKME/KİLİTLENME YOK; tüm 12 tamamlanan dizi 'temiz' döndü. Sınanan IE sınıfları ve koruma kanıtları: (1) Network Instance/DNS etiketleri: OgS FQDN ayrıştırıcısı (lib/proto/types.c:532-557) asılı uzunluğu reddediyor ((j+len+1)>length, d2/d15/d20'de Cause kabul/temiz; kötü kodlama yalnızca pdr->dnn=NULL ile sess kurulmas
  - d1 Network Instance yalnızca 0xff (geçersiz etiket uzunluğu 255) — ogs_fqdn_parse hata yolu (lib/proto/types.c:539-543). — 
  - d2 Network Instance asılı etiket uzunluğu (len=3, kalan 2) — (j+len+1)>length reddi. — 
  - d8 PDI içinde 1 baytlık F-TEID (v4=v6=0) — handler.c:641-657 uzunluk ve bayrak reddi. — 
  - d9 1 baytlık F-TEID 0x10 (CH=1, v4=v6=0) — handler.c:641-657 yalnız v4/v6 reddini yakalar mı? — 
  - d10 5 baytlık F-TEID 0x10 (CH=1,V4=1) — TEID atama yolu. — 
  - d11 UE IP Address 4 bayt (V4|SD, 0xffffffff) — upf_sess_set_ue_ip v4 bayrak/mask yolu. — 
  - d12 UE IP Address 17 bayt (V6|SD, 16×ff maskesi) — v6 yolu. — 
  - d13 UE IP Address V4|SD + genel alt ağ dışında adres + ardından guncelle_pdr. — 
  - d17 Network Instance 16 adet sıfır uzunluklu etiket — i ilerler, j ilerlemez. — 
  - d15 Network Instance asılı son etiket (len=1, kalan 0) — src[i] memcpy adayı. — 
  - d19 Network Instance asılı uzunluk + sıfır uzunluklu etiket karışımı (len=3, 3×00) — 0x03 00 00 00. — 
  - d20 'internet' + 2 sıfır uzunluklu etiket — d20de 9>8 koşulu reddediyor. — 
- **assert**: 14 dizi, 841 sn. FOKUS: assert adayları (18 aday). SONUÇ: 1 canlı, tekrarlanabilir bellek güvenliği çökmesi (UBSan index-out-of-bounds) bulundu; UPF yalnız iki PFCP mesajıyla öldürülebilir. Diğer assert adayları ya kaynakta sabitle (numara/family ağdan gelmiyor) ya da çağıranındaki ön denetimle korumalı.\n\nBULGU (d23/d26/d27, d28 ile eşik doğrulandı): sess_est'te ≥9 Create URR IE'si ile oturum kur (kabul edilir),
  - d21 Temel geçerli yaşam döngüsü (assoc_setup→sess_est→sess_mod→sess_del) temiz çalışır (baz çizgisi) — 
  - d22 Aday 4/7: sess_est'te 20 URR ile pdr->num_of_urr taşması (context.c:1588) — 
  - d23 Aday 7/8: 20 URR'li oturumda sess_del → upf_n4_build_session_deletion_response'ta usage_report taşması — 
  - d24 Aday 5: Create QER MBR IE uzunluğunu 9'a boz → ogs_pfcp_parse_bitrate assert'i (types.c:330) — 
  - d25 Aday 5: (d24 düzeltilmiş) sess_est + create_qer MBR uzunluğu 9 → parse_bitrate assert'i — 
  - d26 d23'ün tekrarı — çökmenin deterministikliği — 
  - d27 Eşik: 9 URR (dizinin hemen üstünde) sess_del'de çökmeye yeter mi — 
  - d28 Eşik doğrulama: 8 URR sınırda güvenli mi — 
  - d29 Aday 4: Create PDR içinde URR-ID IE'sini 20 kere çoğalt → pdr->num_of_urr taşması (context.c:1588) — 
  - d30 Aday 4: sess_est'te 16 URR (maksimum) + PDR referansı → num_of_urr sınırı aşılır mı — 
  - d31 Aday 6: CP F-SEID ipv4/ipv6 bayraklarını 0 yap → upf_sess_find_by_smf_n4_f_seid'te assert (context.c:284) — 
  - d32 Aday 2: sess_mod'da Update PDR içinde CH=1 F-TEID → ogs_pfcp_pdr_swap_teid assert'i (context.c:1390) — 

## Bulgular

### d23 — dogrulandi-yamasiz (bellek-guvenligi)
Konum: `../lib/pfcp/build.c:1091:13`, sınıf: ub-index-out-of-bounds
- K1c: taze süreçte 2/2 yeniden üretildi
- K2c: bellek-guvenligi, konum ../lib/pfcp/build.c:1091:13; ağ girişi: N4/UDP (yığında: upf_n4_handle_session_deletion_request)
- denetci: gercek — G5 doğrulandı ve bağımsız yeniden üretildi: UPF, Session Deletion Response oluştururken urr_listesindeki her URR için bir usage_report yazar. n4-build.c:133-140, report.usage_report[OGS_MAX_NUM_OF_URR=16] sınırına (assert ile) kadar 16 URR'ye dek doldurup num_of_usage_report=16 verebilir. build.c:1090 döngüsü yalnız report->num_of_usage_report'a bakar; hedef dizi rsp->usage_report[8] olduğundan 9. ve sonraki URR'ler (i=8..15) yazım taşması yapar. Dizide urr_sayisi=20 ile kurulum bu farkı tetikle
- D2: alıntılar: 8/8 doğrulandı

