/*
 * tlv_parser.c — SENTETİK (yapay) örnek ayrıştırıcı.
 *
 * AMAÇ: 5GENT fuzzing hattının mekaniğini (derle → fuzz → ASan çökme →
 * küçült → sınıflandır) sandbox'ta uçtan uca doğrulamak. Bu dosya Open5GS
 * KODU DEĞİLDİR ve gerçek bir CVE'nin yeniden-üretimi DEĞİLDİR. Kendi
 * yazdığımız ~20 satırlık yapay bir ayrıştırıcıdır.
 *
 * NEDEN BU ÖRNEK: Hedeflenen gerçek açıkların (CVE-2021-41794 PFCP yığın
 * taşması; CVE-2026-116543 SBI multipart yığın taşması) ortak sınıfı
 * "uzunluk alanına güvenip sınır denetimi yapmamak"tır. Aşağıdaki parse_tlv
 * tam da bu sınıfı taklit eder: [tip][uzunluk][değer] biçiminde uzunluk
 * baytına güvenip sabit 16 baytlık yığın tamponuna kopyalar. Gerçek NF
 * koduyla hiçbir ortak satırı yoktur; yalnızca hata SINIFINI örnekler.
 */
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>

/* Dönüş: 0 = tamam, -1 = biçim hatası. */
int parse_tlv(const uint8_t *data, size_t size) {
    if (size < 2) return -1;            /* en az [tip][uzunluk] */
    uint8_t type = data[0];
    uint8_t length = data[1];           /* saldırganın kontrolündeki uzunluk alanı */
    const uint8_t *value = data + 2;

    /* Yapay açık: uzunluk alanına güvenilir, value'nun gerçekte o kadar
     * bayt içerip içermediği ve 16 baytlık tampona sığıp sığmadığı
     * DENETLENMEZ. length > 16 olunca heap-buffer-overflow (WRITE). */
    uint8_t *buf = (uint8_t *)malloc(16);
    if (!buf) return -1;
    memcpy(buf, value, length);         /* <-- ASan burada OOB WRITE yakalar */

    int result = (type == 0x01) ? buf[0] : 0;
    free(buf);
    return result;
}
