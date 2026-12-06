#!/usr/bin/env python3
"""
durum_dizileyici.py — 5GENT durumlu (stateful) sürücünün durum modeli.

Bu modül, durumlu fuzzing'in "ulaşma dizisi" (reaching sequence) mantığını
HEDEFTEN BAĞIMSIZ biçimde kodlar: bir protokol durum makinesi verildiğinde,
derin bir duruma ulaşmak için gereken mesaj önekini üretir ve bunu tel
biçiminde tohuma (seed) çevirir.

Burada SENTETİK nf_oturum makinesi (kayıt->kimlik->oturum->güncelleme)
kullanılır. Gerçek kampanyada (canlı NF + UERANSIM) bu model aynı kalır;
yalnız mesaj kodlayıcılar gerçek NAS/PFCP kodlayıcılarıyla, geçişler gerçek
3GPP durum makinesiyle değiştirilir. Yani bu, gerçek kampanyanın
TEKRAR KULLANILABİLİR durum-modeli parçasıdır (plan §3 [1]/[3]).

Tel biçimi: tekrar eden kayıtlar [tip:1][uzunluk:2 big-endian][govde].
"""
from collections import deque

# Mesaj tipleri (nf_oturum.h ile birebir).
MSJ_KAYIT = 0x01
MSJ_KIMLIK = 0x02
MSJ_OTURUM_KUR = 0x03
MSJ_OTURUM_GUNCELLE = 0x04

# Durumlar.
DURUM_INIT = "INIT"
DURUM_KAYITLI = "KAYITLI"
DURUM_KIMLIK = "KIMLIK_DOGRULANDI"
DURUM_OTURUM = "OTURUM_KURULDU"

# Geçiş tablosu: (durum, mesaj_tipi) -> yeni_durum.
# Tabloda olmayan (durum, tip) çiftleri reddedilir (durum değişmez).
GECISLER = {
    (DURUM_INIT, MSJ_KAYIT): DURUM_KAYITLI,
    (DURUM_KAYITLI, MSJ_KIMLIK): DURUM_KIMLIK,
    (DURUM_KIMLIK, MSJ_OTURUM_KUR): DURUM_OTURUM,
}

NF_PROFIL_KAP = 32  # nf_oturum.h ile birebir; aşınca taşma beklenir.


def erisim_dizisi(hedef_durum, baslangic=DURUM_INIT):
    """BFS ile `hedef_durum`a ulaştıran en kısa mesaj-tipi önekini bulur.

    Döndürür: mesaj tiplerinin listesi (ör. [KAYIT, KIMLIK, OTURUM_KUR]).
    Ulaşılamazsa None.
    """
    if hedef_durum == baslangic:
        return []
    # (durum) -> ona ulaştıran (önceki_durum, mesaj) — yol geri-izi için.
    geri = {baslangic: None}
    kuyruk = deque([baslangic])
    while kuyruk:
        d = kuyruk.popleft()
        for (durum, tip), yeni in GECISLER.items():
            if durum != d or yeni in geri:
                continue
            geri[yeni] = (d, tip)
            if yeni == hedef_durum:
                # Yolu geri izle.
                yol = []
                cur = yeni
                while geri[cur] is not None:
                    onceki, tip2 = geri[cur]
                    yol.append(tip2)
                    cur = onceki
                return list(reversed(yol))
            kuyruk.append(yeni)
    return None


def tel_kodla(mesajlar):
    """mesajlar: (tip, govde_bytes) ikililerinin listesi.
    Her mesajı [tip:1][uzunluk:2 BE][govde] olarak kodlar ve birleştirir.
    uzunluk alanı govde'nin gerçek uzunluğudur (0..65535).
    """
    cikti = bytearray()
    for tip, govde in mesajlar:
        if govde is None:
            govde = b""
        n = len(govde)
        if n > 0xFFFF:
            raise ValueError("govde 65535 baytı aşıyor")
        cikti.append(tip & 0xFF)
        cikti.append((n >> 8) & 0xFF)
        cikti.append(n & 0xFF)
        cikti.extend(govde)
    return bytes(cikti)


def tohum_uret(guncelleme_boyu=NF_PROFIL_KAP * 2, dolgu=b"A"):
    """OTURUM_KURULDU'ya ulaşıp OTURUM_GUNCELLE ile `guncelleme_boyu` baytlık
    bir gövde gönderen tel-biçimli bir tohum (bytes) üretir.

    guncelleme_boyu > NF_PROFIL_KAP (32) ise YAMASIZ hedefte taşma beklenir;
    <= 32 ise taşma beklenmez (sınır doğrulaması için de kullanılır).
    """
    onek = erisim_dizisi(DURUM_OTURUM)
    if onek is None:
        raise RuntimeError("OTURUM_KURULDU'ya ulaşılamıyor (geçiş tablosu bozuk)")
    mesajlar = [(tip, b"") for tip in onek]
    mesajlar.append((MSJ_OTURUM_GUNCELLE, (dolgu * guncelleme_boyu)[:guncelleme_boyu]))
    return tel_kodla(mesajlar)


def tel_coz(tohum):
    """Tel biçimli tohumu kayıtlara çözer (harness ile birebir kesme kuralı).

    Döndürür: (tip, govde_bytes) ikililerinin listesi. Eksik/yarım son kayıt
    atlanır; gövde telde yoksa kalan kadar kısaltılır (OOB READ yok).
    """
    kayitlar = []
    i = 0
    while i + 3 <= len(tohum):
        tip = tohum[i]
        ulen = (tohum[i + 1] << 8) | tohum[i + 2]
        kalan = len(tohum) - (i + 3)
        if ulen > kalan:
            ulen = kalan
        govde = bytes(tohum[i + 3:i + 3 + ulen])
        kayitlar.append((tip, govde))
        i += 3 + ulen
    return kayitlar


def durum_farkindalikli_mutasyon(tohum, rng, max_boy=128):
    """Durum-farkındalıklı (AFLNet-benzeri) mutasyon.

    Mesaj TİPİ dizisini (durum-geçiş iskeletini) KORUR; yalnız zafiyetli
    OTURUM_GUNCELLE kaydının GÖVDESİNİ (uzunluk + içerik) değiştirir. Böylece
    ulaşma dizisi bozulmaz: mutant HER ZAMAN derin duruma varır, mutasyon
    yalnız sınır-aşımı tetikleyen alanı araştırır.

    Bu, "durumsuz baytı-gürültüsü prefiks'i bozar, derin duruma ulaşamaz"
    sorununun (CoreCrisis/AFLNet içgörüsü) 5GENT'taki somut uygulamasıdır.
    """
    kayitlar = tel_coz(tohum)
    yeni = []
    for tip, govde in kayitlar:
        if tip == MSJ_OTURUM_GUNCELLE:
            n = rng.randint(0, max_boy)             # sınır etrafında uzunluk
            govde = bytes(rng.randrange(256) for _ in range(n))
        yeni.append((tip, govde))                   # prefiks tipleri korunur
    return tel_kodla(yeni)


def naif_mutasyon(tohum, rng):
    """Durum-FARKINDASIZ (naif) bayt-düzeyi mutasyon.

    Telin herhangi bir yerinde bit-çevirme / bayt ekleme / bayt silme yapar;
    tip ve uzunluk alanlarını da bozabilir. Bu yüzden ulaşma dizisi (prefiks)
    sıkça bozulur ve mutant derin duruma ulaşamaz — karşılaştırma tabanı.
    """
    b = bytearray(tohum)
    if not b:
        b = bytearray(b"\x00")
    for _ in range(rng.randint(1, 4)):
        op = rng.randrange(3)
        if op == 0:                                 # bit-çevirme
            k = rng.randrange(len(b))
            b[k] ^= (1 << rng.randrange(8))
        elif op == 1:                               # bayt ekleme
            b.insert(rng.randrange(len(b) + 1), rng.randrange(256))
        else:                                       # bayt silme
            if len(b) > 1:
                del b[rng.randrange(len(b))]
    return bytes(b)


def rastgele_tohum(rng, max_uzunluk=160):
    """Durum-modelsiz (kör) rastgele tohum: 0..max_uzunluk rastgele bayt.

    Hiçbir protokol/durum bilgisi kullanmaz — kapsam-kör fuzzing'in başlangıç
    tabanını temsil eder. Doğru TLV önek dizisini (KAYIT,KIMLIK,OTURUM_KUR)
    rastgele üretmek neredeyse imkânsız olduğundan derin duruma ~hiç ulaşmaz.
    """
    n = rng.randint(0, max_uzunluk)
    return bytes(rng.randrange(256) for _ in range(n))


def mutasyon_kampanyasi(temel_tohum, n=200, tohumla=0, max_boy=128):
    """Durum-farkındalıklı vs naif mutasyonu saf-Python simülasyonla kıyaslar.

    `temel_tohum`dan n adet her türden mutant üretir, her birini `dizi_simule`
    ile çözüp derin duruma ulaşma ve taşma-koşulu oranlarını sayar. Deterministik
    (aynı `tohumla` -> aynı sonuç). C/ASan gerektirmez.

    Döndürür: {"farkindalikli": {...}, "naif": {...}} — her biri
    {"derin", "tasma", "toplam"} sayaçlarıyla.
    """
    import random as _r
    rng = _r.Random(tohumla)

    def _say(uretici):
        derin = tasma = 0
        for _ in range(n):
            sim = dizi_simule(uretici(rng))
            derin += 1 if sim["ulasti_derin"] else 0
            tasma += 1 if sim["tasma_kosulu"] else 0
        return {"derin": derin, "tasma": tasma, "toplam": n}

    # Sıra sabit tutulur (determinizm): farkındalıklı -> naif -> kör-rastgele.
    fark = _say(lambda r: durum_farkindalikli_mutasyon(temel_tohum, r, max_boy))
    naif = _say(lambda r: naif_mutasyon(temel_tohum, r))
    kor = _say(lambda r: rastgele_tohum(r))
    return {"farkindalikli": fark, "naif": naif, "kor": kor}


def dizi_simule(tohum):
    """Tohumu (tel biçimi) saf-Python olarak çözüp durum makinesini simüle eder.
    Donanım/C olmadan, ulaşma dizisinin gerçekten derin duruma vardığını ve
    taşma koşulunun (guncelleme_boyu > KAP) oluştuğunu DOĞRULAR.

    Döndürür: {"son_durum", "ulasti_derin", "tasma_kosulu", "islenen", "reddedilen"}
    """
    durum = DURUM_INIT
    islenen = 0
    reddedilen = 0
    tasma = False
    # Çözme tek yerde: tel_coz (C harness kesme kuralıyla parite testli).
    for tip, govde in tel_coz(tohum):
        govde_boy = len(govde)
        # Durumsuz güncelleme işleyicisi (nf_oturum.c mantığıyla aynı).
        if tip == MSJ_OTURUM_GUNCELLE:
            if durum == DURUM_OTURUM:
                islenen += 1
                if govde_boy > NF_PROFIL_KAP:
                    tasma = True
            else:
                reddedilen += 1
        else:
            yeni = GECISLER.get((durum, tip))
            if yeni is not None:
                durum = yeni
                islenen += 1
            else:
                reddedilen += 1
    return {
        "son_durum": durum,
        "ulasti_derin": durum == DURUM_OTURUM,
        "tasma_kosulu": tasma,
        "islenen": islenen,
        "reddedilen": reddedilen,
    }


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "kampanya":
        # Durum-farkındalıklı vs naif mutasyon kıyası (saf Python).
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 200
        temel = tohum_uret(guncelleme_boyu=NF_PROFIL_KAP * 2)
        sonuc = mutasyon_kampanyasi(temel, n=n, tohumla=0)
        print("Durum-farkindalikli vs naif vs kor-rastgele mutasyon "
              "(n=%d, temel %d bayt, saf-Python simulasyon)" % (n, len(temel)))
        for ad, s in (("farkindalikli", sonuc["farkindalikli"]),
                      ("naif         ", sonuc["naif"]),
                      ("kor-rastgele ", sonuc["kor"])):
            print("  %s: derin=%d/%d (%.0f%%)  tasma=%d/%d (%.0f%%)" % (
                ad, s["derin"], n, 100.0 * s["derin"] / n,
                s["tasma"], n, 100.0 * s["tasma"] / n))
        sys.exit(0)
    boy = int(sys.argv[1]) if len(sys.argv) > 1 else NF_PROFIL_KAP * 2
    cikti_yolu = sys.argv[2] if len(sys.argv) > 2 else None
    tohum = tohum_uret(guncelleme_boyu=boy)
    if cikti_yolu:
        with open(cikti_yolu, "wb") as f:
            f.write(tohum)
        sim = dizi_simule(tohum)
        print("tohum yazildi: %s (%d bayt)" % (cikti_yolu, len(tohum)))
        print("onek dizisi: %s" % erisim_dizisi(DURUM_OTURUM))
        print("simulasyon: %s" % sim)
    else:
        sys.stdout.buffer.write(tohum)
