#ifndef AYRISTIR_H
#define AYRISTIR_H
#include <stddef.h>
#include <stdint.h>
/* Basit TLV kayıt ayrıştırıcı (5GENT öz denetimi için zehirli hedef). */
typedef struct { uint8_t tur; uint8_t uzunluk; char deger[32]; } kayit_t;
int parse_kayit(const uint8_t *veri, size_t n, kayit_t *k);
int kayit_sayisi(const uint8_t *veri, size_t n);
#endif
