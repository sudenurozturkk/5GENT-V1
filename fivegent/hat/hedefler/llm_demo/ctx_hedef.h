#ifndef CTX_HEDEF_H
#define CTX_HEDEF_H
/* SENTETİK hedef (Open5GS kodu DEĞİL): bağlam nesnesi + çok argümanlı imza.
 * Şablonların karşılamadığı, model gerektiren şekil. Kasıtlı hata sınıfı:
 * başlıktaki uzunluk alanına güvenip sınır denetimsiz kopya (CWE-787). */
#include <stddef.h>
#include <stdint.h>

typedef struct ctx_s {
    uint8_t slot[16];
    int     kapasite;   /* ctx_olustur 16 yapar */
    int     bayrak;
} ctx_t;

void ctx_olustur(ctx_t *c);
/* Dönüş: kopyalanan bayt sayısı, hata için -1. bayrak 0 veya 1 olmalı. */
int ctx_ayristir(ctx_t *c, const uint8_t *buf, size_t len, int bayrak);
#endif
