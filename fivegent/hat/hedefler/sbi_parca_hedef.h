#ifndef SBI_PARCA_HEDEF_H
#define SBI_PARCA_HEDEF_H
/*
 * SENTETİK hedef başlığı — 5GENT hattı için.
 * Open5GS kodu DEĞİLDİR (bkz. sbi_parca_hedef.c baş yorumu).
 */
#include <stddef.h>
#include <stdint.h>

/* Fuzz giriş fonksiyonu: ham baytları "multipart benzeri" girdi sayar.
 * Dönüş: ayrıştırılan parça sayısı, ya da hata için -1. */
int sbi_parca_ayristir(const uint8_t *data, size_t size);

#endif /* SBI_PARCA_HEDEF_H */
