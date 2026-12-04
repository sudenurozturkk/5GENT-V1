/*
 * nf_harness.c — 5GENT durumlu (stateful) sürücü harness'i (SENTETİK demo).
 *
 * İki kip (derleme bayrağıyla seçilir); ikisi de aynı zafiyetli hedefi
 * (nf_oturum.c) kullanır, FARK yalnız sürücüdedir:
 *
 *   (öntanımlı, DURUMLU)  : fuzz girdisini bir mesaj DİZİSİ olarak çözer ve
 *                           TEK oturuma sırayla besler; durum korunur.
 *                           -> doğru önek dizisi (KAYIT,KIMLIK,OTURUM_KUR)
 *                              üretildiğinde derin duruma ulaşır ve
 *                              OTURUM_GUNCELLE taşmayı tetikler.
 *   -DDURUMSUZ            : fuzz girdisini TEK bir OTURUM_GUNCELLE gövdesi
 *                           sayar ve TAZE bir oturuma besler (durum INIT).
 *                           -> işleyici sıra-dışı reddeder; derin duruma
 *                              ASLA ulaşılmaz -> taşma TETİKLENEMEZ.
 *
 * Bu karşıtlık, durumlu derin yolların neden ayrı bir sürücü gerektirdiğini
 * (durumsuz fuzzing'in bu hata sınıfını kaçırdığını) somut gösterir.
 *
 * Girdi tel biçimi (dizi): tekrar eden kayıtlar [tip:1][uzunluk:2 BE][govde].
 */
#include "nf_oturum.h"
#include <stdint.h>
#include <stddef.h>

int LLVMFuzzerTestOneInput(const uint8_t *veri, size_t boy)
{
    nf_oturum_t o;
    nf_oturum_baslat(&o);

#ifdef DURUMSUZ
    /* Durumsuz sürücü: tüm girdiyi tek bir OTURUM_GUNCELLE gövdesi say.
     * Oturum INIT durumunda olduğu için işleyici reddeder; taşma olmaz. */
    nf_mesaj_isle(&o, MSJ_OTURUM_GUNCELLE, veri, boy);
    return 0;
#else
    /* Durumlu sürücü: girdiyi mesaj dizisi olarak çöz ve sırayla besle. */
    size_t i = 0;
    while (i + 3 <= boy) {
        uint8_t  tip = veri[i];
        size_t   ulen = (size_t)((veri[i + 1] << 8) | veri[i + 2]);
        const uint8_t *govde = veri + i + 3;
        size_t kalan = boy - (i + 3);
        if (ulen > kalan)
            ulen = kalan;              /* telde olmayanı okuma (OOB READ yok) */
        nf_mesaj_isle(&o, tip, govde, ulen);
        i += 3 + ulen;
    }
    return 0;
#endif
}
