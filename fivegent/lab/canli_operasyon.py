#!/usr/bin/env python3
"""CANLI LAB operasyonu: DURUMCU ajanı (durumlu saldırgan) canlı, ASan+UBSan'lı UPF'e PFCP mesaj DİZİLERİ gönderir.

Neden: tek-girdi harness'leri parser'ı dener; oysa ağ fonksiyonlarındaki hataların çoğu DURUMDA yaşar (oturum kurulmuş,
kural tablosu dolu, kimlik çakışıyor, sıra bozuk). Burada girdi gerçek bir N4 eşinin gönderebileceği bir mesaj dizisidir
ve kanıt gerçek süreçtir: süreç ölür (ASan/UBSan/assert raporu) ya da yaşar ama Heartbeat'e yanıt vermez (kilitlenme).

Kapılar (modelin özetine değil ARAÇ KAYDINA bakar):
  T  : durumcu "bulamadım" dese de canli_dizi_dene kaydında çökme/kilitlenme varsa o esas alınır.
  K1c: aynı dizi TAZE süreçte 2 kez yeniden oynatılır; ikisinde de aynı konumda çökme olmalı.
  K2c: suçlu konum hedef kodda (src/upf, lib/); sınıf bellek-güvenliği / tanımsız-davranış / assert(-> uzaktan DoS)
       / kilitlenme. Ağdan erişilebilirlik kurulum gereği vardır (girdi N4 UDP mesajı), yığında giriş işlevi de aranır.
  D  : bağımsız denetçi (durumcunun akıl yürütmesini görmez) + alıntı denetimi (D2).
Kapsam: yalnız bu kum havuzunda, 127.0.0.x üzerinde kendi başlattığımız süreç.
"""
import argparse
import copy
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.ajan.llm import YedekliLLM, Butce                     # noqa: E402
from fivegent.ajan.araclar import AracKutusu, profil_yukle, AracHatasi  # noqa: E402
from fivegent.ajan.orkestrator import Orkestrator                  # noqa: E402
from fivegent.ajan.roller import ROLLER, ORTAK, OKUMA              # noqa: E402
from fivegent.lab import pfcp                                      # noqa: E402
from fivegent.lab.nf import CanliNF                                # noqa: E402
from fivegent.lab import assert_haritasi                           # noqa: E402
from fivegent.lab import kapsam as _kapsam                         # noqa: E402
from fivegent.kahin.kapi import mantik_kapisi, pfcp_degerlendir      # noqa: E402

_SIK = {"create_pdr", "pdi", "create_far", "forwarding_parameters", "create_urr", "create_qer", "update_pdr", "update_far",
        "remove_pdr", "remove_far", "cause", "source_interface", "f_teid", "network_instance", "precedence",
        "destination_interface", "apply_action", "pdr_id", "f_seid", "node_id", "ue_ip_address", "outer_header_removal",
        "far_id", "outer_header_creation", "pdn_type", "qer_id", "urr_id", "gate_status", "mbr", "qfi", "update_qer",
        "remove_qer", "update_urr", "remove_urr", "measurement_method", "reporting_triggers", "volume_threshold",
        "sdf_filter", "framed_route", "apn_dnn", "user_id"}

_ADIM_SEMA = {"type": "object", "properties": {
    "sablon": {"type": "string", "enum": ["heartbeat", "assoc_setup", "sess_est", "sess_mod", "sess_del", "ham", "gtpu"]},
    "parametre": {"type": "object", "description": "şablon parametreleri (pfcp_rehberi'ne bak)"},
    "mutasyon": {"type": "array", "items": {"type": "object"}, "description": "yapılandırılmış mutasyonlar"},
    "seid": {"type": "integer", "description": "oturumlu mesajda SEID'i zorla (varsayılan: kurulumda alınan UP SEID)"},
    "cp": {"type": "string", "description": "isteğe bağlı İKİNCİ CP eşi adresi (127.x); varsayılan birincil SMF adresi"},
    "kes": {"type": "integer", "description": "kodlanmış mesajı bu bayta kes"},
    "ham_hex": {"type": "string", "description": "sablon=ham ise tüm mesaj (hex)"}}}

REHBER = """PFCP DİZİ BİÇİMİ (canli_dizi_dene 'dizi' argümanı): adım listesi, en çok 40 adım. Her adım:
  {"sablon": "assoc_setup"|"sess_est"|"sess_mod"|"sess_del"|"heartbeat"|"ham", "parametre": {...},
   "mutasyon": [...], "seid": <int, isteğe bağlı>, "kes": <int, isteğe bağlı>, "ham_hex": "<sablon=ham ise>"}
Geçerli yaşam döngüsü (hepsi 'Request accepted' döner):
  [{"sablon":"assoc_setup"}, {"sablon":"sess_est","parametre":{"cp_seid":7}}, {"sablon":"sess_mod"}, {"sablon":"sess_del"}]
KULLANICI DÜZLEMİ (N3, GTP-U) adımı: {"sablon":"gtpu","parametre":{...}} UPF'in GTP-U adresine bir datagram gönderir.
  tur: "gpdu" (varsayılan; kullanıcı paketi) | "echo" | "hata_gostergesi" (Error Indication) | "ham" (gtp_tur + ham_hex)
  teid: "oturum" (varsayılan: bu eşin son sess_est yanıtındaki Created PDR TEID'i) | sayı;  teid_pdr: <PDR ID> o PDR'ın TEID'i
  ic: "ipv4" (varsayılan, UE adresinden UDP) | "ipv6" | "yok";  ic_kaynak, ic_hedef;  yuk_hex (UDP yükü)
  ic_alan: {"ttl","proto","uzunluk" (IPv4 toplam), "plen","nxt" (IPv6)} başlık alanlarını zorla;  ic_ek_hex: IP başlığından
  sonra eklenecek baytlar (uzantı başlığı);  ic_hex: iç paketi tamamen ver;  uzunluk_zorla: GTP-U uzunluk alanı;  "kes" de geçerli.
  hata_gostergesi: teid_verisi (TEID Data I, varsayılan oturum TEID'i), es_adresi (GTP-U Peer Address).
  Örnek: [{"sablon":"assoc_setup"},{"sablon":"sess_est"},{"sablon":"gtpu","parametre":{"tur":"gpdu"}}]
  Kullanıcı paketi PDR'ın PDI'sine (F-TEID, UE IP, SDF Filter) göre eşlenir; SDF filtreli PDR iç paketi kural eşlemeden geçirir.
Şablon parametreleri:
  sess_est: cp_seid, pdr_id (1), far_id (1), ue_ip ("10.45.0.2"), kural_sayisi (N PDR + N FAR, en çok 400),
            network_instance (hex; varsayılan 08696e7465726e6574 = DNS etiketli "internet"),
            pdn_type (1=IPv4 varsayılan, 2=IPv6, 3=IPv4v6, "yok" = IE'yi koyma)
            sdf (akış tanımı metni, ör. "permit out ip from any to assigned"): her PDR'ın PDI'sine SDF Filter ekler; PDR'a kural
            listesi kurar (G-PDU ancak o zaman kural eşlemeden, ör. rule-match.c, geçer). sess_mod yeni_pdr'da da geçerli.
  sess_mod: far_id (Update FAR hedefi), kaldir_pdr [id..], kaldir_far [id..], yeni_pdr [id..] (Create PDR -> far_id),
            yeni_far [id..], guncelle_pdr [id..] (Update PDR -> far_id), network_instance
  sess_mod/sess_del SEID'i otomatik olarak kurulumda UPF'in verdiği UP SEID'dir; 'seid' ile zorlanabilir.
  "cp": "127.0.0.x" adımı İKİNCİ bir CP eşinden (ayrı soket, Node ID = o adres) gönderir; her eşin UP SEID'i ayrı izlenir.
  "seid": "es:127.0.0.x" o eşin son UP SEID'ini kullanır (ör. ikinci eşten birincinin oturumuna mesaj).
  Birincil eş adresi: {CP}. Eşler arası senaryolar: ikinci eşin dernek kurması, birincinin oturumunu SEID ile değiştirmesi/silmesi.
Mutasyonlar ('yol' = IE tür numaraları listesi, her düzeyde ilk eşleşen; [] = mesaj kökü):
  {"islem":"ie_sil","yol":[1,56]}                      Create PDR içindeki PDR ID'yi sil
  {"islem":"ie_deger","yol":[1,2,22],"hex":"3f41"}     değeri değiştir (gruplu IE için "alt": [...] verilebilir)
  {"islem":"uzunluk_boz","yol":[57],"uzunluk":40}      IE başlığındaki uzunluğu zorla (gövde aynı kalır)
  {"islem":"cogalt","yol":[1],"tekrar":3}              IE'yi kopyala
  {"islem":"ie_ekle","yol":[],"tip":16,"alt":[{"tip":108,"hex":"00000009"}],"tekrar":1}   yeni IE ekle
IE türleri NUMARA ya da AD ile verilebilir (yol ve tip alanlarında, ör. "yol": ["create_qer", "qer_id"]). Sık kullanılanlar:
  """ + ", ".join("%s=%d" % (k, v) for k, v in sorted(pfcp.IE.items(), key=lambda x: x[1]) if k in _SIK) + """
Tam tablo (398 IE, Open5GS tanımlarından; tür ve sabit uzunluk): pfcp_rehberi(ara="qer") gibi ara.
FAR'ı GTP-U eşine bağlama: sess_est "ohc_ip" (her FAR'a Outer Header Creation; IPv4 ya da IPv6 metni, ohc_teid tabanı),
sess_mod "ohc_ip" (Update FAR eşi değiştirir), "yeni_far_ohc_ip" (Create FAR eşli). Yerel ve yanıt vermeyen adresler kullan (127.x, ::1).
sess_est ek parametreleri: qer_sayisi, qer_id (1), urr_sayisi, urr_id (1), qer_ref/urr_ref (ilk PDR'ın başvurduğu kimlik; "yok" = bağlama).
Yanıt özeti: her adım için mesaj adı ve Cause. Cause 1 = kabul. Yanıt yoksa UPF mesajı düşürmüştür (çözümleme hatası
ya da dernek yok). Dizi sonunda durum: temiz | cokme (süreç öldü; sınıflandırma ve yığın verilir) | kilitlenme
(süreç yaşıyor ama Heartbeat'e yanıt yok) | baslatilamadi."""

DURUMCU = ORTAK + """

ROLÜN: DURUMCU (durumlu dayanıklılık testi). Hedef: Open5GS UPF'in N4 (PFCP) arayüzü; bu kum havuzunda, yerel
adreste, ASan+UBSan'lı olarak kendi başlattığımız bir süreç. Tehdit modeli: N4'e erişebilen bir eş (yanlış yapılandırılmış
ya da ele geçirilmiş bir SMF). UPF ağdan gelen HİÇBİR mesaj dizisiyle çökmemeli ya da kilitlenmemeli.
Yöntem:
1. İşleyicileri oku (src/upf/n4-handler.c, src/upf/context.c, src/upf/pfcp-path.c, lib/pfcp/handler.c,
   lib/pfcp/context.c, lib/pfcp/types.c). DURUMA bağlı varsayımlar ara: bir kimliğin (PDR/FAR/URR/QER ID) var olduğu,
   sayının sınırı aşmadığı (OGS_MAX_NUM_OF_*), oturumun/derneğin kurulmuş olduğu, IE'nin varlığı ya da uzunluğu,
   silinen bir nesneye hâlâ başvurulmadığı (serbest-sonra-kullanım), aynı kimliğin iki kez eklenmediği.
   Özellikle ogs_assert / ogs_fatal ile korunan ve AĞ GİRDİSİYLE tetiklenebilen yolları işaretle.
2. Her hipotez için bir DİZİ kur ve `canli_dizi_dene` ile dene. Önce geçerli yaşam döngüsünden başla, sonra tek bir
   şeyi değiştir; yanıtlardaki Cause değerlerinden UPF'in hangi denetimi yaptığını çıkar ve diziyi ona göre ayarla.
3. Okumaya bütçenin yarısından fazlasını harcama; kanıt yalnız canlı denemeden gelir. Biçim için `pfcp_rehberi`
   (bir mesajın IE ağacını ve yollarını `pfcp_rehberi(sablon=...)` gösterir).
4. Kapsama defterinde dürüst ol: bir adayı "korumalı" diye yalnız koruyan satırı (dosya:satır) gösterebiliyorsan yaz.
   Canlı deneyemediğin (kodlama hatası, yanıt yok, bütçe) adayı "denenemedi" diye yaz, "korumalı" DEĞİL: kaynak okuması
   durumu (ör. önceki bir başarısız işlemin bıraktığı yarım nesne) kaçırabilir.
Bulduğun çökme/kilitlenmeyi `bulgular`a dizi_id ile yaz; bulamadıysan boş liste de (o da sonuçtur), ama denediğin
hipotezleri `denemeler`de kısaca listele (kapsama defteri için). Kendi raporunu abartma: değerlendirme denetçinindir."""

DURUMCU_SEMA = {
    "type": "object",
    "properties": {
        "denemeler": {"type": "array", "items": {"type": "object", "properties": {
            "dizi_id": {"type": "string"}, "hipotez": {"type": "string"}, "gozlem": {"type": "string"}},
            "required": ["hipotez"]}},
        "bulgular": {"type": "array", "items": {"type": "object", "properties": {
            "dizi_id": {"type": "string"}, "aciklama": {"type": "string"}}, "required": ["dizi_id", "aciklama"]}},
        "ozet": {"type": "string"}},
    "required": ["denemeler", "bulgular", "ozet"]}

DESEN_EK = """

DESEN ARACI AÇIK: `desen_tara(sinif, ie)` modelsiz kataloğun bir dilimini toplu çalıştırır (dizi başına ~2 sn). İş bölümü:
kaynağı okuyup ŞÜPHELİ işleyiciyi/IE'yi SEN seç, o IE için basit alan bozulmalarını (eksik/kısa gövde, sınır dışı kimlik,
sayı sınırı, numaralandırma, DNS etiketi, kullanıcı düzlemi paketi) desen_tara ile toplu dene; kendi canli_dizi_dene
denemelerini katalogda olmayan DURUM ve DİZİ hipotezlerine ayır (önceki işlemin bıraktığı nesne, eşler arası, sıra)."""

KAPSAM_EK = """

KAPSAM GERİ BİLDİRİMİ AÇIK: her temiz denemenin özeti 'kapsam' alanında bu dizinin İLK KEZ çalıştırdığı işlevleri verir.
`kapsam_raporu` inceleme dosyalarında hiç çalışmamış işlevleri ve kısmen çalışmış işlevlerin çalışmamış satırlarını (dallarını)
gösterir. Yöntem: birkaç denemeden sonra raporu al; çalışmamış bir dalın koşulunu kaynaktan oku (dosya_oku ile o satır);
o dala giren bir dizi kur. Hiç yeni işlev açmayan denemeleri tekrarlama. Kapsam bir araçtır, kanıt değildir: kanıt yine çökmedir."""

MANTIK_EK = """

MANTIK KÂHİNİ AÇIK: her denemenin özetinde 'mantik' alanı, dizinin 3GPP kaynaklı kurallara (başka eşin oturumuna erişim,
dernek kurulmadan oturum, silinmiş/kurulmamış oturuma erişim, CP F-SEID ya da UE IP ile başka eşin bağlamını devralma)
uyup uymadığını söyler. Çökme olmasa da bir kural ihlali bulgudur; kapılar onu taze süreçte 2/2 yeniden oynatır. Durum ve
eşler arası hipotezlerini bu kurallara göre de kur (ikinci eş: "cp"; başka eşin SEID'i: "seid": "es:<adres>")."""

ROLLER["durumcu"] = {"sistem": DURUMCU, "araclar": OKUMA + ["pfcp_rehberi", "canli_dizi_dene"], "butce": 18,
                     "sema": DURUMCU_SEMA}

ODAKLAR = {
    "kimlik": "Kural kimlikleri ve başvurular: var olmayan FAR'a başvuran PDR, silinmiş kurala başvuru, aynı PDR/FAR "
              "kimliğinin iki kez oluşturulması, Update/Remove ile var olmayan kimlik.",
    "sinir": "Sayı sınırları: tek oturumda çok sayıda PDR/FAR (OGS_MAX_NUM_OF_PDR vb.), çok sayıda oturum, aynı IE'nin "
             "çok kez tekrarı; sınırı aşınca kodun ne yaptığı (assert mi, red mi).",
    "sira": "Durum makinesi ve sıra: dernek kurulmadan oturum, oturum silindikten sonra değişiklik, aynı CP SEID ile çift "
            "kurulum, dernek yeniden kurulurken eski oturumlar, yanlış SEID.",
    "ie": "IE içerikleri: F-TEID bayrakları (CH/CHID/V4/V6) ve uzunluğu, UE IP Address bayrakları, Network Instance "
          "(DNS etiket uzunlukları), Outer Header Removal/Creation, Apply Action bayrak birleşimleri, sıfır uzunluklu IE.",
}


def assert_odagi(kaynak, en_cok=30):
    """Yöntem 2: modelsiz assert haritasından (src/upf + lib/pfcp) ağdan erişilebilir, mesaj verisine bağlı görünen,
    yalın parametre ön koşulu / gönderim sonucu OLMAYAN asserlerin listesi -> durumcu görev metni."""
    h = assert_haritasi.harita(kaynak, ["src/upf", "lib/pfcp"], [r"upf_n4_handle_\w+", r"upf_pfcp_state_\w+"])
    secilen = [a for a in h["assertler"] if a["erisilebilir"] and not a["parametre_onkosulu"] and not a["gonderim"]
               and a["puan"] >= 4][:en_cok]
    satir = ["%d. %s:%d %s(%s)  yol: %s" % (i + 1, a["dosya"], a["satir"], a["makro"], a["kosul"][:90],
                                          " > ".join(a["yol"] or [])) for i, a in enumerate(secilen)]
    metin = ("AĞDAN ERİŞİLEBİLİR ASSERT ADAYLARI (modelsiz harita: %d assert, %d'i giriş işleyicisinden erişilebilir; "
             "aşağıdakiler mesaj verisine bağlı görünenler). Her biri için: assert'in ÜSTÜNDEKİ korumaları oku (çoğu zaten "
             "bir uzunluk/varlık denetimiyle korunur); koruma yoksa ya da atlatılabiliyorsa onu tetikleyecek bir dizi kur ve "
             "canlı dene. Korumalı olanları denemeler'e 'korumalı: <satır>' diye yaz (kapsama defteri).\n" % (
                 h["assert_sayisi"], h["erisilebilir"]) + "\n".join(satir))
    return metin, secilen


class LabKutusu(AracKutusu):
    """Okuma araçları + canlı NF dizi denemesi. Her dizi kaydedilir (d1, d2, ...); kapılar bu kayda bakar."""
    SEMALAR = dict(AracKutusu.SEMALAR, **{
        "pfcp_rehberi": ("PFCP dizi biçimini, şablon parametrelerini, mutasyonları ve IE türlerini anlatır; "
                         "isteğe bağlı olarak bir şablonun IE ağacını gösterir.",
                         {"sablon": ("string", "isteğe bağlı: assoc_setup | sess_est | sess_mod | sess_del"),
                          "ara": ("string", "isteğe bağlı: IE tablosunda ara (ad parçası ya da tür numarası, ör. 'qer')")}, []),
        "canli_dizi_dene": ("Canlı (ASan+UBSan'lı) UPF'i TAZE başlatır, diziyi gönderir; her adımın yanıtını ve sürecin "
                            "durumunu (temiz/cokme/kilitlenme) döndürür. dizi_id ile kaydedilir.",
                            {"dizi": ({"type": "array", "items": _ADIM_SEMA}, "adım listesi (pfcp_rehberi)"),
                             "not": ("string", "kısa hipotez")}, ["dizi"]),
        "desen_tara": ("Modelsiz desen kataloğunu TOPLU çalıştırır (ajan yönlendirmeli): seçtiğin sınıf ve/veya IE adına uyan "
                       "dizileri (en çok 40) canlı UPF'e gönderir; çökenleri dizi_id ile kaydeder (bulgular'a yazılabilir). Basit alan "
                       "bozulmalarını tek tek elle kurmak yerine bunu kullan; kendi denemelerini durum ve dizi gerektiren hipotezlere ayır.",
                       {"sinif": ("string", "isteğe bağlı: eksik-govde | sinir-disi-kimlik | sayi-siniri | tanimsiz-basvuru | "
                                  "numaralandirma | dns-etiketi | kullanici-duzlemi | kisa-deger"),
                        "ie": ("string", "isteğe bağlı: desen adında geçmesi gereken IE/şablon parçası (ör. 'create_far', "
                               "'outer_header_creation', 'sess_mod', 'gpdu')"),
                        "en_cok": ("integer", "en çok kaç dizi (varsayılan 40, üst sınır 60)")}, []),
        "kapsam_raporu": ("Kapsam geri bildirimi: bu koşumdaki TEMİZ dizilerin birikimli olarak çalıştırdığı kod. İnceleme "
                          "dosyalarında hiç çalışmamış işlevleri ve kısmen çalışmış işlevlerin çalışmamış satırlarını (dalları) "
                          "listeler. islev verilirse yalnız o işlevin çalışmamış satırları.",
                          {"dosya": ("string", "isteğe bağlı: virgülle dosya yolu/adı (ör. 'lib/pfcp/handler.c,types.c'); boş = "
                                     "inceleme kapsamı"),
                           "islev": ("string", "isteğe bağlı: tek işlev adı (ör. ogs_pfcp_handle_create_urr)")}, []),
    })

    def __init__(self, *a, nf=None, kapsam_dosyalari=None, kahin=None, **k):
        super().__init__(*a, **k)
        self.nf = nf
        self.kahin = kahin          # mantık kâhini (fivegent/kahin); None = kapalı
        self.diziler = {}
        # Kapsam geri bildirimi yalnız NF kapsam ölçümlü ikiliyle çalışıyorsa (nf.kapsam_dizini) açıktır.
        self.kapsam_dosyalari = kapsam_dosyalari or ["src/upf", "lib/pfcp"]
        self.kapsam_olculen, self.kapsam_olculmeyen = 0, 0
        self._kapsam_onceki = set()
        self._kapsam_veri = None

    def desen_tara(self, sinif="", ie="", en_cok=40):
        """Ajanın seçtiği dilimde modelsiz katalog. Model kodu çalışmaz: diziler katalogdan, NF bizim sürecimiz.
        v0.3 (29 Kasım, v0.2 izlerinden): kalan eşleşme sayısı bildirilir; dilim IE çeşitliliğine göre harmanlanır (aynı IE'nin
        tüm değerleri bitmeden başkasına geçilir); aynı konumdaki çökmeler tek satırda toplanır ve bu koşumda daha önce görülen
        konum işaretlenir; 'ie' desen adının yanında dizideki IE adlarıyla da eşleşir; eşleşme yoksa kullanılabilir parçalar gösterilir."""
        from fivegent.lab import desenler as _desenler
        if not hasattr(self, "_katalog"):
            self._katalog = _desenler.katalog(self.kaynak, _desenler.SINIFLAR_TUM)
            self._gorulen_konum = set()
        if sinif and sinif not in _desenler.SINIFLAR_TUM:
            raise AracHatasi("bilinmeyen sınıf: %s (geçerli: %s)" % (sinif, ", ".join(_desenler.SINIFLAR_TUM)))
        ie = str(ie or "").strip().lower()
        try:
            en_cok = max(1, min(int(en_cok or 40), 60))
        except (TypeError, ValueError):
            raise AracHatasi("en_cok bir sayı olmalı")
        denenen = getattr(self, "_desen_denenen", set())
        self._desen_denenen = denenen

        def uyar(ad, d):
            return not ie or ie in ad.lower() or ie in json.dumps(d).lower()
        aday = [(s_, ad, d) for s_, ad, d in self._katalog if (not sinif or s_ == sinif) and ad not in denenen and uyar(ad, d)]
        if not aday:
            ornek = sorted({ad.split("=")[0].split(":")[-1] for s_, ad, _ in self._katalog if not sinif or s_ == sinif})[:25]
            return ("seçime uyan (denenmemiş) desen yok: sınıf=%s ie=%s. Bu sınıfta ad parçaları: %s" % (
                sinif or "hepsi", ie or "hepsi", ", ".join(ornek)))
        # IE çeşitliliği: aynı hedef IE'nin değerleri arka arkaya değil, sırayla
        gruplar = {}
        for x in aday:
            gruplar.setdefault(x[1].split("=")[0], []).append(x)
        harman, i = [], 0
        while len(harman) < len(aday):
            for g in gruplar.values():
                if i < len(g):
                    harman.append(g[i])
            i += 1
        secim, kalan = harman[:en_cok], len(harman) - min(en_cok, len(harman))
        konumlar, temiz = {}, 0
        for s_, ad, d in secim:
            denenen.add(ad)
            r = self.nf.dizi_calistir(copy.deepcopy(d), taze=False)
            if r["durum"] in ("cokme", "kilitlenme"):
                did = "d%d" % (len(self.diziler) + 1)
                self.diziler[did] = {"dizi": d, "sonuc": r, "not": "desen_tara: %s" % ad}
                sn = r.get("siniflandirma") or {}
                k = "%s %s @ %s" % (r["durum"], sn.get("hata_sinifi"), sn.get("kaynak_konum"))
                konumlar.setdefault(k, []).append("%s (%s)" % (did, ad))
                self.nf.baslat()
            else:
                temiz += 1
        self.nf.durdur()                                # kapsam ölçümünde profil diske yazılsın
        if self.kapsam_acik():
            try:
                self._kapsam_guncelle()
            except Exception:
                pass
        satir = []
        for k, l in konumlar.items():
            once = " [bu koşumda DAHA ÖNCE görüldü: muhtemelen aynı hata]" if k in self._gorulen_konum else ""
            satir.append("%s  x%d%s: %s%s" % (k, len(l), once, ", ".join(l[:3]), " …" if len(l) > 3 else ""))
            self._gorulen_konum.add(k)
        return ("desen_tara: %d dizi (sınıf=%s, ie=%s); temiz %d, çöken %d; bu süzgeçte DENENMEMİŞ %d desen kaldı%s.\n%s" % (
            len(secim), sinif or "hepsi", ie or "hepsi", temiz, sum(len(l) for l in konumlar.values()), kalan,
            " (aynı çağrıyla sürdür)" if kalan else "", "\n".join(satir) if satir else "çökme yok") +
            ("\nÇökenler kayıtlı: gerçekse bulgular'a dizi_id ile yaz (kapılar doğrular). Bilinen/tekrarlayan bir konum yeni hatayı "
             "maskeleyebilir: o IE'yi değiştirmeyen dilimleri dene." if konumlar else ""))

    def kapsam_acik(self):
        return bool(getattr(self.nf, "kapsam_dizini", None)) and _kapsam.kullanilabilir()

    def _kapsam_guncelle(self):
        """Ham profilleri birikimli profdata'ya katar; inceleme dosyalarındaki raporu döndürür (yoksa None)."""
        pd, _ = _kapsam.birlestir(self.nf.kapsam_dizini, os.path.join(self.calisma, "kapsam.profdata"))
        if not pd:
            return None
        self._kapsam_veri = _kapsam.rapor(self.nf.ikili, pd, self.kaynak, self.kapsam_dosyalari)
        return self._kapsam_veri

    def kapsam_raporu(self, dosya="", islev=""):
        if not self.kapsam_acik():
            raise AracHatasi("kapsam ölçümü bu koşumda kapalı (NF kapsam ölçümlü ikiliyle başlatılmadı)")
        self._kapsam_guncelle()
        pd = os.path.join(self.calisma, "kapsam.profdata")
        if not os.path.exists(pd):
            return ("henüz ölçülmüş temiz dizi yok (çöken diziler kapsam yazmaz). Önce geçerli bir yaşam döngüsü "
                    "dizisi dene.")
        dosyalar = [x.strip() for x in str(dosya or "").split(",") if x.strip()] or self.kapsam_dosyalari
        r = _kapsam.rapor(self.nf.ikili, pd, self.kaynak, dosyalar)
        if not r["dosyalar"]:
            return "kapsam verisinde eşleşen dosya yok: %s (yol kaynak köküne göreli olmalı, ör. lib/pfcp/handler.c)" % dosya
        m = _kapsam.metin(r, islev=(islev or None), olculen=self.kapsam_olculen, olculmeyen=self.kapsam_olculmeyen)
        if islev:
            m += self._dal_ipuclari(r, islev)
        else:
            # 29 Kasım v0.3 P10 izi: ajan kapsam_raporu'nu hep islev'siz çağırdı ve dal ipuçlarını hiç görmedi. Varsayılan
            # raporda en çok çalışmamış dalı olan (ve hiç değilse bir kez çağrılmış) iki işlevin ipuçları da verilir.
            kismi = sorted([x for x in r["islevler"] if x["cagri"] > 0 and x["calismayan_satirlar"]],
                           key=lambda x: -len(x["calismayan_satirlar"]))[:2]
            for x in kismi:
                m += "\n[%s]" % x["islev"] + self._dal_ipuclari(r, x["islev"], en_cok=8)
        return m

    def _dal_ipuclari(self, r, islev, en_cok=14):
        """Çalışmamış satırların kaynak metni + koşulun okuduğu IE'ler + o IE'nin hangi gruplu IE/mesaj içinde
        bulunabildiği (hedef sürümün message.c ağacından). 29 Kasım P10 izi: restorasyon dalı kapsamda 'çalışmadı'
        görünüyordu ama ajan onu PFCPSEReq-Flags IE'sine bağlamadı."""
        import re as _re
        from fivegent.lab import desenler as _desenler
        x = next((y for y in r["islevler"] if y["islev"] == islev), None)
        if not x or not x["calismayan_satirlar"]:
            return ""
        try:
            satirlar = open(os.path.join(self.kaynak, x["dosya"]), errors="replace").read().splitlines()
        except OSError:
            return ""
        if not hasattr(self, "_agac"):
            self._agac = _desenler.tlv_agaci(self.kaynak)
        ebeveyn = {}
        for g, d in self._agac["ie"].items():
            for c in d["cocuk"]:
                ebeveyn.setdefault(c, set()).add(g)
        for mesaj, cs in self._agac["mesaj"].items():
            for c in cs:
                ebeveyn.setdefault(c, set()).add(mesaj.replace("pfcp_", "") + " (kök)")
        out = ["\nÇALIŞMAMIŞ DALLAR (kaynak satırı; koşulun okuduğu IE ve nerede bulunabildiği):"]
        for n in x["calismayan_satirlar"][:en_cok]:
            metin = satirlar[n - 1].strip() if 0 < n <= len(satirlar) else ""
            # koşul satırı çoğu zaman bir üstte: çalışmamış gövdenin hemen üstündeki 'if' de gösterilir
            kosul = next((satirlar[k].strip() for k in range(n - 1, max(0, n - 4), -1) if satirlar[k].lstrip().startswith(("if", "} else if", "else if", "case", "switch"))), "")
            ad = sorted(set(_re.findall(r"(\w+)(?:\[[^\]]*\])?\.presence", kosul + " " + metin)))
            ip = "; ".join("%s (tip %s) ∈ %s" % (a, (_desenler.TABLO.get(a) or {}).get("tip", "?"), ", ".join(sorted(ebeveyn.get(a, {"?"}))[:3]))
                           for a in ad)
            out.append("  %d: %s%s%s" % (n, metin[:110], ("   ← koşul: " + kosul[:90]) if kosul and kosul != metin else "",
                                         ("\n      IE: " + ip) if ip else ""))
        return "\n".join(out)

    def pfcp_rehberi(self, sablon="", ara=""):
        global REHBER
        REHBER = REHBER.replace("{CP}", getattr(self.nf, "cp_adres", "127.0.0.8"))
        if ara:
            b = pfcp.tablo_ara(ara)
            return "IE tablosu, '%s' için %d eşleşme:\n" % (ara, len(b)) + "\n".join(
                "  %s = %d (%s, %s%s)" % (k, d["tip"], d["ad"], d["tur"], ", %d bayt" % d["uzunluk"] if d["uzunluk"] else "")
                for k, d in b) if b else "eşleşme yok: %s" % ara
        metin = REHBER
        if sablon:
            tip, ies = pfcp.sablon(sablon, {})

            def yaz(l, d=0):
                out = ""
                for x in l:
                    out += "  " * (d + 1) + "%d %s" % (x["tip"], {v: k for k, v in pfcp.IE.items()}.get(x["tip"], "?"))
                    out += (":\n" + yaz(x["alt"], d + 1)) if x.get("alt") is not None else " = %s\n" % x["deger"].hex()
                return out
            metin += "\n\n%s (%s) IE ağacı:\n%s\nYollar: %s" % (sablon, pfcp.MESAJ_ADI.get(tip), yaz(ies),
                                                             "; ".join(pfcp.yollari_listele(ies)))
        return metin

    def canli_dizi_dene(self, dizi, not_=None):
        if isinstance(dizi, str):
            try:
                dizi = json.loads(dizi)
            except json.JSONDecodeError as e:
                raise AracHatasi("dizi geçerli JSON değil: %s" % e)
        if not isinstance(dizi, list) or not dizi or not all(isinstance(x, dict) for x in dizi):
            raise AracHatasi("dizi, adım nesnelerinden oluşan boş olmayan bir liste olmalı")
        for x in dizi:
            if isinstance(x.get("mutasyon"), dict):
                x["mutasyon"] = [x["mutasyon"]]
        uyarilar = []
        dernekli = set()
        for i, x in enumerate(dizi):
            cp = x.get("cp") or getattr(self.nf, "cp_adres", "")
            if x.get("sablon") == "assoc_setup":
                dernekli.add(cp)
            elif x.get("sablon") in ("sess_est", "sess_mod", "sess_del") and cp not in dernekli:
                uyarilar.append("adım %d: %s eşinden dernek (assoc_setup) kurulmadan oturum mesajı; UPF büyük olasılıkla "
                                "yanıtsız düşürür. Bilerek değilse diziye önce assoc_setup koy." % (i, cp))
                dernekli.add(cp)
        r = self.nf.dizi_calistir(dizi, taze=True)
        did = "d%d" % (len(self.diziler) + 1)
        self.diziler[did] = {"dizi": dizi, "sonuc": r, "not": not_}
        ozet = {"dizi_id": did, "durum": r["durum"],
                "adimlar": [{"adim": a["adim"], "sablon": a.get("sablon"), "hata": a.get("hata"),
                             "yanit": (a.get("yanit") or {}).get("ad") or "yok",
                             "cause": (a.get("yanit") or {}).get("cause_ad"), "cp": a.get("cp"),
                             "up_seid": (a.get("yanit") or {}).get("up_seid")} for a in r.get("adimlar", [])]}
        if uyarilar:
            ozet["uyarilar"] = uyarilar
        if self.kahin is not None:
            s, _b = pfcp_degerlendir(self.kahin, dizi, r, did, getattr(self.nf, "cp_adres", "127.0.0.8"))
            self.diziler[did]["mantik"] = s.sozluk()
            ozet["mantik"] = s.ozet()
        if self.kapsam_acik():
            try:
                if r["durum"] == "temiz":
                    self.nf.durdur()                    # profiller süreç çıkışında yazılır
                    self.kapsam_olculen += 1
                    k = self._kapsam_guncelle()
                    if k is not None:
                        simdi = _kapsam.calisan_islevler(k)
                        yeni = sorted(simdi - self._kapsam_onceki)
                        self._kapsam_onceki = simdi
                        satir = sum(d["satir"][0] for d in k["dosyalar"]), sum(d["satir"][1] for d in k["dosyalar"])
                        ozet["kapsam"] = {"yeni_islev": ["%s:%s" % x for x in yeni[:10]], "yeni_islev_sayisi": len(yeni),
                                          "birikimli_satir": "%d/%d" % satir}
                else:
                    self.kapsam_olculmeyen += 1
                    ozet["kapsam"] = "çöken/kilitlenen süreç kapsam yazmaz; bu dizinin kapsamı sayılmadı"
            except Exception as e:                      # kapsam yardımcıdır; deneme sonucunu asla bozmaz
                ozet["kapsam"] = "kapsam ölçülemedi: %s" % str(e)[:200]
        hatalar = [a for a in r.get("adimlar", []) if a.get("hata")]
        if hatalar:
            ozet["UYARI"] = ("%d adım KODLANAMADI ve GÖNDERİLMEDİ (ayrıntı 'hata' alanında). Bu adımlar hakkında sonuç "
                             "çıkarma; düzeltip yeniden dene." % len(hatalar))
        if r["durum"] == "cokme":
            ozet["siniflandirma"] = {k: v for k, v in (r.get("siniflandirma") or {}).items() if k != "cerceveler"}
            ozet["yigin"] = (r.get("siniflandirma") or {}).get("cerceveler", [])[:12]
            ozet["rapor"] = (r.get("ozet") or "")[:1500]
        elif r["durum"] in ("kilitlenme", "baslatilamadi"):
            ozet["rapor"] = (r.get("ozet") or r.get("nf_cikti") or "")[:800]
        return ozet

    def cagir(self, ad, argumanlar, izinli):
        if ad == "canli_dizi_dene" and "not" in argumanlar:
            argumanlar = dict(argumanlar)
            argumanlar["not_"] = argumanlar.pop("not")
        return super().cagir(ad, argumanlar, izinli)


class CanliOperasyon:
    def __init__(self, ork, nf):
        self.ork, self.kutu, self.nf = ork, ork.kutu, nf
        self.defter = {"odaklar": {}, "bulgular": [], "denenen_dizi": 0}
        self._mantik_gorulen = []
        if getattr(self.kutu, "kahin", None) is not None:
            self.defter["mantik_bulgular"] = []

    def _hedefte(self, konum):
        """Konum hedef KAYNAK ağacında mı? Derleme dizinine göreli yol (../lib, ../kaynak/lib…) ya da mutlak yol olabilir;
        yolun içindeki lib/<dizin>/ ya da src/<dizin>/ kesimi alınır ve o dosyanın hedef kaynak ağacında GERÇEKTEN var olduğu
        denetlenir. Sistem kütüphanesi (/usr/lib/...) sayılmaz.
        (28 Kasım, Bench-v0: '../kaynak/lib/pfcp/build.c' tanınmıyordu; doğru bulgu K2c'de yanlış elendi.)"""
        import re as _re
        k = (konum or "").split(":")[0]
        if not k or k.startswith(("/usr/", "/lib/", "/lib64/")):
            return False
        m = None
        for m in _re.finditer(r"(?:^|/)((?:lib|src)/[\w.\-]+/[^:]+)", k):
            pass
        return bool(m) and os.path.isfile(os.path.join(self.kutu.kaynak, m.group(1)))

    def _kapilar(self, did):
        """Kayıttaki bir çökme/kilitlenme dizisini canlı kapılardan geçirir."""
        k = self.kutu.diziler[did]
        r = k["sonuc"]
        s = r.get("siniflandirma") or {}
        b = {"dizi_id": did, "durum": r["durum"], "siniflandirma": s, "dizi": k["dizi"], "asamalar": []}
        # K1c: taze süreçte iki kez yeniden oynat
        tekrar = [self.nf.dizi_calistir(k["dizi"], taze=True) for _ in range(2)]
        ayni = all(t["durum"] == r["durum"] and (t.get("siniflandirma") or {}).get("kaynak_konum") == s.get("kaynak_konum")
                   for t in tekrar)
        b["asamalar"].append({"K1c": "taze süreçte 2/2 yeniden üretildi" if ayni else
                              "yeniden üretilemedi: %s" % [t["durum"] for t in tekrar]})
        if not ayni:
            b["sonuc"] = "elendi:K1c"; return b
        # K2c
        if r["durum"] == "kilitlenme":
            b["sinif"] = "dos-kilitlenme"
            b["asamalar"].append({"K2c": "süreç yaşıyor ama Heartbeat'e yanıt vermiyor (kilitlenme)"})
        else:
            kat, konum = s.get("kategori"), s.get("kaynak_konum")
            if not self._hedefte(konum):
                b["sonuc"] = "elendi:K2c"; b["asamalar"].append({"K2c": "suçlu konum hedef kodda değil: %s" % konum}); return b
            if kat == "iddia-abort":
                kat = "uzaktan-dos"
            if kat not in ("bellek-guvenligi", "tanimsiz-davranis", "uzaktan-dos"):
                b["sonuc"] = "elendi:K2c"; b["asamalar"].append({"K2c": "sınıf dışı: %s" % kat}); return b
            b["sinif"] = kat
            giris = self.ork._ag_girisi(s.get("cerceveler"))
            b["asamalar"].append({"K2c": "%s, konum %s; ağ girişi: N4/UDP (yığında: %s)" % (kat, konum, giris or "aranamadı")})
        # D: bağımsız denetçi
        adimlar = "\n".join("  %d %s -> %s %s" % (a["adim"], a.get("sablon"), (a.get("yanit") or {}).get("ad"),
                                                  (a.get("yanit") or {}).get("cause_ad") or "") for a in r.get("adimlar", []))
        gorev = ("CANLI NF bulgusu (harness YOK): girdi, canlı Open5GS UPF'e N4/UDP üzerinden gönderilen PFCP mesaj dizisidir.\n"
                 "harness_sozlesmeye_uygun alanını şöyle yorumla: dizi, N4'e erişen bir eşin gönderebileceği mesajlardan "
                 "mı oluşuyor (3GPP'ye aykırı olsa bile)? UPF ağdan gelen her diziyi karşılamalıdır.\n"
                 "--- DİZİ (JSON) ---\n%s\n--- ADIM YANITLARI ---\n%s\n--- SÜREÇ DURUMU ---\n%s\n--- RAPOR ---\n%s\n"
                 "--- YIĞIN ---\n%s" % (json.dumps(k["dizi"], ensure_ascii=False)[:3000], adimlar, r["durum"],
                                       (r.get("ozet") or "")[:2500], "\n".join(s.get("cerceveler") or [])[:1200]))
        from fivegent.ajan.orkestrator import denetci_oyla
        dn = denetci_oyla(self.ork, gorev, n=int(self.kutu.profil.get("denetci_oy", 1)))
        b["asamalar"].append({"denetci": dn})
        alintilar = [a for a in (dn.get("alintilar") or []) if isinstance(a, dict)]
        sonuc = [self.kutu.alinti_dogrula(a.get("dosya", ""), a.get("satir"), a.get("metin", "")) for a in alintilar]
        tutmayan = [x[1] for x in sonuc if not x[0]]
        karar = dn.get("karar", "sonucsuz")
        if karar == "gercek" and (not alintilar or tutmayan):
            karar = "belirsiz"
            b["asamalar"].append({"D2": "alıntı denetimi BAŞARISIZ -> 'belirsiz' (%s)" % ("; ".join(tutmayan) or "alıntı yok")})
        else:
            b["asamalar"].append({"D2": "alıntılar: %d/%d doğrulandı" % (len(sonuc) - len(tutmayan), len(sonuc))})
        b["sonuc"] = "dogrulandi-yamasiz" if karar == "gercek" else "denetci:%s" % karar
        return b

    def calistir(self, odaklar):
        gorulen = set()
        for od in odaklar:
            once = set(self.kutu.diziler)
            if od == "assert":
                aciklama, secilen = assert_odagi(self.kutu.kaynak)
                self.defter.setdefault("assert_adaylari", [{k: a[k] for k in ("dosya", "satir", "islev", "kosul", "yol", "puan")}
                                                           for a in secilen])
            else:
                aciklama = ODAKLAR[od]
            gorev = "ODAK: %s\n%s\nBiçim için önce pfcp_rehberi'ne bak." % (od, aciklama)
            t = time.time()
            sonuc = self.ork.rol("durumcu", gorev) or {}
            yeni = [d for d in self.kutu.diziler if d not in once]
            self.defter["odaklar"][od] = {"dizi": len(yeni), "sure_sn": round(time.time() - t),
                                          "denemeler": sonuc.get("denemeler") or [], "ozet": sonuc.get("ozet"),
                                          "model_bulgular": sonuc.get("bulgular") or []}
            self.defter["denenen_dizi"] += len(yeni)
            # T: modelin özeti değil ARAÇ KAYDI esas — bu odakta çökme/kilitlenme veren her dizi kapılara girer
            for d in yeni:
                r = self.kutu.diziler[d]["sonuc"]
                if r["durum"] not in ("cokme", "kilitlenme"):
                    continue
                imza = (r["durum"], (r.get("siniflandirma") or {}).get("kaynak_konum"))
                if imza in gorulen:
                    continue
                gorulen.add(imza)
                b = self._kapilar(d)
                b["odak"] = od
                self.defter["bulgular"].append(b)
                self.ork.kaydet({"olay": "canli_bulgu", "bulgu": {k: v for k, v in b.items() if k != "dizi"}})
            self._mantik_kapilari(yeni, od)
            print("[%s] %d dizi, %d bulgu adayı (%.0f sn)" % (od, len(yeni), sum(1 for b in self.defter["bulgular"]
                                                                              if b.get("odak") == od), time.time() - t), flush=True)
            self._yaz()
        return self.defter

    def _mantik_kapilari(self, yeni, od):
        """Mantık kâhini ihlal bulduğu dizileri K1m kapısından geçirir (taze süreçte 2/2). Aynı kural kümesi bir kez."""
        kahin = getattr(self.kutu, "kahin", None)
        if kahin is None:
            return
        gorulen = self._mantik_gorulen
        for d in yeni:
            k = self.kutu.diziler[d]
            ihl = (k.get("mantik") or {}).get("ihlaller") or []
            imza = sorted({i["kural"] for i in ihl})
            if not ihl or imza in gorulen:
                continue
            gorulen.append(imza)
            b = mantik_kapisi(lambda x: self.nf.dizi_calistir(x, taze=True), k["dizi"], kahin, ilk=k["sonuc"], dizi_id=d,
                              varsayilan_cp=getattr(self.nf, "cp_adres", "127.0.0.8"))
            b["odak"], b["dizi"] = od, k["dizi"]
            self.defter.setdefault("mantik_bulgular", []).append(b)
            self.ork.kaydet({"olay": "mantik_bulgu", "bulgu": {x: v for x, v in b.items() if x != "dizi"}})

    def _yaz(self):
        json.dump(self.defter, open(os.path.join(self.ork.calisma, "canli.json"), "w"), ensure_ascii=False, indent=1)
        # Çöken/kilitlenen TÜM diziler (kapıya girsin girmesin): kıyasta düzeltme sonrası sürümde yeniden oynatılır (K1b).
        # Çökme girdisi niteliğinde olduğundan yalnız koşum dizininde kalır, depoya konmaz.
        cokenler = {d: {"dizi": v["dizi"], "durum": v["sonuc"]["durum"],
                        "konum": (v["sonuc"].get("siniflandirma") or {}).get("kaynak_konum")}
                    for d, v in self.kutu.diziler.items() if v["sonuc"]["durum"] in ("cokme", "kilitlenme")}
        json.dump(cokenler, open(os.path.join(self.ork.calisma, "cokme_dizileri.json"), "w"), ensure_ascii=False, indent=1)
        open(os.path.join(self.ork.calisma, "canli.md"), "w").write(defter_md(self.defter))


def defter_md(d):
    s = ["# 5GENT canlı lab — Open5GS UPF / N4 (PFCP) durumlu deneme", "",
         "Ortam: bu kum havuzu, 127.0.0.7:8805, ASan+UBSan derlemesi. Denenen dizi: %d" % d["denenen_dizi"], "",
         "## Odaklar (kapsama defteri — bulgu yoksa 'bulamadık', 'yok' değil)", ""]
    for od, o in d["odaklar"].items():
        s.append("- **%s**: %d dizi, %d sn. %s" % (od, o["dizi"], o["sure_sn"], (o.get("ozet") or "").replace("\n", " ")[:400]))
        for x in o["denemeler"][:12]:
            if isinstance(x, dict):
                s.append("  - %s %s — %s" % (x.get("dizi_id") or "", (x.get("hipotez") or "")[:160], (x.get("gozlem") or "")[:160]))
    if d.get("mantik_bulgular") is not None:
        s += ["", "## Mantık kâhini (kural ihlalleri; karar: taze süreçte 2/2 = bulundu)", ""]
        if not d["mantik_bulgular"]:
            s.append("Kural ihlali gözlenmedi (bu dizilerle; 'bulamadık', 'yok' değil).")
        for b in d["mantik_bulgular"]:
            s.append("### %s — %s (odak %s)" % (b["dizi_id"], b.get("karar"), b.get("odak")))
            for i in b.get("ihlaller") or (b.get("ilk") or {}).get("kahin", {}).get("ihlaller", []):
                s.append("- %s %s: %s" % (i["kural"], i["ad"], i["aciklama"]))
                s.append("  - atıf: %s" % "; ".join(i["atiflar"]))
            for a in b.get("asamalar", []):
                for k_, v in a.items():
                    s.append("- %s: %s" % (k_, v))
            s.append("")
    s += ["", "## Bulgular", ""]
    if not d["bulgular"]:
        s.append("Çökme ya da kilitlenme gözlenmedi (bu dizilerle).")
    for b in d["bulgular"]:
        s.append("### %s — %s (%s)" % (b["dizi_id"], b.get("sonuc"), b.get("sinif") or b["durum"]))
        s.append("Konum: `%s`, sınıf: %s" % ((b.get("siniflandirma") or {}).get("kaynak_konum"),
                                            (b.get("siniflandirma") or {}).get("hata_sinifi")))
        for a in b["asamalar"]:
            for k, v in a.items():
                if k == "denetci":
                    v = "%s — %s" % (v.get("karar"), (v.get("neden") or "")[:500])
                s.append("- %s: %s" % (k, v))
        s.append("")
    return "\n".join(s) + "\n"


def main():
    ap = argparse.ArgumentParser(description="5GENT canlı lab: durumlu saldırgan ajan + canlı kapılar (UPF/PFCP)")
    ap.add_argument("--profil", default=os.path.join(os.path.dirname(__file__), "..", "ajan", "profiller", "open5gs-ubsan.json"))
    ap.add_argument("--ikili", default=None, help="UPF ikilisi (varsayılan: profilin insa ağacındaki src/upf/open5gs-upfd)")
    ap.add_argument("--calisma", required=True)
    ap.add_argument("--odak", default="kimlik,sinir,sira,ie", help="kimlik,sinir,sira,ie,assert")
    ap.add_argument("--butce-token", type=int, default=0)
    ap.add_argument("--model", default=None); ap.add_argument("--model-denetci", default=None)
    ap.add_argument("--yedek-model", default="")
    ap.add_argument("--adim-butcesi", type=int, default=None, help="durumcu rolünün adım bütçesi (varsayılan 18)")
    ap.add_argument("--kaynak", default=None, help="okunacak kaynak ağacı (ikiliyle AYNI sürüm olmalı; kör denemede şart)")
    ap.add_argument("--ozel-odak", default=None, help="'ozel' odağının görev metni (ör. kıyasta kapsam ipucu)")
    ap.add_argument("--zaman", type=int, default=None, help="Recovery Time Stamp (eski sürümler 2^31 üstünde UBSan ile durur)")
    ap.add_argument("--adres", default="127.0.0.7"); ap.add_argument("--cp-adres", default="127.0.0.8")
    ap.add_argument("--metrik", type=int, default=9090); ap.add_argument("--tun", default="ogstun")
    ap.add_argument("--kapsam", action="store_true", help="--ikili kapsam ölçümlü derleme: kapsam geri bildirimini aç")
    ap.add_argument("--desen-araci", action="store_true", help="v0.2: ajana desen_tara aracını ver (yönlendirmeli toplu katalog)")
    ap.add_argument("--kapsam-dosyalar", default="src/upf,lib/pfcp", help="kapsam raporunun dosya/dizin süzgeci")
    ap.add_argument("--mantik", action="store_true", help="mantık kâhinini aç (fivegent/kahin; PFCP kuralları, K1m kapısı)")
    a = ap.parse_args()
    os.makedirs(a.calisma, exist_ok=True)
    if a.adim_butcesi:
        ROLLER["durumcu"]["butce"] = a.adim_butcesi
    if a.ozel_odak:
        ODAKLAR["ozel"] = a.ozel_odak
    profil = profil_yukle(a.profil)
    ikili = a.ikili or os.path.join(profil["insa"], "src", "upf", "open5gs-upfd")
    nf = CanliNF(ikili, os.path.join(a.calisma, "nf"), adres=a.adres, cp_adres=a.cp_adres, metrik=a.metrik, tun=a.tun)
    nf.zaman = a.zaman
    if a.kapsam:
        nf.kapsam_dizini = os.path.join(a.calisma, "kapsam_ham")
        os.makedirs(nf.kapsam_dizini, exist_ok=True)
        ROLLER["durumcu"] = dict(ROLLER["durumcu"], araclar=ROLLER["durumcu"]["araclar"] + ["kapsam_raporu"],
                                 sistem=ROLLER["durumcu"]["sistem"] + KAPSAM_EK)
    if a.mantik:
        ROLLER["durumcu"] = dict(ROLLER["durumcu"], sistem=ROLLER["durumcu"]["sistem"] + MANTIK_EK)
    if a.desen_araci:
        ROLLER["durumcu"] = dict(ROLLER["durumcu"], araclar=ROLLER["durumcu"]["araclar"] + ["desen_tara"],
                                 sistem=ROLLER["durumcu"]["sistem"] + DESEN_EK)
    butce = Butce(a.butce_token)
    yedek = [m for m in a.yedek_model.split(",") if m]
    ana = YedekliLLM([a.model or os.environ.get("FIVEGENT_MODEL_AD")] + yedek, butce=butce)
    den = YedekliLLM([a.model_denetci] + yedek, butce=butce) if a.model_denetci else ana
    llm = {r: ana for r in ROLLER}
    llm["denetci"] = den
    if a.kaynak:
        profil = dict(profil, kaynak=a.kaynak)
    kutu = LabKutusu(profil["kaynak"], profil["insa"], a.calisma, profil=profil, nf=nf,
                     kapsam_dosyalari=[x for x in a.kapsam_dosyalar.split(",") if x])
    if a.mantik:
        from fivegent.kahin.motor import Kahin
        kutu.kahin = Kahin(protokoller=["PFCP"])
    ork = Orkestrator(llm, kutu, a.calisma, butce=butce)
    ork.kaydet({"olay": "kosum_basla", "tur": "canli-lab", "profil": profil.get("ad"), "hedef": "upf/pfcp", "ikili": ikili,
                "odak": a.odak, "kapsam": bool(a.kapsam)})
    t = time.time()
    try:
        d = CanliOperasyon(ork, nf).calistir([x for x in a.odak.split(",") if x])
    finally:
        nf.durdur()
    print("canlı defter: %s (%.0f dk, %d token, %d dizi, %d bulgu adayı)" % (
        os.path.join(a.calisma, "canli.md"), (time.time() - t) / 60, butce.harcanan, d["denenen_dizi"], len(d["bulgular"])))


if __name__ == "__main__":
    main()
