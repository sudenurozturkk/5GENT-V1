# 5GENT ajan koşumu

Başlangıç: 2026-11-26 21:27:18

## Özet

| İşlev | Hipotez | Sonuç(lar) | Süre |
|---|---|---|---|
| `nghttp2_frame_unpack_altsvc_payload` | 1 | kanitlanamadi | 990 sn |
| `nghttp2_hd_inflate_hd_nv` | 3 | denetci:belirsiz, harness_kurulamadi | 2062 sn |

Sonuç dağılımı: denetci:belirsiz=1, harness_kurulamadi=1, kanitlanamadi=1

Model kullanımı: avci: 22 istek, 192716 girdi + 5582 çıktı token, 5 hata, 976 sn, kanitci: 45 istek, 500173 girdi + 18706 çıktı token, 9 hata, 1553 sn, denetci: 9 istek, 66404 girdi + 1420 çıktı token, 7 hata, 206 sn, yamaci: 0 istek, 0 girdi + 0 çıktı token, 0 hata, 0 sn

## `nghttp2_hd_inflate_hd_nv` — denetci:belirsiz

**Hipotez:** hd_inflate_read_huff `if ((size_t)(last - in) >= inflater->left) last = in + inflater->left;` ile girdiyi left'e kısıtlar ve hd_inflate_read (satır 1780) nghttp2_min_size kullanır; her ikisinin yazma hedefi rcbuf ya left+1 (düz) ya huff_estimate_decode_length(left)+1 = left*8/5+1 (huffman). Huffman kodu 5 bitten kısa simge üretmediği için (max 256/160 = 8/5) buf->last taşması çıkış kod adediyle sınırlı ve +1 NUL için ayrılan bayt korunuyor. left uint32 (decode_length out:uint32, hd_inflate_read_len satır 1703/1715 `if (out > maxlen)` ile NGHTTP2_HD_MAX_NV / tablo boyutu / min(max,max) ile üstten bağlı) olduğundan left+1 veya left*8/5+1 tamsayı taşması yapmaz. Bu denetimlerin hepsi sağlam: yazma-tasmasi / tamsayi hipotezi ÜRETİLMEDİ.

- **T:** kanıtçı 'harness_kurulamadi' bildirdi, ama harness h02_446af1 hedef kodda çökme kaydetti -> tesadüfi bulgu olarak kapılara alındı
- **K1:** K1: yeniden üretildi
- **K2:** K2: suçlu çerçeve hedef/kütüphane kodunda
- **Denetçi:** belirsiz — ASan çökmesi hedef fonksiyon nghttp2_hd_inflate_hd_nv'de değil; kurucu nghttp2_hd_inflate_new2'nin 2345. satırında (`*inflater_ptr = &p->inflater;`) NULL'a yazma SEGV'si. Kaynak kodu ve iki gerçek çağıranı (nghttp2_hd_inflate_new, nghttp2_session_client_new/_server_new → nghttp2_hd_inflate_init) incelendi; bu yolda NULL yazma üretebilecek mantık bulunamadı. Kurucu, gerçek çağıranlar (nghttp2_hd_inflate_new, doğrudan NULL geçirir; session kurulumu &p->inflater benzeri geçerli adres kullanır) tarafında doğrulanabilen bir bellek hatası göstermiyor. Kanıtçı iddiası (rcbuf left+1 taşması) asla test edilemedi çünkü yürütme hedefe ulaşamadı. Çökme AddressSanitizer altında tekrar üretilebilir kanıt sunulamadığından (ASan SEGV bir bellek erişim hatası raporu değil) hata iddiası doğrulanamaz. (sözleşmeye uygun harness: True). Kök neden: Kaynak analizi (lib/nghttp2_hd.c:2305-2348): nghttp2_hd_inflate_new → nghttp2_hd_inflate_new2(inflater_ptr, NULL) ile çağrılır; new2, hd_inflater_with_mem büyüklüğünde tahsis yapar, nghttp2_hd_inflate_init başarılı olursa `*inflater_ptr = &p->inflater;` (satır 2345) yazar. inflater_ptr NULL ise satır 2345 NULL'a yazma yapar; ancak harness satır 109'da `nghttp2_hd_inflate_new(&inf)` ve satır 111'de `nghttp2_hd_inflate_new(NULL)` ile iletir — kaynakta bu NULL'a indirim yapan bir yol görünmüyor. Yığın ayrıca LLDB'nin çerçeve kayanlarını JIT derlemesine bağladığını gösteriyor. Üretilen kanıt bir ASan bellek hatası raporu değil, tek NULL SEGV; kök neden kaynaktan doğrulanamıyor.. Erişilebilirlik: Kanıt çerçevesi hedef işlev nghttp2_hd_inflate_hd_nv'yi (HPACK ayrıştırma) kapsıyordu; çökme yığınında hiçbir HD-inflate ayrıştırma yolu yer almıyor (yığın LLVMFuzzerTestOneInput → nghttp2_hd_inflate_new2'de sonlanıyor), bu yüzden ağdan gelen HPACK verisinin hangi yolla ulaşıp ulaşamadığı belirsizdir.. Etki: Bilinmiyor: rapor tek bir SEGV (NULL yazma, 0 bayt) — bellek bozulması veya veri ifşası kanıtı yok; kaynakta bu yazmayı açıklayan sınır aşması veya taşma bulunamadı. Hedef işlevdeki (nghttp2_hd_inflate_hd_nv) iddia edilen rcbuf taşması hiç tetiklenmedi.
- **D1:** denetçi etkisi (WRITE) ASan erişim türüyle (None) çelişmiyor
- **D2:** alıntılar: 5/5 doğrulandı

ASan özeti:
```
==4036==ERROR: AddressSanitizer: SEGV on unknown address 0x000000000000 (pc 0x558761909b92 bp 0x7fff6deb1350 sp 0x7fff6deb1320 T0)
#0 0x558761909b92 in nghttp2_hd_inflate_new2 /tmp/hedefler/nghttp2/lib/nghttp2_hd.c:2345:17
#1 0x5587619004aa in LLVMFuzzerTestOneInput /tmp/ajan_ng2/harness/h02_446af1.c:109:9
#2 0x55876180dcb4 in fuzzer::Fuzzer::ExecuteCallback(unsigned char const*, unsigned long) (/tmp/ajan_ng2/harness/h02_446af1+0x58cb4) (BuildId: c4f861e67a895e630f66e991a15
#3 0x5587617f6de6 in fuzzer::RunOneTest(fuzzer::Fuzzer*, char const*, unsigned long) (/tmp/ajan_ng2/harness/h02_446af1+0x41de6) (BuildId: c4f861e67a895e630f66e991a1580b17
#4 0x5587617fc89a in fuzzer::FuzzerDriver(int*, char***, int (*)(unsigned char const*, unsigned long)) (/tmp/ajan_ng2/harness/h02_446af1+0x4789a) (BuildId: c4f861e67a895e
#5 0x558761827056 in main (/tmp/ajan_ng2/harness/h02_446af1+0x72056) (BuildId: c4f861e67a895e630f66e991a1580b175dbb4bba)
#6 0x7f79c7a2a1c9 in __libc_start_call_main csu/../sysdeps/nptl/libc_start_call_main.h:58:16
#7 0x7f79c7a2a28a in __libc_start_main csu/../csu/libc-start.c:360:3
#8 0x5587617f19b4 in _start (/tmp/ajan_ng2/harness/h02_446af1+0x3c9b4) (BuildId: c4f861e67a895e630f66e991a1580b175dbb4bba)
SUMMARY: AddressSanitizer: SEGV /tmp/hedefler/nghttp2/lib/nghttp2_hd.c:2345:17 in nghttp2_hd_inflate_new2
```
