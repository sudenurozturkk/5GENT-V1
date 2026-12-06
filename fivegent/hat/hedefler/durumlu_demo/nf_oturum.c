/*
 * nf_oturum.c — bkz. nf_oturum.h (SENTETİK durumlu demo hedefi).
 *
 * Durum makinesi:
 *   INIT --KAYIT--> KAYITLI --KIMLIK--> KIMLIK_DOGRULANDI
 *        --OTURUM_KUR--> OTURUM_KURULDU --OTURUM_GUNCELLE--> (profil güncellenir)
 *
 * Her mesaj YALNIZCA beklenen durumda kabul edilir; aksi halde reddedilir
 * (durum değişmez). Böylece OTURUM_GUNCELLE'deki zafiyete yalnız doğru
 * önek dizisi geçildikten sonra ulaşılır.
 */
#include "nf_oturum.h"
#include <string.h>

void nf_oturum_baslat(nf_oturum_t *o)
{
    o->durum = DURUM_INIT;
    o->profil_boyu = 0;
    memset(o->profil, 0, sizeof(o->profil));
}

int nf_mesaj_isle(nf_oturum_t *o, uint8_t tip,
                  const uint8_t *govde, size_t govde_boy)
{
    switch (tip) {
    case MSJ_KAYIT:
        if (o->durum != DURUM_INIT) return -1;        /* sıra dışı */
        o->durum = DURUM_KAYITLI;
        return 0;

    case MSJ_KIMLIK:
        if (o->durum != DURUM_KAYITLI) return -1;      /* sıra dışı */
        o->durum = DURUM_KIMLIK_DOGRULANDI;
        return 0;

    case MSJ_OTURUM_KUR:
        if (o->durum != DURUM_KIMLIK_DOGRULANDI) return -1; /* sıra dışı */
        o->durum = DURUM_OTURUM_KURULDU;
        return 0;

    case MSJ_OTURUM_GUNCELLE:
        /* Zafiyetli işleyici: YALNIZ en derin durumda ulaşılır. */
        if (o->durum != DURUM_OTURUM_KURULDU) return -1;   /* sıra dışı */
        {
            size_t n = govde_boy;   /* saldırgan kontrollü uzunluk */
#ifdef NF_YAMALI
            /* Guard: sabit profil tamponunu aşma. */
            if (n > NF_PROFIL_KAP)
                n = NF_PROFIL_KAP;
#endif
            /* YAMASIZ: n, NF_PROFIL_KAP ile KARŞILAŞTIRILMADAN kopyalanır.
             * n > 32 ise o->profil[32] taşar (yığın-taşması YAZMA). */
            memcpy(o->profil, govde, n);
            o->profil_boyu = n;
        }
        return 0;

    default:
        return -1;   /* bilinmeyen mesaj tipi */
    }
}
