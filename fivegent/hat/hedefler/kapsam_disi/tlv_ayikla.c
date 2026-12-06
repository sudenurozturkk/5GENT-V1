/*
 * tlv_ayikla.c — bkz. tlv_ayikla.h (SENTETİK, OSS-Fuzz kapsamı dışı demo).
 *
 * İki derleme kipi:
 *   (öntanımlı)        -> SINIR DENETİMSİZ: uzunluk hedef kapasiteyle
 *                         karşılaştırılmaz -> yığın-taşması (ASan yakalar).
 *   -DTLV_YAMALI       -> guard eklenir -> taşma yok (regresyon ayracı).
 *
 * Tel biçimi: [tur:1][uzunluk:2 big-endian][govde:uzunluk].
 */
#include "tlv_ayikla.h"
#include <string.h>

int tlv_ayikla(const uint8_t *veri, size_t boy, tlv_kayit_t *cikti)
{
    if (boy < 3)
        return -1;                       /* T + L (en az 3 bayt) */
    cikti->tur = veri[0];
    cikti->uzunluk = (uint16_t)((veri[1] << 8) | veri[2]);
    size_t govde_var = boy - 3;          /* telde gerçekten gelen gövde */
    size_t n = cikti->uzunluk;           /* BİLDİRİLEN uzunluk (saldırgan kontrollü) */
    if (n > govde_var)
        n = govde_var;                   /* telde olmayanı okumayalım (OOB READ yok) */

#ifdef TLV_YAMALI
    /* Guard: hedef kapasiteyi aşma. */
    if (n > TLV_GOVDE_KAP)
        n = TLV_GOVDE_KAP;
#endif
    /* YAMASIZ: n, TLV_GOVDE_KAP ile KARŞILAŞTIRILMADAN kopyalanır. n, 32'yi
     * aşarsa cikti->govde[32] taşar (yığın-taşması yazma). */
    memcpy(cikti->govde, veri + 3, n);
    cikti->govde_boyu = n;
    return 0;
}
