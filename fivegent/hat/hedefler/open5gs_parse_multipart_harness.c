/*
 * open5gs_parse_multipart_harness.c
 * 5GENT — GERÇEK hedef için libFuzzer harness TASLAĞI (CVE-2026-116543).
 *
 * DURUM: DERLENMEDİ / BAĞLANMADI. Bu dosya, gerçek Open5GS SBI multipart
 * ayrıştırıcısının nasıl fuzz'lanacağını gösteren somut bir taslaktır; bu gece
 * ogs kitaplıkları ASan ile derlenmediği için koşulmadı. "Çalışıyor" iddiası
 * YOKTUR. Kaynaktan DOĞRULANAN kısımlar aşağıda işaretlidir; DOĞRULANMAYAN
 * kısımlar "TODO (teyit)" ile işaretlidir.
 *
 * ---- Kaynaktan doğrulanan çağrı zinciri (Open5GS HEAD, 15 Kasım 2026) ----
 *   ogs_sbi_parse_request(message, request)        [public, message.h:672]
 *     -> ogs_sbi_parse_header(...)                  [önce başlık ayrıştırılır]
 *     -> parse_content(message, &request->http)     [static, message.c:3222]
 *        -> if content_type == OGS_SBI_CONTENT_MULTIPART_TYPE ("multipart/related")
 *             parse_multipart(message, http)        [static, message.c:3450]  <-- HEDEF
 *   Zafiyet sınıfı: http->content içindeki parçalar data->part[num_of_part]'a
 *   SINIR DENETİMSİZ yazılır (OGS_SBI_MAX_NUM_OF_PART=8). Yama: message.c:3350
 *   "if (data->num_of_part < OGS_SBI_MAX_NUM_OF_PART && ...)". Yamasız sürüm
 *   (1.3.0 .. 2.8.0) 8'den fazla parçada part[] dizisini taşırır.
 *
 * ---- REPRODÜKSİYON İÇİN GEREKENLER (sonraki gözetimli adım) ----
 *   1. Open5GS kaynağını ZAFİYETLİ bir etikete sabitle (ör. tags/v2.7.x, yama
 *      öncesi). HEAD YAMALIDIR; HEAD'de bu harness çökmez (bu bir ÖZELLİK:
 *      yamalı sürümde temiz, yamasızda çöker = regresyon ayracı).
 *   2. ogs-core + ogs-sbi kitaplıklarını ASan ile derle:
 *        meson setup build -Db_sanitize=address -Dbuildtype=debug
 *        ninja -C build
 *      (Open5GS libFuzzer entegrasyonu için -Dfuzzer veya elle link; TODO teyit.)
 *   3. Bu harness'i ogs-core + ogs-sbi .a/.so ile -fsanitize=address,fuzzer
 *      bayraklarıyla bağla.
 *
 * NOT: parse_multipart'a ulaşmak için ogs_sbi_parse_header'ın BAŞARMASI gerekir
 * (geçerli yöntem + URI). Bu yüzden harness, gövdeyi (multipart) fuzz'larken
 * başlığı sabit-geçerli tutar. Alternatif: parse_multipart'ı doğrudan çağıran
 * ince bir test kancası (static'i açmak için #include ".../message.c" veya
 * görünürlük yaması) — daha dar ama kaynağa müdahale gerektirir. TODO: hangi
 * yaklaşımın tercih edileceği gözetimli adımda kararlaştırılacak.
 */

/* Bu başlıklar ogs kaynağından gelir; ASan'lı ogs kitaplıklarıyla derlenir. */
/* #include "ogs-sbi.h"  (TODO: gerçek dahil yolu meson kurulumunda belirlenir) */

#include <stdint.h>
#include <stddef.h>
#include <string.h>

/* --- aşağıdaki imzalar kaynaktan doğrulandı; derleme için ogs başlıkları gerek --- */
#if 0  /* ogs başlıkları takılana dek derleme dışı */

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    if (size < 2) return 0;

    ogs_sbi_message_t message;
    ogs_sbi_request_t *request = ogs_sbi_request_new();   /* message.h:668 */
    if (!request) return 0;

    memset(&message, 0, sizeof(message));

    /* Başlığın ayrıştırılması için asgari-geçerli yöntem/URI (TODO: teyit).
     * parse_multipart'a ancak parse_header başarırsa ulaşılır. */
    request->h.method = (char *)"POST";                   /* TODO: ogs_strdup gerekebilir */
    request->h.uri    = (char *)"/nnrf-nfm/v1/nf-instances";

    /* content_type'ı multipart/related yap: parse_content bu daldan gider. */
    message.http.content_type = (char *)OGS_SBI_CONTENT_MULTIPART_TYPE;

    /* Fuzz'lanan gövde: boundary + parçalar. Yamasız sürümde 8'den fazla
     * parça part[] taşmasını tetikler. */
    request->http.content        = (char *)data;          /* TODO: ogs tamponuna kopya gerekebilir */
    request->http.content_length = size;
    request->http.content_type   = (char *)OGS_SBI_CONTENT_MULTIPART_TYPE;

    (void)ogs_sbi_parse_request(&message, request);        /* <-- HEDEF yol */

    ogs_sbi_message_free(&message);                        /* TODO: doğru temizlik API'si */
    ogs_sbi_request_free(request);
    return 0;
}

#endif /* 0 */
