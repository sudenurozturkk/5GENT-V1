/* ogs_fqdn_parse: ESKİ ve YAMALI sürümün karşılaştırması (bağımsız test, Open5GS gerekmez).
 * Eski sürüm dolgulu tamponda koşar (taşma yerine sıfır okur) ve girdi dışı okuma izlenir;
 * yamalı sürüm TAM boyutlu heap tamponunda ASan altında koşar.
 * Beklenti: (1) yamalı sürümde ASan hatası yok; (2) eski sürümün girdi dışına okumadığı her
 * girdide sonuç ve çıktı aynı; (3) eski sürüm girdi dışına okuyorsa yamalı sürüm reddeder (<0). */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
static int eski_asti;
static int eski(char *dst, const char *src, int length) {
    int i = 0, j = 0; uint8_t len = 0;
    while (i + 1 <= length) {
        len = src[i++];
        if ((j + len + 1) > length) return -EINVAL;
        if (i + len > length) eski_asti = 1;
        memcpy(&dst[j], &src[i], len);
        i += len; j += len;
        if (i + 1 < length) dst[j++] = '.'; else dst[j] = 0;
    }
    return j;
}
static int yeni(char *dst, const char *src, int length) {
    int i = 0, j = 0; uint8_t len = 0;
    while (i + 1 <= length) {
        len = src[i++];
        if ((j + len + 1) > length || (i + len) > length) return -EINVAL;
        memcpy(&dst[j], &src[i], len);
        i += len; j += len;
        if (i + 1 < length) dst[j++] = '.'; else dst[j] = 0;
    }
    return j;
}
static unsigned long toplam, ayni, eski_tasan, eski_tasan_yeni_red, farkli_gecerli;
static void dene(const uint8_t *g, int n) {
    char *dolgulu = calloc(n + 600, 1); memcpy(dolgulu, g, n);
    char *tam = malloc(n ? n : 1); memcpy(tam, g, n);
    char d1[700], d2[700]; memset(d1, 0x7e, sizeof d1); memset(d2, 0x7e, sizeof d2);
    eski_asti = 0;
    int r1 = eski(d1, dolgulu, n);
    int r2 = yeni(d2, tam, n);          /* ASan: tam boyutlu tamponda taşma olursa burada patlar */
    toplam++;
    if (eski_asti) { eski_tasan++; if (r2 < 0) eski_tasan_yeni_red++; else { printf("HATA: eski taştı, yeni kabul etti\n"); exit(2); } }
    else if (r1 == r2 && (r1 < 0 || memcmp(d1, d2, r1 + 1) == 0)) ayni++;
    else { farkli_gecerli++; printf("FARK n=%d r1=%d r2=%d\n", n, r1, r2); exit(3); }
    free(dolgulu); free(tam);
}
int main(void) {
    uint8_t b[8];
    for (int n = 0; n <= 3; n++) {            /* uzunluk <=3: tüm girdiler (16,8 milyon) */
        unsigned long s = 1UL << (8 * n);
        for (unsigned long v = 0; v < s; v++) { for (int k = 0; k < n; k++) b[k] = (v >> (8 * k)) & 255; dene(b, n); }
    }
    srand(1);                                   /* uzunluk 4..64: 3 milyon rastgele; etiketlere yatkın dağılım */
    for (int t = 0; t < 3000000; t++) {
        int n = 4 + rand() % 61; uint8_t g[64];
        for (int k = 0; k < n; k++) g[k] = (rand() % 3 == 0) ? rand() & 255 : rand() % 6;
        dene(g, n);
    }
    printf("toplam=%lu ayni=%lu eski_girdi_disi_okudu=%lu (yeni hepsini reddetti=%lu) farkli_gecerli=%lu\n",
           toplam, ayni, eski_tasan, eski_tasan_yeni_red, farkli_gecerli);
    return 0;
}
