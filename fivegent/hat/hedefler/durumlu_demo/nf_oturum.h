/*
 * nf_oturum.h — SENTETİK durumlu (stateful) NF-benzeri oturum makinesi.
 *
 * AMAÇ: 5GENT'ın "durumlu derin yollar" tezinin MEKANİĞİNİ izole ve
 * tekrar-üretilebilir biçimde göstermek. Bu Open5GS kodu DEĞİLDİR; gerçek
 * bir 5G NF'sinin kontrol düzlemi oturum akışını (kayıt -> kimlik doğrulama
 * -> oturum kurma -> oturum güncelleme) ÇOK sadeleştirilmiş biçimde taklit
 * eder. "Yeni açık" iddiası YOKTUR.
 *
 * ÖNEMLİ (stateful tezi): bellek hatası YALNIZCA en derin durumda
 * (OTURUM_KURULDU) ulaşılabilir OTURUM_GUNCELLE işleyicisindedir. Tek bir
 * rastgele mesaj (durumsuz fuzzing) bu duruma ULAŞAMAZ — önce doğru SIRADA
 * KAYIT -> KIMLIK -> OTURUM_KUR mesajları geçilmelidir. Bu yüzden hatayı
 * tetiklemek için bir mesaj DİZİSİ gerekir; durumlu sürücünün değeri budur.
 *
 * İki derleme kipi:
 *   (öntanımlı)   -> OTURUM_GUNCELLE gövdeyi sınır denetimsiz kopyalar -> taşma.
 *   -DNF_YAMALI   -> guard eklenir -> taşma yok (regresyon ayracı).
 */
#ifndef NF_OTURUM_H
#define NF_OTURUM_H

#include <stdint.h>
#include <stddef.h>

/* Oturum durumları (kontrol düzlemi akışı). */
typedef enum {
    DURUM_INIT = 0,          /* başlangıç; hiçbir mesaj işlenmedi */
    DURUM_KAYITLI,           /* KAYIT alındı */
    DURUM_KIMLIK_DOGRULANDI, /* KIMLIK alındı */
    DURUM_OTURUM_KURULDU     /* OTURUM_KUR alındı; derin durum */
} nf_durum_t;

/* Mesaj tipleri (tel biçimi: [tip:1][uzunluk:2 BE][govde:uzunluk]). */
enum {
    MSJ_KAYIT          = 0x01,
    MSJ_KIMLIK         = 0x02,
    MSJ_OTURUM_KUR     = 0x03,
    MSJ_OTURUM_GUNCELLE= 0x04   /* zafiyetli işleyici (yalnız derin durumda) */
};

#define NF_PROFIL_KAP 32   /* OTURUM_GUNCELLE'nin yazdığı sabit tampon boyu */

typedef struct {
    nf_durum_t durum;
    char       profil[NF_PROFIL_KAP]; /* güncellenen oturum profili (sabit) */
    size_t     profil_boyu;
} nf_oturum_t;

/* Oturumu başlat (INIT). */
void nf_oturum_baslat(nf_oturum_t *o);

/* Tek bir mesajı işler. Durum geçişlerini uygular; sıra dışı mesajları
 * sessizce reddeder (durum değişmez). 0 = işlendi/kabul, -1 = reddedildi. */
int nf_mesaj_isle(nf_oturum_t *o, uint8_t tip, const uint8_t *govde, size_t govde_boy);

#endif /* NF_OTURUM_H */
