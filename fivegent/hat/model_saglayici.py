#!/usr/bin/env python3
"""
model_saglayici.py — 5GENT hattındaki LLM yuvaları için MODEL-BAĞIMSIZ sağlayıcı
soyutlaması (plan §6 / Sabah Özeti §6 adım 4).

NEDEN: [2] harness üreten ajan ve [5] doğrulayıcı, tanınmayan/karmaşık imzalar ve
derin bağlam değerlendirmesi için kod-yetenekli bir modele ihtiyaç duyar. Önceki
turlarda bu "LLM yuvası" yalnız bir YORUM satırıydı (dürüst sınır). Bu modül o
yuvayı GERÇEK bir takılabilir arayüze çevirir — hangi modelin kullanıldığından
bağımsız (vendor kilidi yok; proje kuralı: abartısız, model-bağımsız tasarım).

DÜRÜST SINIR:
- Öntanımlı sağlayıcı `DeterministikSaglayici`'dir: AĞA ÇIKMAZ, model TAKLİT ETMEZ.
  Tanınmayan imza için harness UYDURMAZ; `ModelGerekli` yükseltir. Yani öntanımlı
  davranış, bu modülden ÖNCEki davranışla birebir aynıdır (geriye-uyumlu).
- `HariciHttpSaglayici` yalnızca ortam değişkeni ile AÇIKÇA yapılandırıldığında
  seçilir; yapılandırılmadıkça örneklenmez ve HİÇBİR çağrı yapmaz. Gerçek bir
  kod-yetenekli modele (herhangi bir sohbet-tamamlama uçlu HTTP servisi) bağlanır.
  Bu otonom/gözetimsiz turda ortam ayarlı DEĞİLDİR → ağ çağrısı olmaz.
- `SahteSaglayici` yalnız testler içindir (enjekte edilen sahte model); seam'in
  çalıştığını ağ olmadan kanıtlar.

Seçim: `saglayici_sec()` ortamdan (`FIVEGENT_MODEL`) sağlayıcıyı seçer; öntanımlı
deterministik. Kod yerleri sağlayıcıyı parametreyle enjekte edebilir (test + üretim).
"""
import os, re
import sys as _sys_u
_sys_u.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "guvenlik"))
from yalitim import uc_dogrula  # noqa: E402


class ModelGerekli(Exception):
    """Deterministik sağlayıcının karşılayamadığı, gerçek bir kod-yetenekli model
    gerektiren istek (ör. tanınmayan imza). Çağıran eski davranışı (atla/NotImplemented)
    korur; gerçek/sahte sağlayıcı ise isteği karşılar."""


class ModelSaglayici:
    """Soyut arayüz. Somut sağlayıcılar aşağıdaki iki yuvayı doldurur."""
    ad = "soyut"

    def harness_uret(self, cozum: dict, hedef_baslik: str) -> str:
        """[2] LLM YUVASI: tanınmayan/karmaşık imza için libFuzzer harness
        kaynağı döndürür. Karşılanamıyorsa `ModelGerekli` yükseltir."""
        raise ModelGerekli("harness_uret: soyut saglayici")

    def dogrulama_notu(self, bulgu: dict) -> dict | None:
        """[5] LLM YUVASI: yapısal puanlamanın ÜSTÜNE bağlam notu döndürür
        (erişilebilirlik, ihlal edilen kısıt vb.). Model yoksa None."""
        return None


class DeterministikSaglayici(ModelSaglayici):
    """Öntanımlı. Ağa çıkmaz, model taklit etmez. Tanınmayan imzayı KARŞILAMAZ
    (dürüstçe `ModelGerekli` yükseltir); bağlam notu üretmez. Böylece hattın
    öntanımlı davranışı değişmez."""
    ad = "deterministik"

    def harness_uret(self, cozum, hedef_baslik):
        raise ModelGerekli(
            "deterministik saglayici karmasik imzayi saramaz "
            "(kod-yetenekli model gerekli): " + str(cozum.get("imza")))

    def dogrulama_notu(self, bulgu):
        return None


class SahteSaglayici(ModelSaglayici):
    """Yalnız TEST için: enjekte edilen sahte model. Ağ yok. Seam'in (parametre
    geçişi + çağrı) çalıştığını kanıtlar; ürettiği harness kasıtlı asgaridir."""
    ad = "sahte"

    def harness_uret(self, cozum, hedef_baslik):
        ad = cozum.get("ad") or "hedef_fn"
        inc = '#include "%s"\n' % os.path.basename(hedef_baslik)
        # Sahte model: fonksiyonu baytların ilk işaretçisiyle çağıran asgari sarmalayıcı.
        return (
            "#include <stdint.h>\n#include <stddef.h>\n" + inc +
            "/* SAHTE SAGLAYICI URETIMI — yalniz seam testi icindir */\n"
            "int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {\n"
            "    (void)size;\n"
            "    %s((const void*)data);\n"
            "    return 0;\n}\n" % ad)

    def dogrulama_notu(self, bulgu):
        return {"kaynak": "sahte-model",
                "not": "seam testi: bulgu '%s' icin baglam notu yeri" %
                       bulgu.get("hata_sinifi", "?")}


class HariciHttpSaglayici(ModelSaglayici):
    """Model-bağımsız HTTP sağlayıcı. YALNIZCA ortam değişkeniyle yapılandırılırsa
    seçilir ve örneklenir; aksi halde hiç kullanılmaz. Herhangi bir sohbet-tamamlama
    uçlu servise (env: FIVEGENT_MODEL_UC, FIVEGENT_MODEL_ANAHTAR, FIVEGENT_MODEL_AD) bağlanır.
    Bu turda env ayarlı değildir → HİÇBİR ağ çağrısı yapılmaz.

    Ağ çağrısı yalnız `harness_uret` çağrıldığında ve `yapilandirilmis_mi()` True iken
    yapılır. Hata durumunda `ModelGerekli`'ye düşer (çağıran eski yola döner)."""
    ad = "harici-http"

    def __init__(self, env=None):
        env = env if env is not None else os.environ
        self.uc = env.get("FIVEGENT_MODEL_UC", "")
        self.anahtar = env.get("FIVEGENT_MODEL_ANAHTAR", "")
        self.model_ad = env.get("FIVEGENT_MODEL_AD", "")

    def yapilandirilmis_mi(self) -> bool:
        return bool(self.uc)

    def harness_uret(self, cozum, hedef_baslik):
        if not self.yapilandirilmis_mi():
            raise ModelGerekli("harici-http saglayici yapilandirilmamis (FIVEGENT_MODEL_UC yok)")
        # Gerçek çağrı (yalnız yapılandırıldığında). urllib ile; proxy env'i onurlandırır.
        import json
        import urllib.request
        try:
            baslik_metni = open(hedef_baslik, encoding="utf-8", errors="replace").read()[:6000]
        except OSError:
            baslik_metni = ""
        istem = (
            "Asagidaki C basligindaki fonksiyonu fuzz'layacak bir libFuzzer harness yaz.\n"
            "Kurallar: yalnizca tek bir ```c kod blogu dondur, aciklama yazma; "
            "int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) tanimla; "
            "gerekli bellek/baglam nesnelerini harness icinde kur; girdiyi fonksiyona uygun "
            "sekilde bol; bellegi sizdirma; basligi #include \"%s\" ile ekle; "
            "yalnizca baslikta bildirilen fonksiyonlari ve tipleri kullan.\n"
            "Hedef fonksiyon: %s\n--- %s ---\n%s\n"
            % (os.path.basename(hedef_baslik), cozum.get("ad"),
               os.path.basename(hedef_baslik), baslik_metni))
        return self.ham_sor(istem)

    def ham_sor(self, istem):
        """İstemi modele gönderir; yanıttaki kod bloğunu döndürür (harness doğrulaması yok).
        Derleme hatası onarım turları da bunu kullanır."""
        if not self.yapilandirilmis_mi():
            raise ModelGerekli("harici-http saglayici yapilandirilmamis (FIVEGENT_MODEL_UC yok)")
        import json
        import urllib.request
        govde = json.dumps({
            "model": self.model_ad or "default",
            "messages": [{"role": "user", "content": istem}],
            # düşünen modellerde (glm, deepseek, qwen) bütçe düşünmeyle ortak: asgari 2048
            "max_tokens": int(os.environ.get("FIVEGENT_MODEL_MAXTOK", "8192")),
            **({"thinking": False} if "ssyz.org.tr" in self.uc
               and os.environ.get("FIVEGENT_MODEL_DUSUNME", "kapali") == "kapali" else {}),
        }).encode("utf-8")
        istek = urllib.request.Request(uc_dogrula(self.uc), data=govde, method="POST")
        istek.add_header("Content-Type", "application/json")
        if self.anahtar:
            istek.add_header("Authorization", "Bearer " + self.anahtar)
        import time
        son = None
        for deneme in range(4):  # geçici "Connection reset"/503 için yeniden dene
            try:
                with urllib.request.urlopen(istek, timeout=int(os.environ.get("FIVEGENT_MODEL_ZAMAN", "180"))) as yanit:
                    veri = json.loads(yanit.read().decode("utf-8"))
                break
            except Exception as e:  # ağ/biçim hatası
                son = e
                time.sleep(2 * (deneme + 1))
        else:
            raise ModelGerekli("harici-http cagri hatasi (4 deneme): %s" % son)
        kaynak = _yanittan_kod_cikar(veri)
        if not kaynak or "LLVMFuzzerTestOneInput" not in kaynak:
            raise ModelGerekli("harici-http yaniti harness icermedi")
        return kaynak


def _yanittan_kod_cikar(veri: dict) -> str:
    """Model-bağımsız yanıt ayıklayıcı: yaygın sohbet-tamamlama şekillerinden metni
    bulur, ``` çitlerini soyar. (Birim-test edilebilir; ağ gerektirmez.)"""
    metin = ""
    try:
        if isinstance(veri.get("choices"), list) and veri["choices"]:
            m = veri["choices"][0].get("message", {})
            metin = m.get("content", "") if isinstance(m, dict) else ""
        elif isinstance(veri.get("content"), list) and veri["content"]:
            parca = veri["content"][0]
            metin = parca.get("text", "") if isinstance(parca, dict) else str(parca)
        elif isinstance(veri.get("content"), str):
            metin = veri["content"]
        elif isinstance(veri.get("text"), str):
            metin = veri["text"]
    except (KeyError, IndexError, AttributeError, TypeError):
        return ""
    metin = metin.strip()
    # (C3) tek, genel regex: ```<dil>?\n<govde>``` — dil etiketi (c/cpp/C++/
    # dilsiz) ne olursa olsun gövdeyi doğru ayıklar; önceki elle string
    # dilimleme yalnız "c" dilini ve çift/iç içe kontrolü kapsıyordu.
    eslesme = re.search(r"```[ \t]*([A-Za-z0-9_+-]*)[ \t]*\r?\n?(.*?)```",
                        metin, re.DOTALL)
    if eslesme:
        metin = eslesme.group(2).strip()
    return metin


def saglayici_sec(env=None) -> ModelSaglayici:
    """Ortamdan sağlayıcı seçer. `FIVEGENT_MODEL`: 'http' -> yapılandırılmışsa
    HariciHttpSaglayici, değilse deterministik; diğer/boş -> deterministik."""
    env = env if env is not None else os.environ
    sec = (env.get("FIVEGENT_MODEL", "") or "").strip().lower()
    if sec == "http":
        s = HariciHttpSaglayici(env)
        if s.yapilandirilmis_mi():
            return s
        return DeterministikSaglayici()
    return DeterministikSaglayici()


if __name__ == "__main__":
    s = saglayici_sec()
    print("secilen saglayici:", s.ad)
