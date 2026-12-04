/*
 * sbi_parca_hedef.c — SENTETİK hedef (5GENT hat iskeleti için).
 *
 * BU OPEN5GS KODU DEĞİLDİR. Gerçek NF koduyla tek bir ortak satırı yoktur.
 * Yalnızca CVE-2026-116543'ün (Open5GS SBI `parse_multipart` heap OOB write)
 * hata SINIFINI modeller: SABİT BOYUTLU bir dizin dizisine (`part[8]`) SINIR
 * DENETİMİ OLMADAN artan indeksle yazmak.
 *
 * Gerçek koddaki karşılığı (kaynaktan doğrulandı, 15 Kasım 2026 HEAD):
 *   lib/sbi/message.c  on_header_value()/on_part_data() -> data->part[data->num_of_part]
 *   lib/sbi/message.h  #define OGS_SBI_MAX_NUM_OF_PART 8;  ogs_sbi_part_t part[8];
 *   YAMA (düzeltme):   message.c:3350  if (data->num_of_part < OGS_SBI_MAX_NUM_OF_PART && ...)
 * Ayrıntı: fivegent/CVE-2026-116543-KAYNAK-ANALIZ.md
 *
 * Amaç: hattın [2]->[3]->[4]->[5] bileşenlerini, gerçek CVE ile AYNI hata
 * sınıfında, izole ve tekrar üretilebilir bir hedefte uçtan uca koşturmak.
 * "Yeni açık" iddiası yoktur; bu bilinen bir sınıfın sentetik örneğidir.
 *
 * Derleme seçeneği:
 *   (öntanımlı)       zafiyetli sürüm  -> sınır denetimi YOK
 *   -DFIVEGENT_YAMALI   yamalı sürüm     -> num < MAX guard (gerçek yamayı taklit eder)
 */
#include <stdlib.h>
#include <string.h>
#include "sbi_parca_hedef.h"

#define MAX_PART 8   /* OGS_SBI_MAX_NUM_OF_PART */

typedef struct {
    char   *content;
    size_t  len;
} parca_t;

int sbi_parca_ayristir(const uint8_t *data, size_t size)
{
    if (size < 2)
        return -1;

    /* part dizisini öbekte (heap) ayır: sınır dışı yazım heap-buffer-overflow
     * olarak görünür (gerçek CVE'nin "heap OOB write" etiketiyle örtüşür). */
    parca_t *part = (parca_t *)calloc(MAX_PART, sizeof(parca_t));
    if (!part)
        return -1;

    int    num   = 0;
    size_t start = 0;

    /* '|' (0x7C) baytı bir parça sınırı sayılır. Her sınırda yeni parça
     * eklenir. Gerçek kodda bu, her multipart bölümünde num_of_part++'tır. */
    for (size_t i = 0; i < size; i++) {
        if (data[i] == '|') {
            size_t plen = i - start;
            char  *c    = (char *)malloc(plen + 1);
            if (c) {
                memcpy(c, data + start, plen);
                c[plen] = '\0';
            }

#ifdef FIVEGENT_YAMALI
            /* YAMALI SÜRÜM: gerçek düzeltmeyi taklit eder (message.c:3350). */
            if (num < MAX_PART) {
                part[num].content = c;
                part[num].len     = plen;
                num++;
            } else {
                free(c);   /* fazla parça sessizce elenir; taşma yok */
            }
#else
            /* ZAFİYETLİ SÜRÜM: sınır denetimi YOK.
             * num == MAX_PART olduğunda part[MAX_PART] -> heap OOB WRITE. */
            part[num].content = c;   /* <-- CVE-2026-116543 sınıfı: OOB write */
            part[num].len     = plen;
            num++;
#endif
            start = i + 1;
        }
    }

    /* Temizlik yalnızca geçerli slotlar için (OOB sonrası davranış tanımsız;
     * ASan zaten ilk taşma yazımında durur, buraya ulaşılmaz). */
    for (int j = 0; j < num && j < MAX_PART; j++)
        free(part[j].content);
    free(part);

    return num;
}
