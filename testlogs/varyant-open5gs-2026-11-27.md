# 5GENT varyant defteri — open5gs-ubsan

Her satır: upstream'in bir güvenlik düzeltmesi -> çıkarılan desen -> güncel kodda düzeltilmemiş aday kardeşler -> kanıt.
Aday = desen benzerliği + birebir doğrulanmış alıntı; 'kanıtlanamadı' açık olmadığı anlamına gelmez.

## c4bb77331b — pfcp: decode the F-SEID IE within its declared length (2026-11-24)

- Desen: Değişken uzunluklu PFCP IE'sinin (F-SEID) ikili yapısı, kendi uzunluk alanına ve flags bitlerinin duyurduğu alt alanlara göre çözülmeden kopyalanması: len denetlenmeden presence-olduktan-sonra verinin doğrudan yapıya alınıp alanlarının kullanılması ve bayt sırası dönüşümünün ham IE verisi üzerinde yerinde yapılması.
- Arama desenleri: `_f_seid\.data`, `f_seid\.presence`, `be64toh\(.*f_seid`, `cp_f_seid|up_f_seid|old_cp_f_seid`, `->f_seid`, `f_seid_t \*`


## df12c6ed6d — gtp: check F-TEID IE length before reading it (2026-11-23)

- Desen: Değişken uzunluklu F-TEID IE'si (OGS_TLV_VAR_STR) varlık denetiminden sonra doğrudan sabit yapı (ogs_gtp2_f_teid_t) olarak okunuyor; IE uzunluğu, başlık (5) + V4/V6 bayraklarının duyurduğu adres uzunlukları için asla doğrulanmıyor — kısa bir IE, tamponun dışından teid/addr okur.
- Arama desenleri: `[`, `"`, `t`, `e`, `i`, `d`, ` `, `=`, ` `, `b`, `e`, `3`, `2`, `t`, `o`, `h`, `"`, `,`, ` `, `"`, `f`, `_`, `t`, `e`, `i`, `d`, `.`, `*`, `-`, `>`, `d`, `a`, `t`, `a`, `;`, `\`, `s`, `*`, `$`, `"`, `,`, ` `, `"`, `f`, `_`, `t`, `e`, `i`, `d`, `_`, `c`, `h`, `e`, `c`, `k`, `"`, `]`

- **`sgwc_s11_handle_modify_bearer_request (iç bearer_contexts_to_be_modified kolundaki ikinci erişim)`** (src/sgwc/s11-handler.c:587, güven 0.4, alıntı 3/3): sgwc_s11_handle_modify_bearer_request'te s1_u_enodeb_f_teid için yama denetim ekledi (satır 531), ancak sgwc_s5c_handle_modify_bearer_request'ın SMF karşılığı yamalı olmasına rağmen SGW-C tarafında s4_u_sgsn_f_teid kolu denetimsiz kalıyor: SMF'de satır 640'ta yama ile denetlenen aynı IE, benzer SGW-C akışında F-TEID doğrulamadan kullanılıyor (SGW-C s5c-handler.c satır 729 kolu aynı deseni taşıyor). — kanıt: **kanıta gönderilmedi**
- **`smf_s5c_handle_modify_bearer_request (bearer_contexts_to_be_modified.s4_u_sgsn_f_teid kullanımı)`** (src/smf/s5c-handler.c:706, güven 0.3, alıntı 3/3): Yama bu işlevde bearer_contexts_to_be_modified[i].s4_u_sgsn_f_teid için satır 640'ta denetim ekledi, ancak aynı IE'nin 706. satırdaki kullanım yolunda (bearer bulunduktan sonraki Data Plane(DL) bloğu) denetim yalnızca üst döngü girişindeki ilk kontrol koluyla yapılıyor; EBI'ye göre bearer bulunamadığında break edilir, ancak presence kolu 698'de ayrı kontrol edildiğinden 706'daki erişim için uzunluk denetimi varlık denetimine bağlı kalmıyor — 640'taki koşul yalnız ilk presence==0 yanlışsa uygulanıyor. — kanıt: **kanıta gönderilmedi**
- **`smf_s5c_handle_create_session_request (WLAN/EUTRAN bearer kolları)`** (src/smf/s5c-handler.c:404, güven 0.35, alıntı 5/5): Yama bearer_contexts_to_be_created[0].s5_s8_u_sgw_f_teid ve s2b_u_epdg_f_teid_5 için satır 172/190'da denetim ekledi, ancak 380-430 arasındaki bearer ekleme döngüsündeki i>0 elemanları için ayrı uzunluk denetimi yok: satır 404/416'daki erişim yalnızca [0] indeksine eklenen denetime dayanıyor, döngünün ilerleyen elemanları için presence denetimi bile görülmedi. — kanıt: **kanıta gönderilmedi**
- ~~`sgwc_s11_handle_create_session_request`~~ elendi: yamanın düzelttiği yerin kendisi
- ~~`sgwc_s5c_handle_create_session_response`~~ elendi: yamanın düzelttiği yerin kendisi

## d82bf39d66 — smf: bound QoS rules from the H-SMF in the V-SMF modification command (2026-11-23)

- Desen: H-SMF'ün V-SMF'e 5GSM mesajına gömmek için H-SMF/SBI kaynağından base64 kodlu qosRules/qosFlowDescription IE'lerini çözerken, H-SMF kaynaklı OpenAPI listelerindeki öğe sayısı (num) döngü sınırı OGS_NAS_MAX_NUM_OF_QOS_RULE (8) / OGS_NAS_MAX_NUM_OF_QOS_FLOW_DESCRIPTION (8) aşılmadan önce denetlenmiyor; ayrıca çoklu-kural tamponu tek elemanlı hedef diziye doğrudan ayrıştırılıyordu (stack buffer overflow, OOB yazma).
- Arama desenleri: `qos_rules|qosFlowSetupItem->qos_rules|gsm_decode_base64`, `OpenAPI_list_for_each\(sess->h_smf`, `num\]`

- **`gsm_build_pdu_session_establishment_accept`** (src/smf/gsm-build.c:135, güven 0.5, alıntı 1/1): Yamada kapatılan üç hedef listeye (qosFlowsAddModRequestList, qosFlowsRelRequestList, nsmf-handler kaynaklı listeler) H-SMF kontrol düzleminden gelen, eleman sayısı sınırsız OpenAPI listeleri üzerinden base64 qosRules işleniyordu; gsm_build_pdu_session_establishment_accept aynı tasarımın kurulum-fazı kardeşidir: HOME_ROUTED_ROAMING_IN_VSMF dalında sess->h_smf_qos_flows_setup_list'ten gelen öğenin qos_rules'u gsm_decode_base64 ile çözkurulum aşamasında kurulum-fazı kardeşidir: HOME_ROUTED_ROAMING_IN_VSMF dalında sess->h_smf_qos_flows_setup_list'ten gelen öğenin qos_rules'u gsm_decode_base64 ile çözülür, ancak num/eleman-sayısı sınırı veya OGS_NAS_MAX_QOS_RULES_LEN gibi doğrulama uygulanmaz ve öğe NULL denetimi yapılmaz. — kanıt: **kanıta gönderilmedi**

## 85ee3dc786 — amf/mme: check the target's handover state before acting on its messages (2026-11-18)

- Desen: Handover üretim hattında hedef ran_ue/enb_ue'nin el sıkışma durumu (ran_ue_ngap_id/enb_ue_s1ap_id != INVALID_..._ID) veya AMF/MME-UE'nin aktif NG/S1 bağlamı (amf_ue->ran_ue_id/enb_ue_id == ran_ue/enb_ue->id) mesaj işlenmeden önce denetlenmiyor; nokta-değil bir state-validation eksikliği (asloumayan hedef bağlamı üzerinden action). Yama 4 mesaj işleyicisine (handover request-ack / failure / notification / error-indication) ve path-switch'e serving-context denetimi ekledi.
- Arama desenleri: `INVALID_UE_NGAP_ID`, `INVALID_UE_S1AP_ID`, `Handover already acknowledged`, `Handover not acknowledged`, `mme_ue->enb_ue_id != enb_ue->id|amf_ue->ran_ue_id != ran_ue->id`

- **`s1ap_handle_handover_cancel`** (None:4455, güven 0.55, alıntı 2/2): Yama HANDOVER FAILURE'a 'target zaten acknowledge etti' (target_ue->enb_ue_s1ap_id != INVALID_UE_S1AP_ID) denetimi ekledi; s1ap_handle_handover_cancel'de kaynak eNB'den gelen iptal için target_ue üzerinde aynı acknowledge-durumu denetimi hiç yok: acknowledge edilmiş/edilmemiş her hedef için s1ap_send_ue_context_release_command(target_ue, ... S1AP_UE_CTX_REL_S1_HANDOVER_CANCEL) tetikleniyor. — kanıt: **kanıta gönderilmedi**
- **`s1ap_handle_enb_status_transfer`** (None:4598, güven 0.45, alıntı 1/1): Yamanın ngap_handle_handover_failure/s1ap_handle_handover_failure'a eklediği 'ikinci yanıt hiçbir isteği yanıtlamaz' deseni; MME tarafındaki eNB STATUS TRANSFER işleyicisi aynı mantıksal aşamayı (Handover Resource Allocation sonrası transfer) hedefin acknowledge durumuna (target_ue->enb_ue_s1ap_id == INVALID_UE_S1AP_ID) hiç bakmadan işliyor. — kanıt: **kanıta gönderilmedi**

## 94e8fa1781 — s1ap: reject unsupported eNB IDs without aborting (2026-11-09)

- Desen: ASN.1 çözülmüş yapının BIT_STRING/OCTET_STRING alanından, protokol kısıtı (boyut/bits_unused) denetlenmeden sabit genişlikte okuma yapılıyor (buf[0..3], memcpy 3 bayt); yamada alan adı boyutu kullanılmadığından .buf/.size doğru değilse OOB okuyor
- Arama desenleri: `ogs_asn_OCTET_STRING_to_uint32`, `ogs_asn_OCTET_STRING_to_uint24`, `ogs_asn_OCTET_STRING_to_uint16`, `ogs_asn_BIT_STRING_to_uint32`, `ogs_ngap_GNB_ID_to_uint32`, `tAI->pLMNIdentity.buf`, `tAI->tAC.size`, `fiveG_TMSI`

- **`ogs_asn_OCTET_STRING_to_uint32`** (lib/asn1c/util/conv.c:103, güven 0.5, alıntı 3/3): Yamadaki homeENB_ID buf[0..3] okumasının birebir kardeşi: hem buf==NULL hem size/bits_unused kısıtı yok; ASN.1 tipi kısıtsız OCTET_STRING olduğundan size<4 (hatta 0) değerle çözülebilir ve buf[3] erişimi tahsis dışına taşar — kanıt: **kanıta gönderilmedi**
- **`ogs_ngap_GNB_ID_to_uint32`** (lib/ngap/conv.c:38, güven 0.45, alıntı 2/2): Yamanın ENB_ID karşılığı NGAP kardeşi: BIT_STRING->buf NULL veya boş/uyumsuz size-bits_unused durumunda denetim yok; PER şeması GNB ID 22-32 bit dâhilinde boyutu zorunlu kılmaz, ham uint64 okuma taşabilir — kanıt: **kanıta gönderilmedi**
- **`ogs_ngap_ASN_to_5gs_tai`** (lib/ngap/conv.c:157, güven 0.4, alıntı 2/2): Pek çok AMF/MME/SMF çağıranı aracılığıyla erişilen sabit boyutlu kopyalar: memcpy(...) tAI->pLMNIdentity.buf'dan OGS_PLMN_ID_LEN (3 bayt) ve tAC için ogs_asn_OCTET_STRING_to_uint24, .size denetimi olmadan, NGAP tarafında s1ap tarafındaki gibi 'sizeof' denetimi yok — kanıt: **kanıta gönderilmedi**
- **`ogs_asn_OCTET_STRING_to_uint16`** (lib/asn1c/util/conv.c:86, güven 0.3, alıntı 1/1): Aynı yardımcı aile: 2 baytlık sabit genişlikte okuma, ne NULL ne boyut denetimi; kısa vadede 0 uzunluklu bir OCTET_STRING'de 1 bayt kaybı garanti eder — kanıt: **kanıta gönderilmedi**

## a2ac73ee19 — mme: reject a PDN disconnect whose linked EBI is not the default bearer (2026-11-09)

- Desen: ESM mesajının IE'sindeki kimlik (Linked-EBI) yalnızca 'taşıyıcı var mı' aramasıyla doğrulanıyor; bu kimliğin protokolün zorunlu kıldığı anlam rolü (default taşıyıcı) ve ESM başlığındaki ayrı EBI alanının 0 olması gerektiği hiç denetlenmiyor, böylece yanlış/sahte kimlik bearer→sess zincirini dolandırmış oluyor.
- Arama desenleri: `mme_bearer_find_by_ue_ebi`, `linked_eps_bearer_identity`, `mme_default_bearer_in_sess`


## aaddc921dc — [GTP] Reject zero-length ULI IE (2026-09-26)

- Desen: TLV/LV ayrıştırıcı sonucu (0 = ayrıştırma başarısız/sıfır uzunluk) yalnızca "IE uzunluğu == çözülen bayt sayısı" ile karşılaştırılıp ayrıştırıcının başarısızlık/0 dönüş değeri yok sayılarak doğrulanıyor; başarısız ayrıştırma sonrası çözülmüş (memset'lenmiş ama doldurulmamış) yapı kullanılıyor. Uygulanan örnekte (GTPv2 ULI) alan başına sınır denetimi vardı ama ilk bayt (flags/geo_loc_type) için octet->len < 1 ön koşulu eksikti ve çağıranlar `len == decoded` yerine `decoded > 0 && len == decoded` denetlemeli. Kardeş sınıfı: aynı protokol ailesinin diğer sürümündeki eşdeğer ayrıştırıcı (ogs_gtp1_parse_uli) ve onu çağıran, ayrıca çözülmüş yapının düz memcpy ile sabit hedef tampona kopyalandığı yerler.
- Arama desenleri: `ogs_gtp[12]_parse_uli\(`, `\.len (==|!=) (decoded|uli_len)`, `memcpy\(&uli_buf, .*user_location_information\.data`

- **`smf_fd_msg_avp_add_3gpp_uli (GTPv2 dalında çözülmüş uli kullanımı)`** (src/smf/fd-path.c:117, güven 0.2, alıntı 3/3): Yamanın s5c-handler/fd-path bağlamındaki çekirdek deseni: ayrıştırıcı sonucu `uli_len == 0 || ...len != uli_len` ile reddedilen yerde EK olarak çözülmüş uli yapıdaki varlık (flags.cgi/sai/rai/tai/e_cgi/enodeb_id) içeriğinin GEÇERLİLİĞİ doğrulanmıyor; burada da 117-140 satırlarında yalnızca flag kombinasyonuna göre dal seçilip `ogs_gtp2_build_uli` ile yeniden kodlanıyor ve üretilen uli_len (0..max) hiçbir ayrı sınır denetimi olmaksızın Diameter AVP uzunluğu olarak kullanılıyor — yamadaki `uli_len == 0` denetimi yalnızca ilk parse_uli dönüşünü kapsıyor. — kanıt: **kanıta gönderilmedi**
- **`smf_gn_handle_update_pdp_context_request (ULI depolama/parçalı doğrulama)`** (src/smf/gn-handler.c:483, güven 0.15, alıntı 2/2): Aynı 'TLV verisini depolayıp daha sonra ayrıştır' sözleşmesinin ikinci kullanım noktası: Create PDP Context Request'te ULI hem depolanıyor hem `ogs_gtp1_parse_uli(...)==0` ile reddediliyor (gn-handler.c:155), ancak Update PDP Context Request'te gelen yeniden ULI elemanı için hiç parse/doğrulama yok — s5c-handler'da yamayla create yoluna eklenen `decoded == 0 ||` deseninin bu Gn mesaj türündeki karşılığı yok. — kanıt: **kanıta gönderilmedi**

## bb810d3847 — core: fix 1-byte OOB write in ogs_buffer_to_bcd() (2026-09-19)

- Desen: TBCD→NUL sonlandırmalı ASCII kod çözmede, yazılacak bayt sayısı (2*in_len + NUL) hedef tamponun boyutuna göre denetlenmiyor (length-parametre-bounds yok)
- Arama desenleri: `ogs_buffer_to_bcd\(`, `out_p\[i\*2\]|0x30 \+ \(.*& 0x0F\)|0x30 \+ \(\(.*& 0xF0\) >> 4\)`, `ogs_bcd_to_buffer\(|0xF0\).*\|= 0xF0|\(in_len \+ 1\) / 2`

- **`ogs_bcd_to_buffer`** (lib/core/ogs-conv.c:140, güven 0.55, alıntı 3/3): TBCD kodlayıcı kardeşi: girdi dizesi strlen(in) bayta karşılık tampon boyut parametresi yoktur; yamalı çıkıştırıcı gibi, hedef diziye yazılacak bayt sayısı ((in_len+1)/2 + olası 0xF0 sonlandırma) hiçbir sınıra göre denetlenmez; hata ilkel dize güvenliğine değil çağıranın sabit boyutuna taşar — kanıt: **kanıta gönderilmedi**
- ~~`ogs_bcd_to_buffer_reverse_order`~~ elendi: yamanın düzelttiği yerin kendisi

## cdcd97e1b2 — nas: fix OOB read in Session-AMBR decoder (2026-09-17)

- Desen: nas-decoder-lv-alt-sinir: ogs_nas_5gs_decode_session_ambr'ın yamayla düzelttiği hata, LV tipi IE çözücülerinde 1 baytlık length değerinin yalnızca "sizeof(*ie) < size" ÜST sınırıyla denetlenip "size != sizeof(*ie)" ALT/EŞİTLİK sınırının yokluğuydu: length, yapının fixed alanlarının (özellikle uint16_t value/psi/max_cid) olduğu kadar küçük olduğunda, uint16_t ağ bayt sırası düzeltmesi (be16toh) ve sonraki işleyiciler, memcpy'nin asla yazmadığı (başlatılmamış) struct baytlarını okuyordu; yama ayrıca "source" işaretçisinin çözülmüş hedef yapıyı göstermesi gerektiği halde çözülmemiş ham akışı göstermesi nedeniyle OOB okuma ürettiğini de ortadan kaldırdı.
- Arama desenleri: `size = sizeof\(uint8_t\) \+ [a-z_]+->length;`, `if \(sizeof\(\*[a-z_]+\) < size\) \{\n\s+ogs_error\("IE size too big`, `->[a-z_]+(\.[a-z_]+)? = be16toh\(`

- **`ogs_nas_5gs_decode_allowed_pdu_session_status`** (lib/nas/5gs/ies.c:1441, güven 0.7, alıntı 4/4): Yamanın düzelttiği Session-AMBR çözücüsüyle birebir aynı üretilmiş desen: LV çözücü 1 baytlık length'i alıp yalnızca 'sizeof(*x) < size' ÜST sınırı denetliyor; alt sınır yok. psi alanı, memcpy'de length < 2 olduğunda (ör. length=1, size=2) başlatılmamış struct yığınını okur; length=0'da psi tamamen çöp olur. Yama Session-AMBR'ye 'size != sizeof(*x)' denetimi ekledi, burada yok (ies.c:5898'deki eşdeğer denetim Allowed-PDU-session-status'ta mevcut değil). — kanıt: **kanitlanamadi**
- **`ogs_nas_5gs_decode_pdu_session_status`** (lib/nas/5gs/ies.c:3250, güven 0.7, alıntı 4/4): Aynı üretilmiş kod şablonunun üçüncü kopyası (TLV 4-34, psi uint16_t, tek üst sınır denetimi): yamadaki 'size != sizeof' alt sınır denetimi olmadan psi, length < 2 iken başlatılmamış bellek üzerinden okunuyor; PDU_SESSION_STATUS(Service Request yanıtında çözülür, psi ağdan alınan veriye göre kullanılır). — kanıt: **kanitlanamadi**
- **`ogs_nas_5gs_decode_uplink_data_status`** (lib/nas/5gs/ies.c:4030, güven 0.7, alıntı 4/4): Yamalı Session-AMBR çözücüsünün dördüncü birebir şablon kardeşi (TLV 4-34, uint16_t psi, yalnız üst sınır denetimi): length < 2 iken be16toh, memcpy ile başlatılmayan psi baytlarını okur; Service Request yolunda psi doğrudan smf_... ve amf SM ilkelerini sürükleyen bit alanına dönüşür. — kanıt: **kanitlanamadi**
- **`ogs_nas_5gs_decode_pdu_session_reactivation_result`** (lib/nas/5gs/ies.c:3144, güven 0.65, alıntı 4/4): Aynı kod üreticisinin beşinci şablon kopyası (TLV 4-34, uint16_t psi, yalnız 'IE size too big' üst sınırı): length < 2 iken psi, yamadaki 'size != sizeof(*x)' alt sınır denetiminin yokluğu nedeniyle başlatılmamış struct alanından okunur. — kanıt: **kanitlanamadi**
- **`ogs_nas_5gs_decode_header_compression_configuration`** (lib/nas/5gs/ies.c:6416, güven 0.65, alıntı 4/4): Aynı şablon: LV çözücü 1 baytlık length'i alıp yalnızca üst sınır denetiyor; yamadaki 'size != sizeof(*x)' alt sınır denetimi yok. IE şartnamesi 'TLV 5-257' (value en az 4, size en az 5) olduğundan length < 4 iken max_cid uint16_t'ı başlatılmamış bellekten okunur (ikinci uint16_t profil baytları da çöp). — kanıt: **kanıta gönderilmedi**
- **`ogs_nas_eps_decode_header_compression_configuration`** (lib/nas/eps/ies.c:4779, güven 0.65, alıntı 4/4): Yamanın 5GS dosyasına uyguladığı düzeltmenin EPS/4G kütüphanesindeki (MME tarafında) tıpatıp aynı şablon kopyası: aynı üretilmiş kod, aynı üst-sınır-tekil denetim, aynı uint16_t max_cid bayt-sırası düzeltmesi; alt sınır denetimi burada da yok (TLV 5-257, value >= 4 şartı denetlenmiyor). — kanıt: **kanıta gönderilmedi**

## 434825c66d — [AMF/MME] Reject PathSwitchRequest when the source RAN node is gone (2026-09-10)

- Desen: Durum zayıflatılmış/kaldırılmış RAN düğümü ile ilişkili UE bağlamının (ue->ran_node_id) geçerliliği, UE'yi yeni RAN düğümüne taşıyan işleyicide (PathSwitchRequest) denetlenmeden kullanılıyor: amf_gnb_remove()/mme_enb_remove() düğümü önceden serbest bıraktığında, takip eden işleyiciler havuzdan geri alınan (freed-and-reused) amf_gnb_t/mme_enb_t belleğine (ogs_list_remove(&enb->ran_ue_list/enb_ue_list, ue) yoluyla) yazıyor — ctx-asli-tür bozulması.
- Arama desenleri: `switch_to_(gnb|enb)\(`, `if \(!(_gnb|_enb)_find_by_id\(`, `ogs_list_remove\(&gnb->ran_ue_list|ogs_list_remove\(&enb->enb_ue_list`

- **`ran_ue_switch_to_gnb`** (src/amf/context.c:1506, güven 0.85, alıntı 3/3): Yamada ngap_handle_path_switch_request çağıranına eklenen !amf_gnb_find_by_id(ran_ue->gnb_id) denetimiyle aynı bozuk bellek yazma deseni ama AMF tarafındaki muadil yardımcıda: ran_ue_switch_to_gnb() amf_gnb_find_by_id(ran_ue->gnb_id) ile havuzdan geri alıp (satır 1506-1507'de yalnızca NULL olarak iade edilme denetlenir, tekrar kullanım denetlenmez) hemen ardından ogs_list_remove(&gnb->ran_ue_list, ran_ue) (satır 1510) ile serbest bırakılmış nesneye yazıyor — yamanın sadece çağıranı düzelttiği, tüketim noktasındaki rastgele havuz kimliği (arbitrary pool-id) kod yolu hâlâ açık. — kanıt: **kanitlanamadi**
- ~~`enb_ue_switch_to_enb`~~ elendi: yamanın düzelttiği yerin kendisi

---
## Koşum notları (27 Kasım 2026, bulut kum havuzu, Open5GS `build_ubsan`)

- Madenci: 2025-01-01'den beri 40 aday yama; ilk 10 analiz edildi. Varyantçı glm-5.3, denetçi qwen3.8-flash-next.
- İlk koşum (`/tmp/varyant1`) 2 yamadan sonra durduruldu: protokol kütüphaneleri (lib/pfcp, lib/gtp, lib/nas…) kanıt
  ortamında derlenemediği için aynı aday (`ogs_pfcp_far_find_by_pfcp_session_report`) iki kez "kapsam dışı" elendi. Kapsam
  düzeltildi; ikinci koşum (`/tmp/varyant2`) 30 dk arka plan sınırında kesildi ve `--devam` ile sürdürüldü. Defter yazımı
  JSON'dan yüklenen kayıtta biçim hatasıyla çöktü (düzeltildi; defter JSON'dan yeniden üretildi).
- 20 aday, 4'ü "yamanın düzelttiği yerin kendisi" diye elendi; kapsam dışı eleme kalmadı. En güvenilir 5 aday kanıta girdi, 5'i de
  KANITLANAMADI (ran_ue_switch_to_gnb + 4 NAS 5GS çözücüsü).
- NAS çözücüleri için kanıtçı notu (kaynakla uyumlu, doğrulanmadı): Session-AMBR yamasının eklediği alt sınır denetimi bu
  kardeşlerde yok; length < 2 iken `psi` alanı yazılmadan okunuyor (be16toh). Okuma hedef yapının İÇİNDE kalır → ASan sınıfı değil,
  başlatılmamış değer kullanımı (MSan sınıfı) adayı. Çağıranın yapıyı sıfırlayıp sıfırlamadığı DOĞRULANMADI.

## Doğrulanan kardeş desen: `ogs_pfcp_far_find_by_pfcp_session_report` (lib/pfcp/context.c:2146-2158)

İlk koşumda iki ayrı yamadan (c4bb77331b PFCP F-SEID, df12c6ed6d GTP F-TEID) önerildi; ikinci koşumda model önermedi (model
çıktısı koşumdan koşuma değişiyor), bu yüzden elle sınandı.
- Desen: Error Indication Report içindeki Remote F-TEID (VAR_STR) yalnız `presence` ile denetleniyor; IE uzunluğu okunmadan
  `teid` (bayt 1-4), `addr` (4) / `addr6` (16) okunuyor. Düzeltilen F-SEID/F-TEID yollarıyla aynı sınıf.
- Harness (IE verisi tam boyutlu tamponda): kısa IE'lerde ASan heap-buffer-overflow READ — 1 bayt (context.c:2149), V4 adresiz 5
  bayt, V6 adresiz 5 bayt ve V6 15 baytlık adres (context.c:2158). Tam V4 (9) / tam V6 (21) temiz.
- Yerel yama `fivegent/hat/hedefler/open5gs_yama/ogs_pfcp_far_find_by_pfcp_session_report-remote-f-teid-uzunlugu.patch`
  (len < 5 ve bayrağa göre 5+4 / 5+16 denetimi): yamalı harness 7/7 girdide temiz, 60 sn fuzz ≈20,6 milyon koşum temiz;
  yamasız 60 sn fuzz ilk girdilerde çöktü.
- GERÇEK YOL ve ETKİ (sınırlı): çağıranlar SMF (`smf_n4_handle_session_report_request`, src/smf/n4-handler.c:1816) ve SGW-C
  (src/sgwc/sxa-handler.c:1630); girdi UPF'ten gelen PFCP Session Report Request. TLV çözücü VAR_STR'yi KOPYALAMAZ
  (`v->data = tlv->value`, ogs-tlv-msg.c:489), yani okuma IE sınırını en çok 16 bayt aşar ama alım tamponunun içinde kalır:
  bitişik IE baytları ya da tampondaki eski veri TEID/adres eşleşmesine girer ve `ogs_error` ile SMF günlüğüne yazılır.
  Gerçek yolda ASan'ın görmesi beklenmez; çökme ya da uzaktan DoS GÖZLENMEDİ. Saldırgan modeli: N4'te UPF rolündeki eş.
  Ağır bir etki iddiası yok; bulgu "IE sınırı dışı okuma, düşük etki" olarak sınıflanır. Upstream'e bildirim Sudenur'un kararı.
