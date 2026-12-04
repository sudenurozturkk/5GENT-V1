/*
 * tlv_ayikla.h — 5GENT [2] ajanı için OSS-Fuzz KAPSAMI DIŞI demo hedefi.
 *
 * DÜRÜST SINIR: bu SENTETİK bir hedeftir (gerçek Open5GS kodu DEĞİL). Amacı
 * tek bir şeyi göstermek: [2] harness-üreten ajanın, "doğrudan"
 * (const uint8_t*, size_t) OLMAYAN — yani bir çıktı yapısına yazan —
 * gerçekçi bir imza için harness'i OTOMATİK üretebilmesi. Open5GS'in kendi
 * ayrıştırıcıları (pfcp/nas-5gs/gtp/ngap/s1ap/sbi) tests/fuzzing'de zaten
 * harness'lidir; 5GENT'ın özgün değeri bu kapsamın DIŞIDIR (bkz. DURUM.md
 * gece 4 bulgusu, plan §6). Bu hedef o "dışı" asgari ve güvenli biçimde
 * örnekler: in-tree harness'i OLMAYAN, çıktı-argümanlı bir imza.
 *
 * Modellenen hata sınıfı: uzunluk-önekli bir kayıt (TLV benzeri) sabit boyutlu
 * bir çıktı tamponuna, bildirilen uzunluk hedef kapasiteyle KARŞILAŞTIRILMADAN
 * kopyalanır -> sınır-denetimsiz yazma. 5G çekirdek IE ayrıştırıcılarında sık
 * görülen desenin soyutlanmış hali. "Yeni açık" iddiası YOKTUR.
 */
#ifndef FIVEGENT_TLV_AYIKLA_H
#define FIVEGENT_TLV_AYIKLA_H

#include <stdint.h>
#include <stddef.h>

#define TLV_GOVDE_KAP 32   /* çıktı gövdesinin sabit kapasitesi */

typedef struct {
    uint8_t  tur;                 /* T */
    uint16_t uzunluk;             /* L (telde bildirilen) */
    uint8_t  govde[TLV_GOVDE_KAP];/* V (sabit kapasite) */
    size_t   govde_boyu;          /* yazılan gerçek bayt sayısı */
} tlv_kayit_t;

/* veri/boy: telden gelen ham TLV; cikti: çağıranın yığın yapısı.
 * Döndürür: 0 başarı, <0 biçim hatası. */
int tlv_ayikla(const uint8_t *veri, size_t boy, tlv_kayit_t *cikti);

#endif
