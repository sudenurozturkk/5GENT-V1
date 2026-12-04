#include "ctx_hedef.h"
#include <string.h>
void ctx_olustur(ctx_t *c) { memset(c, 0, sizeof *c); c->kapasite = 16; }
int ctx_ayristir(ctx_t *c, const uint8_t *buf, size_t len, int bayrak) {
    if (!c || !buf || len < 2 || (bayrak != 0 && bayrak != 1)) return -1;
    c->bayrak = bayrak;
    size_t n = buf[0];                 /* uzunluk alanı */
    if (buf[1] != 0xA5) return -1;     /* sihirli bayt */
#ifndef FIVEGENT_YAMALI
    if (n > len - 2) n = len - 2;      /* girdiye göre sınırla; slot'a göre DEĞİL */
#else
    if (n > len - 2) n = len - 2;
    if (n > (size_t)c->kapasite) n = (size_t)c->kapasite;
#endif
    memcpy(c->slot, buf + 2, n);       /* n > 16 olabilir -> taşma */
    return (int)n;
}
