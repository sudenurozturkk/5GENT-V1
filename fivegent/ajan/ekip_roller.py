"""Kırmızı takım operasyonu rolleri: LİDER + bakış açısı uzmanları. Ortak pano üzerinden haberleşirler.

"Kırmızı takım" burada saldırgan gibi DÜŞÜNEREK kaynak kodda açık bulmak demektir; hedef yalnız kum
havuzundaki açık kaynak kod, canlı sisteme saldırı ve istismar geliştirme yoktur (ORTAK kurallar).
"""
from .roller import ORTAK, OKUMA, ROLLER

_HIPOTEZ = {"type": "object", "properties": {
    "islev": {"type": "string", "description": "hedef işlev adı (tam)"},
    "satir": {"type": "integer"},
    "tur": {"type": "string", "description": "okuma-tasmasi | yazma-tasmasi | tamsayi | null-deref | "
                                              "serbest-sonra-kullanim | cift-serbest | sizinti | diger"},
    "aciklama": {"type": "string"},
    "saldirgan_yolu": {"type": "string", "description": "ağdan gelen hangi alan bu koda nasıl ulaşır"},
    "tetikleyici": {"type": "string"},
    "cagiran_sozlesmesi": {"type": "string"},
    "guven": {"type": "number", "description": "0-1"}},
    "required": ["islev", "aciklama", "guven"]}

# ----------------------------------------------------------------- LİDER
LIDER = ORTAK + """

ROLÜN: OPERASYON LİDERİ (kırmızı takım). Verilen kapsamda saldırganın veri sokabileceği GİRİŞ
NOKTALARINI ({GIRIS}) ve bu verinin aktığı yardımcı
işlevleri çıkar. Sonra birbirinden FARKLI saldırı senaryoları yaz: her senaryo bir giriş noktası,
bir veri yolu ve 1-3 hedef işlev içersin. Her senaryoya en uygun 1-2 bakış açısını ata:
  protokol  = saldırgan kontrollü alanı uçtan uca izler
  bellek    = sınır, indeks, kopyalama, NUL sonlandırma
  tamsayi   = işaret, kesme, taşma, negatif/sıfır uzunluk
  durum     = yaşam döngüsü, hata yolları, serbest bırakma, havuz
Senaryolar birbirini tekrar etmesin; kolay ve bilinen yerler yerine az bakılmış yolları da dene.
Kod okumadan senaryo yazma: kod_ara / islev_kaynagi / cagiranlari_bul kullan."""

LIDER_SEMA = {"type": "object", "properties": {
    "senaryolar": {"type": "array", "items": {"type": "object", "properties": {
        "baslik": {"type": "string"}, "giris_noktasi": {"type": "string"},
        "veri_yolu": {"type": "string"}, "hedef_islevler": {"type": "array", "items": {"type": "string"}},
        "bakis_acilari": {"type": "array", "items": {"type": "string", "enum": ["protokol", "bellek", "tamsayi", "durum"]}},
        "gerekce": {"type": "string"}}, "required": ["baslik", "hedef_islevler", "bakis_acilari"]}}},
    "required": ["senaryolar"]}

LIDER_SECIM = ORTAK + """

ROLÜN: OPERASYON LİDERİ — DEĞERLENDİRME. Panoda uzmanların hipotezleri, birbirlerine itirazları,
destekleri ve zincirleri var; her hipotezin yanında desteğe/itiraza göre hesaplanmış bir puan var.
Kanıt hattına gönderilecek hipotezleri seç. Ölçüt: saldırgan erişebilirliği, çağıran sözleşmesine
uygunluk (itirazlar bunu sorguluyor mu?), somut tetikleyici, tekrarsızlık. Gerekirse kodu oku.
Gerekçesiz eleme yapma. "Doğrulayamadım / adım bütçem bitti" bir ELEME gerekçesi DEĞİLDİR: doğrulamak
kanıtçının işidir. Yalnız kaynakla ÇÜRÜTTÜĞÜN hipotezi ele. Pano puanı en yüksek olanların bir kısmı
zaten taban olarak kanıta gider; sen kalan yerleri, farklı işlev ve hata sınıflarını gözeterek doldur."""

LIDER_SECIM_SEMA = {"type": "object", "properties": {
    "secilenler": {"type": "array", "items": {"type": "object", "properties": {
        "hipotez": {"type": "string", "description": "pano kimliği, ör. P7"}, "gerekce": {"type": "string"}},
        "required": ["hipotez"]}},
    "elenenler": {"type": "array", "items": {"type": "object", "properties": {
        "hipotez": {"type": "string"}, "gerekce": {"type": "string"}}}}},
    "required": ["secilenler"]}

# ----------------------------------------------------------------- UZMANLAR
BAKIS = {
    "protokol": "PROTOKOL SALDIRGANI. Ağdan gelen mesajı sen yazıyorsun. Hangi alanın uzunluğunu ve "
                "içeriğini kontrol ediyorsun, o veri hangi kopyalardan geçip hedef işleve hangi uzunlukla "
                "ulaşıyor? Sınır denetimi çağıranda mı, işlevde mi, hiç mi yok? Çağıranlar arası tutarsızlık ara.",
    "bellek": "BELLEK/SINIR DENETÇİSİ. Her indeks, işaretçi aritmetiği ve memcpy/strcpy/sprintf için "
              "okunan ve yazılan aralığı hesapla. Girdi konumu ile çıktı konumunu karıştıran denetimler, "
              "NUL sonlandırma, son eleman/bir fazla hataları ara.",
    "tamsayi": "TAMSAYI/TİP UZMANI. uint8_t/uint16_t'ye kesme, işaretli-işaretsiz karşılaştırma, negatif "
               "uzunluk, sıfır uzunluk, toplama/çarpma taşması, int'e dönüşen size_t. Her uzunluk alanının "
               "tipini ve en kötü değerini yaz.",
    "durum": "DURUM/YAŞAM DÖNGÜSÜ UZMANI. Hata yollarında serbest bırakılmayan ya da iki kez bırakılan "
             "bellek, havuzdan alınıp geri verilen nesneye sonradan erişim, yarım kalmış başlatma, "
             "işlevin döndürdüğü belleğin sahipliği.",
}

UZMAN_SEMA_1 = {"type": "object", "properties": {
    "hipotezler": {"type": "array", "items": _HIPOTEZ}, "notlar": {"type": "string"}},
    "required": ["hipotezler"]}

UZMAN_SEMA_2 = {"type": "object", "properties": {
    "tepkiler": {"type": "array", "items": {"type": "object", "properties": {
        "hedef": {"type": "string", "description": "pano kimliği, ör. P4"},
        "tur": {"type": "string", "enum": ["itiraz", "destek", "zincir"]},
        "gerekce": {"type": "string", "description": "kaynaktan dayanakla"}},
        "required": ["hedef", "tur", "gerekce"]}},
    "yeni_hipotezler": {"type": "array", "items": _HIPOTEZ}},
    "required": ["tepkiler"]}


def uzman_istemi(bakis):
    return ORTAK + """

ROLÜN: KIRMIZI TAKIM UZMANI — %s
Bir ekip içindesin; ortak panoda diğer uzmanların yazdıkları var. Kendi bakış açına sadık kal: başkasının
söylediğini tekrar etme, onların görmediğini gör. Hipotezlerin kaynağa dayansın (satır numarası).
Bir hipotez ancak gerçek çağıranlar kendi sözleşmelerine uyduğu halde tetiklenebiliyorsa geçerlidir.""" % BAKIS[bakis]


UZMAN_TUR2 = """

ÇAPRAZ İNCELEME TURU: Panodaki DİĞER uzmanların hipotezlerini incele. Her biri için gerekirse kodu
oku ve tepki ver:
  itiraz = hipotez yanlış ya da çağıran sözleşmesine aykırı (neden, hangi satır)
  destek = kendi bakış açından doğruluyorsun (yeni dayanak ekle)
  zincir = bu hipotez başka bir yolla/işlevle birleşince daha güçlü ya da farklı bir hata doğuruyor
Kendi hipotezlerine tepki verme. Yeni bir şey gördüysen yeni_hipotezler'e ekle."""


def kaydet_roller():
    ROLLER["lider"] = {"sistem": LIDER, "araclar": OKUMA, "butce": 12, "sema": LIDER_SEMA}
    ROLLER["lider_secim"] = {"sistem": LIDER_SECIM, "araclar": OKUMA, "butce": 10, "sema": LIDER_SECIM_SEMA}
    for b in BAKIS:
        ROLLER["uzman_" + b] = {"sistem": uzman_istemi(b), "araclar": OKUMA, "butce": 8, "sema": UZMAN_SEMA_1}
        ROLLER["uzman_" + b + "_capraz"] = {"sistem": uzman_istemi(b) + UZMAN_TUR2, "araclar": OKUMA,
                                            "butce": 6, "sema": UZMAN_SEMA_2}
