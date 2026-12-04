/*
 * ogs_shim.h — 5GENT asgari ogs-core uyumluluk katmanı
 * ------------------------------------------------------------------
 * AMAÇ: Open5GS'in gerçek, DEĞİŞTİRİLMEMİŞ multipart ayrıştırıcısını
 * (lib/sbi/contrib/multipart_parser.c) ve gerçek SBI multipart geri
 * çağrımlarını (message.c), koca ogs-core + ogs-sbi bağımlılık zincirini
 * derlemeden izole bir libFuzzer/ASan hedefi olarak derleyebilmek için,
 * bu dosyaların ihtiyaç duyduğu AVUÇ DOLUSU ogs sembolünü standart C'ye
 * eşler.
 *
 * DÜRÜSTLÜK NOTU: Bu bir "yeniden-yazım" DEĞİLDİR; ayrıştırıcı ve geri
 * çağrımlar Open5GS kaynağından bire bir alınmıştır (bkz. README.md,
 * commit hash'leri). Burada eşlenen semboller yalnızca altyapıdır
 * (bellek ayırma, string-switch makroları, loglama no-op). Zafiyete dair
 * mantık (sabit part[8] dizisine SINIR DENETİMSİZ indeks) shim'de DEĞİL,
 * Open5GS geri çağrımlarındadır.
 *
 * SWITCH/CASE/DEFAULT/END makroları Open5GS lib/core/ogs-macros.h'ten
 * bire bir kopyalanmıştır (strcmp tabanlı string-switch). Sabit değerler
 * (OGS_SBI_MAX_NUM_OF_PART=8, içerik tipi stringleri) Open5GS
 * message.h'ten alınmıştır.
 */
#ifndef FIVEGENT_OGS_SHIM_H
#define FIVEGENT_OGS_SHIM_H

#define _GNU_SOURCE
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>

/* ---- bellek ayırma: ogs_* -> libc (ASan bu yüzden gerçek hataları yakalar) */
#define ogs_malloc(n)        malloc(n)
#define ogs_calloc(n, sz)    calloc((n), (sz))
#define ogs_realloc(p, n)    realloc((p), (n))
#define ogs_free(p)          free(p)
#define ogs_strndup(s, n)    strndup((s), (n))

/* ---- iddia/log: gerçek ogs davranışına yakın (ogs_assert başarısızsa durur) */
#define ogs_assert(expr)          do { if (!(expr)) abort(); } while (0)
#define ogs_assert_if_reached()   abort()
#define ogs_expect(expr)          (expr)
/* loglama hat testinde gürültü; no-op (gerçek kodda yan etkisiz) */
#define ogs_error(...)            ((void)0)
#define ogs_fatal(...)            ((void)0)
#define ogs_warn(...)             ((void)0)
#define ogs_debug(...)            ((void)0)
#define ogs_log_hexdump(...)      ((void)0)
#define OGS_LOG_ERROR             3
#define OGS_LOG_FATAL             1

/* ---- fallthrough (ayrıştırıcıda kullanılır) */
#define OGS_GNUC_FALLTHROUGH      /* boş: GCC/Clang fallthrough yorumu yeter */

/* ---- dönüş kodları */
#define OGS_OK      0
#define OGS_ERROR   (-1)

/* ---- boyut sabitleri (ogs-macros.h'ten) */
#define OGS_MAX_SDU_LEN   32768
#define OGS_HUGE_LEN      8192

/* ---- SBI multipart sabitleri (message.h'ten, bire bir) */
#define OGS_SBI_MAX_NUM_OF_PART       8
#define OGS_SBI_CONTENT_TYPE          "Content-Type"
#define OGS_SBI_CONTENT_ID            "Content-Id"
#define OGS_SBI_APPLICATION_TYPE      "application"
#define OGS_SBI_CONTENT_JSON_TYPE     "application/json"
#define OGS_SBI_CONTENT_5GNAS_TYPE    "application/vnd.3gpp.5gnas"
#define OGS_SBI_CONTENT_NGAP_TYPE     "application/vnd.3gpp.ngap"
#define OGS_SBI_CONTENT_MULTIPART_TYPE "multipart/related"

/* ---- string-switch makroları (ogs-macros.h:191-202, bire bir) */
#define SWITCH(X)    {char *__switch_p__,  __switch_next__; \
                      for (__switch_p__ = \
                              X ? (char *)X : (char *)"OGS_SWITCH_NULL", \
                              __switch_next__ = 1; \
                          __switch_p__; \
                          __switch_p__ = 0, __switch_next__ = 1) { {
#define CASE(X)            } if (!__switch_next__ || \
                                 (__switch_next__ = \
                                     strcmp(__switch_p__, X)) == 0) {
#define DEFAULT            } {
#define END          }}}

#ifndef strndup
/* strndup glibc'de _GNU_SOURCE ile var; emniyet için prototip */
extern char *strndup(const char *s, size_t n);
#endif

#endif /* FIVEGENT_OGS_SHIM_H */
