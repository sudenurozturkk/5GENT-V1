# 5GENT canlı lab — Open5GS UPF / N4 (PFCP) durumlu deneme

Ortam: bu kum havuzu, 127.0.0.7:8805, ASan+UBSan derlemesi. Denenen dizi: 17

## Odaklar (kapsama defteri — bulgu yoksa 'bulamadık', 'yok' değil)

- **ie**: 3 dizi, 870 sn. ODAK: IE icerikleri (F-TEID CH/CHID/V4/V6 + uzunluk, UE IP, Network Instance, OHR/OHC, Apply Action, sifir uzunluklu IE). Bütceyi ~%55 okuma, ~%45 canli deneme olarak kullandim; canlida 3 dizi denedim (biri referans), UC KILLME/KILITLEME BULUNAMADI — ucunde de durum temiz.  KOD TARAFINDA ISARETLENEN (henüz canli kanitsiz) DURUM/ZAAF ADAYLARI: 1) lib/pfcp/handler.c:1023-1028 (ogs_pfcp_handle_update
  - d1 Temel gecici yasadasi yasam dongusu (assoc+sess_est) referans davranisi — Her iki adim Cause=Request accepted, durum=temiz. UP SEID 184 atandi.
  - d2 F-TEID CH|CHID|V4 (0x85)+choose_id=9 ile ayni CHID'yi iki PDR'a kopyala (cogalt) -> find_by_choose_id choosed_pdr->f_teid_len=1 memcpy ile pdr->f_teid.ch=1 kali — Cause=Request accepted, durum=temiz. Cod alt PDR'lara kopyalandi; UPF her PDR'a kendi F-TEID'ini atadi ve CHID eslesmesi yuzeyde zararsiz gecti. Bu dizide cogal
  - d3 Update PDR icindeki F-TEID'i uzunluk_boz=250 yap -> handle_update_pdr clamp'siz pdr->f_teid_len=250 atar -> ayni mesajdaki Create PDR ayni CHID ile choosed_pdr  — 
- **assert**: 14 dizi, 775 sn. Hiçbir assert/fatal çökmesi CANLI olarak üretilemedi; ASan+UBSan'lı UPF çalıştırılan 9 dizinin hiçbirinde çökme ya da kilitlenme olmadı (hepsi 'temiz').\n\nKAYNAK KANITIYLA KORUMALI (kapsama defteri):\n- lib/pfcp/types.c:330 — types.c:309 uzunluk != 10 ise assert'ten önce return 0.\n- src/upf/context.c:284 — src/upf/context.c:377 f_seid->ipv4==0&&ipv6==0 durumunu assert'ten önce reddediyor.\n- lib
  - d4 temel yaşam döngüsü referansı (assoc→sess_est→sess_del) — 3 adım da Request accepted, durum temiz. Harness/protokol tabanı sağlam.
  - d13 yalnız heartbeat referans gözlemi — Yanıt 'yok' raporlanıyor (ham/heartbeat adımlarında yanıt gözlemi güvenilmez); süreç temiz. Bu yüzden Cause yorumu yalnız şablon adımlarında geçerli.
  - d9,d10,d11,d14,d15,d16,d17 mutasyon yolu isim/numara ile bulunamadı: ['update_pdr','pdi','f_teid'], ['create_pdr','f_teid'], ['update_far','forwarding_parameters','outer_header_creation'] — Ayrı bir dizi adı olarak sess_mod/sess_est şablonları yanıt üretiyor ama mutasyon içeren adım HİÇ gönderilmiyor (hata: kodlama). sess_mod değişiksiz gönderildiğ
  - d14 H1: Update PDR içinde local_f_teid uzunluğunu 0'a boz → pdr->f_teid_len=0, f_teid.ch=0; sonra restoration_indication ile swap → context.c:1390 assert — Mutasyon uygulanamadı (yol bulunamadı). Kaynakta korunumsuzluk doğrulandı (hafıza G1/G2) ama CANLI ÜRETİM YAPILAMADI.
  - d7 context.c:1588 pdr->num_of_urr < OGS_ARRAY_SIZE(pdr->urr) assert'i: aynı URR'yi birden çok Create PDR ile bağlayarak taşır — sess_mod yeni_pdr=[2,3,4,5]+urr_ref=1 kabul edildi (Request accepted), durum temiz. Kaynak denetimi de korumalı: URR-ID 1..OGS_MAX_NUM_OF_URR ile sınırlı (handl
  - d12,d8 src/upf/context.c:284 assert(OGS_OK==ogs_pfcp_f_seid_to_ip): F-SEID'de ipv4/ipv6 bayrakları ikisi de 0 olan (uzunluk 1 ve 8 bayt ham F-SEID IE'li) Association S — Durum temiz, çökme yok. Kaynak: upf_sess_add_by_message bu durumu assert'ten ÖNCE reddediyor (context.c:377 'No IPv4 or IPv6' → KORUMALI: src/upf/context.c:377)
  - d6,d12 path.c:158 / xact.c:260 assert_if_reached (kısa/kesik başlık, SEID'i olmayan tip 11 yanıtı, xact durum makinesi): 6/8/9/10/12 baytlık kesik PFCP başlıkları ve g — Hepsi düşürüldü ya da yanıt üretmeden geçti; süreç her dizide temiz. Kilitlenme yok.
  - d5 path.c:542/546 send_error_message (cause 0 / offending IE 0 ile) — zorunlu IE eksik/silinmiş Create PDR ve derneksiz mesaj yolları — Yollar bozulduğu için mutate edilmiş mesaj gitmedi; derneksiz sess_est/sess_del (d15,d16) ve değişiksiz dizilerde çökme yok → KORUMALI (send_error_message yalnı
  - d15 aynı CP F-SEID ile tekrarlı Sess Est (context.c:1521/1522 object_teid_hash_set tipleri) ve oturum sayısının çoğaltılması (kaynak tükenmesi) — 7 Sess Est: 6 kabul + 1 'No resources available'; durum temiz — havuz tükenmesi assert değil düzgün Cause ile reddediliyor.
  - d16 yanlış/zorla SEID ile Sess Est/Sess Del (oturum/dernek varsayımı, n4-build.c:134, build.c:1089 kullanım-raporu dizileri) — Bilinmeyen SEID'ler 'Session context not found' ile düzgün reddedildi; durum temiz. n4-build.c:134 / build.c:1089 assert'leri yalnız URR kullanım raporu üretild
  - d11 context.c:1766 far_f_teid_hash_set 'Unknown family' — Update FAR Outer Header Creation aile bitlerini bozarak — Mutasyon yolu bulunamadı, mesaj gitmedi. Kaynak: family gnode->addr'dan (ogs_gtp_node_add_by_ip) geliyor, ağ verisiyle AF_INET/AF_INET6 dışı değer üretilemiyor 
  - d11 n4-handler.c:141/142, 400/401 ogs_fatal 'CHECK CONFIGURATION: upf.gtpu' — OHC'li FAR'da GTP-U eşi kurulumu — Canlıda çökme görülmedi (mutasyon gitmedi). Kaynak: ogs_pfcp_setup_far_gtpu_node OHC yoksa OGS_DONE döner (context.c:1204); OGS_ERROR yalnız gtpu_sock yapılandı

## Bulgular

Çökme ya da kilitlenme gözlenmedi (bu dizilerle).
