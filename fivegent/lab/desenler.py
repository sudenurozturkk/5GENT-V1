"""Desen kataloğu (v0.1, modelsiz): iFinder'ın hata sınıflandırmasından (Absent / Malformed Field, Invalid State, Resource
Exhaustion, aralık dışı ve yinelenen kimlik) ve TS 29.244 IE tanımlarından türetilen, HEDEF SÜRÜMÜN kendi IE ağacına
TEKDÜZE uygulanan mutasyon desenleri.

IE ağacı (hangi gruplu IE hangi alt IE'leri taşıyabilir) hedef anlık görüntünün `lib/pfcp/message.c` tanımlayıcılarından
okunur; böylece desenler o sürümün gerçekten ayrıştırdığı IE'lere uygulanır (elle seçilmiş IE listesi yok).
Sayı sınırları `OGS_MAX_NUM_OF_*` tanımlarından okunur.

Desen sınıfları:
  eksik-govde      şablonda OLMAYAN isteğe bağlı alt IE'yi bayrak baytı var / gövde yok, kısa, en büyük değerle ekle
  sinir-disi-kimlik kural kimliklerine (…_id) 0, en büyük, yüksek bit; tanımsız kimliğe başvuru
  sayi-siniri      kural sayısı OGS_MAX_NUM_OF_X, +1, 2X+1 (ardından değişiklik ve silme: rapor/yanıt yolları)
  tanimsiz-basvuru N PDR, her biri tanımsız bir FAR/QER/URR kimliğine başvurur
  numaralandirma   tek baytlık ve bayraklı IE'lerin ilk baytı: 0..8, tek bitler, 0xff (gövdenin geri kalanı korunur)
  dns-etiketi      DNS kodlu alanlar (Network Instance, APN/DNN, FQDN Node ID): taşan etiket, boş etiket, 63+, 400 bayt
Her mutasyonlu mesajı yaşam döngüsünün geri kalanı izler (kurulum -> değişiklik -> silme), çünkü birçok hata kurulumda
değil, sonraki işleyicide (silme yanıtı, kullanım raporu) tetiklenir.

DÜRÜSTLÜK NOTU: Bu katalog 5GENT-Bench-v0 sonuçları görüldükten SONRA yazıldı. Desenler IE'lere tekdüze uygulanır ve hataya
özgü değer içermez, ama sınıf seçimi kümeden etkilenmiş olabilir; kıyastaki sonucu iyimser okunmalıdır. Tarafsız ölçüm
için kümenin dışındaki (sonraki) hatalar ve güncel sürüm kullanılmalıdır.
"""
import copy
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.lab import pfcp            # noqa: E402
from fivegent.lab import gtpu            # noqa: E402

TABLO = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pfcp_ie_tablo.json")))
MESAJ_DESC = {"assoc_setup": "pfcp_association_setup_request", "sess_est": "pfcp_session_establishment_request",
              "sess_mod": "pfcp_session_modification_request"}
DNS_ALANLARI = ("network_instance", "apn_dnn", "node_id", "smf_set_id", "fqdn")
_DESC = re.compile(r"ogs_tlv_desc_t\s+ogs_pfcp_(tlv|msg)_desc_(\w+)\s*=\s*\{\s*(OGS_TLV_\w+)\s*,\s*\"([^\"]*)\"\s*,"
                   r"(.*?)\{(.*?)\}\s*\}\s*;", re.S)


def tlv_agaci(kaynak):
    """Hedef sürümün message.c'sinden: {"ie": {ad: {"tip", "tur", "cocuk": [ad..]}}, "mesaj": {ad: [ad..]}}."""
    metin = open(os.path.join(kaynak, "lib", "pfcp", "message.c"), errors="replace").read()
    ie, mesaj = {}, {}
    for tur, ad, cins, _, _, govde in _DESC.findall(metin):
        cocuk = re.findall(r"&ogs_pfcp_tlv_desc_(\w+)", govde)
        if tur == "msg":
            mesaj[ad] = cocuk
        else:
            t = TABLO.get(ad) or {}
            ie[ad] = {"tip": t.get("tip"), "tur": cins.replace("OGS_TLV_", "").lower(), "uzunluk": t.get("uzunluk", 0),
                      "cocuk": cocuk}
    return {"ie": ie, "mesaj": mesaj}


def tuketilen(kaynak, dizinler=("src/upf", "lib/pfcp")):
    """Hedef kodun gerçekten OKUDUĞU IE'ler: `<ad>.presence` geçen alanlar (ör. create_urr->volume_threshold.presence).
    Yalnız genel TLV ayrıştırıcısından geçen (hiçbir işleyicinin bakmadığı) IE'ler eksik-govde deseninden çıkarılır:
    onların bozuk biçimini zaten modelsiz taban taraması (uzunluk/değer mutasyonları) dener. message.c üretilmiş koddur, sayılmaz."""
    ad = set()
    for d in dizinler:
        for kok, _, dosyalar in os.walk(os.path.join(kaynak, d)):
            for f in dosyalar:
                if f.endswith(".c") and f != "message.c":
                    # dizi IE'leri de: sdf_filter[i].presence (29 Kasım: yalnız (\w+)\.presence aranıyordu; SDF Filter gibi
                    # tekrarlanabilir IE'ler düşüyordu ve katalog P14/P17'yi bu yüzden kaçırdı)
                    ad |= set(re.findall(r"(\w+)(?:\[[^\]]*\])?\.presence", open(os.path.join(kok, f), errors="replace").read()))
    return ad


def sinirlar(kaynak):
    out = {}
    for f in ("lib/pfcp/ogs-pfcp.h", "lib/core/ogs-core.h", "lib/proto/types.h"):
        try:
            for k, v in re.findall(r"#define\s+OGS_MAX_NUM_OF_(\w+)\s+(\d+)", open(os.path.join(kaynak, f), errors="replace").read()):
                out.setdefault(k, int(v))
        except OSError:
            pass
    return out


def _ad(tip):
    return next((k for k, v in TABLO.items() if v["tip"] == tip), str(tip))


def _gruplar(ies, onek=()):
    """Şablondaki gruplu IE'ler: (yol, düğüm). Her düzeyde türün ilk geçtiği yer (pfcp._bul ile aynı)."""
    out, gorulen = [], set()
    for x in ies:
        if x["tip"] in gorulen or x.get("alt") is None:
            continue
        gorulen.add(x["tip"])
        y = list(onek) + [x["tip"]]
        out.append((y, x))
        out += _gruplar(x["alt"], y)
    return out


def _yapraklar(ies, onek=()):
    out, gorulen = [], set()
    for x in ies:
        if x["tip"] in gorulen:
            continue
        gorulen.add(x["tip"])
        y = list(onek) + [x["tip"]]
        if x.get("alt") is None:
            out.append((y, x))
        else:
            out += _yapraklar(x["alt"], y)
    return out


def _govdeler(d):
    """Eklenecek alt IE için gövde adayları (tür ve sabit uzunluğa göre; hataya özgü değer yok)."""
    n = int(d.get("uzunluk") or 0)
    tur = d.get("tur")
    if tur == "compound":
        return [None]                                   # boş gruplu IE
    if n:                                               # sabit uzunluklu tamsayı: kısa, en büyük, sıfır
        return [b"\x00" * (n - 1), b"\xff" * n, b"\x00" * n]
    # değişken uzunluklu (çoğu bayrak baytıyla başlar): boş, tek bayrak baytı (her bit), tümü bir
    return [b""] + [bytes([1 << b]) for b in range(8)] + [b"\xff"]


def _yasam(sess_param):
    return [{"sablon": "assoc_setup"},
            {"sablon": "sess_est", "parametre": dict({"cp_seid": 7, "ue_ip": "10.45.0.9"}, **sess_param)},
            {"sablon": "sess_mod"},
            {"sablon": "sess_del"}]


TEMEL = {"qer_sayisi": 1, "urr_sayisi": 1}          # QER/URR şablonda bulunsun: zenginleştirilecek gruplu IE'ler artar
_ADIM = {"assoc_setup": 0, "sess_est": 1, "sess_mod": 2}


def _mutasyonlu(mesaj, mut, param=None):
    d = _yasam(dict(TEMEL, **(param or {})))
    d[_ADIM[mesaj]]["mutasyon"] = mut
    return d


def eksik_govde(agac, okunan=None):
    out = []
    for mesaj, md in MESAJ_DESC.items():
        tip, ies = pfcp.sablon(mesaj, dict(TEMEL, cp_seid=7))
        hedefler = [([], {"tip": None, "alt": ies}, md, agac["mesaj"].get(md, []))]
        for yol, dugum in _gruplar(ies):
            ad = _ad(dugum["tip"])
            hedefler.append((yol, dugum, ad, (agac["ie"].get(ad) or {}).get("cocuk", [])))
        for yol, dugum, gad, cocuklar in hedefler:
            var = {x["tip"] for x in dugum["alt"]}
            for c in dict.fromkeys(cocuklar):
                d = agac["ie"].get(c) or {}
                if not d.get("tip") or d["tip"] in var or (okunan is not None and c not in okunan):
                    continue
                for g in _govdeler(d):
                    m = {"islem": "ie_ekle", "yol": yol, "tip": d["tip"]}
                    if g is None:
                        m["alt"] = []
                    else:
                        m["hex"] = g.hex()
                    out.append(("eksik-govde", "%s:%s+%s=%s" % (mesaj, gad, c, "grup" if g is None else "%dB:%s" % (len(g), g[:2].hex())),
                                _mutasyonlu(mesaj, [m])))
    return out


def sinir_disi_kimlik(agac):
    out = []
    for mesaj in MESAJ_DESC:
        tip, ies = pfcp.sablon(mesaj, dict(TEMEL, cp_seid=7))
        for yol, x in _yapraklar(ies):
            ad = _ad(x["tip"])
            if not ad.endswith("_id") or ad in ("node_id",):
                continue
            n = len(x["deger"])
            for v in sorted({0, (1 << (8 * n)) - 1, 1 << (8 * n - 1), (1 << (8 * n - 1)) - 1, 2}):
                out.append(("sinir-disi-kimlik", "%s:%s=%x" % (mesaj, "/".join(_ad(t) for t in yol), v),
                            _mutasyonlu(mesaj, [{"islem": "ie_deger", "yol": yol, "hex": v.to_bytes(n, "big").hex()}])))
    return out


def sayi_siniri(sinir):
    out = []
    for kural, param in (("PDR", "kural_sayisi"), ("URR", "urr_sayisi"), ("QER", "qer_sayisi")):
        m = sinir.get(kural)
        if not m:
            continue
        for n in sorted({m, m + 1, 2 * m + 1}):
            d = _yasam(dict(TEMEL, **{param: n}))
            out.append(("sayi-siniri", "%s_sayisi=%d (OGS_MAX_NUM_OF_%s=%d)" % (kural.lower(), n, kural, m), d))
    return out


def tanimsiz_basvuru(sinir):
    out = []
    for kural in ("far_id", "qer_id", "urr_id"):
        m = sinir.get(kural.split("_")[0].upper(), 4)
        for n in sorted({1, m + 2}):
            ekle = []
            for k in range(n):
                alt = [{"tip": "pdr_id", "hex": struct.pack("!H", 100 + k).hex()},
                       {"tip": "precedence", "hex": "000000ff"},
                       {"tip": "pdi", "alt": [{"tip": "source_interface", "hex": "00"}]},
                       {"tip": "far_id", "hex": struct.pack("!I", 1).hex()}]
                if kural == "far_id":
                    alt[3] = {"tip": "far_id", "hex": struct.pack("!I", 5000 + k).hex()}
                else:
                    alt.append({"tip": kural, "hex": struct.pack("!I", 5000 + k).hex()})
                ekle.append({"islem": "ie_ekle", "yol": [], "tip": "create_pdr", "alt": alt})
            out.append(("tanimsiz-basvuru", "sess_est:%d PDR -> tanımsız %s" % (n, kural), _mutasyonlu("sess_est", ekle)))
    return out


def numaralandirma():
    out = []
    for mesaj in MESAJ_DESC:
        tip, ies = pfcp.sablon(mesaj, dict(TEMEL, cp_seid=7))
        for yol, x in _yapraklar(ies):
            ad = _ad(x["tip"])
            v = x["deger"]
            if not v or ad.endswith("_id") or ad in ("recovery_time_stamp", "precedence"):
                continue
            n = int((TABLO.get(ad) or {}).get("uzunluk") or 0)
            if n and n > 2:                             # çok baytlı sabit tamsayı (sayaç/zaman): numaralandırma değil
                continue
            for b in sorted(set(range(9)) | {0x10, 0x20, 0x40, 0x80, 0xff}):
                if b == v[0]:
                    continue
                out.append(("numaralandirma", "%s:%s[0]=%02x" % (mesaj, "/".join(_ad(t) for t in yol), b),
                            _mutasyonlu(mesaj, [{"islem": "ie_deger", "yol": yol, "hex": (bytes([b]) + v[1:]).hex()}])))
    return out


def dns_etiketi():
    govde = {"tasan": b"\x3finternet", "bos-etiket": b"\x00\x08internet", "sifir-sonda": b"\x08internet\x00\x00",
             "64-etiket": b"\x40" + b"a" * 64, "400-bayt": (b"\x3f" + b"a" * 63) * 6 + b"\x10" + b"a" * 16}
    out = []
    for mesaj in MESAJ_DESC:
        tip, ies = pfcp.sablon(mesaj, dict(TEMEL, cp_seid=7))
        for yol, x in _yapraklar(ies):
            ad = _ad(x["tip"])
            if ad not in DNS_ALANLARI:
                continue
            for k, g in govde.items():
                if ad == "node_id":
                    g = b"\x02" + g                     # Node ID türü 2 = FQDN
                out.append(("dns-etiketi", "%s:%s=%s" % (mesaj, "/".join(_ad(t) for t in yol), k),
                            _mutasyonlu(mesaj, [{"islem": "ie_deger", "yol": yol, "hex": g.hex()}])))
    return out


def kisa_deger():
    """Şablonda VAR olan yaprak IE'lerin gövdesini kısalt (1 bayt ve bir bayt eksik): iFinder 'Malformed Field'in var olan
    alana uygulanmış hali. 28 Kasım: katalog P08'i (Create QER içinde 1 baytlık MBR) kaçırdı; eksik-govde yalnız şablonda
    OLMAYAN IE'leri ekliyordu, var olanı kısaltan sınıf yoktu."""
    out = []
    for mesaj in MESAJ_DESC:
        tip, ies = pfcp.sablon(mesaj, dict(TEMEL, cp_seid=7))
        for yol, x in _yapraklar(ies):
            v = x["deger"]
            if len(v) < 2:
                continue
            for g in sorted({v[:1], v[:-1]}, key=len):
                out.append(("kisa-deger", "%s:%s=%dB" % (mesaj, "/".join(_ad(t) for t in yol), len(g)),
                            _mutasyonlu(mesaj, [{"islem": "ie_deger", "yol": yol, "hex": g.hex()}])))
    return out


def _sdf_pdi(fd=b"permit out ip from any to assigned"):
    return {"islem": "ie_ekle", "yol": ["create_pdr", "pdi"], "tip": "sdf_filter",
            "hex": (bytes([1, 0]) + len(fd).to_bytes(2, "big") + fd).hex()}


AKIS_ORNEKLERI = (b"permit out ip from any to assigned", b"permit out 17 from 10.0.0.1/32 1000-2000 to assigned 53")


def metin_dilbilgisi():
    """Dilbilgisiyle ayrıştırılan metin IE'leri (SDF Filter akış tanımı, IPFW kuralı): geçerli bir örneğin SÖZCÜK düzeyinde
    kısaltmaları, sözcük düşürmeleri ve sözcük değiştirmeleri. kisa_deger'in bayt yerine sözcük sınırında uygulanmış hali.
    DÜRÜSTLÜK: 29 Kasım'da P17 (yalnız "permit" akış tanımı) bilindikten sonra eklendi. P17'de yeniden bulma KÖR DEĞİL;
    sınıfın değeri başka sürümlerde / başka metin IE'lerinde ölçülmeli."""
    out, goruldu = [], set()
    degistir = {b"permit": (b"deny", b"PERMIT", b""), b"out": (b"in", b"both"), b"ip": (b"256", b"-1", b"tcp"),
                b"from": (b"to",), b"to": (b"from",), b"any": (b"10.0.0.1/33", b"::1/129", b"300.1.1.1", b"!"),
                b"assigned": (b"any", b"10.0.0.0/0"), b"1000-2000": (b"2000-1000", b"0-65536", b"-", b"1000-"),
                b"53": (b"65536", b"0", b"53,"), b"17": (b"0", b"255", b"256")}
    for ornek in AKIS_ORNEKLERI:
        s = ornek.split(b" ")
        adaylar = [b" ".join(s[:k]) for k in range(len(s))]                          # önek kısaltmaları ("permit", ...)
        adaylar += [b" ".join(s[:i] + s[i + 1:]) for i in range(len(s))]               # tek sözcük düşürme
        adaylar += [b" ".join(s[:i] + [y] + s[i + 1:]) for i, x in enumerate(s) for y in degistir.get(x, ())]
        adaylar += [ornek + b" ", b" " + ornek, ornek.replace(b" ", b"  "), ornek + b" " + s[-1]]
        for fd in adaylar:
            if fd in goruldu or fd == ornek:
                continue
            goruldu.add(fd)
            out.append(("metin-dilbilgisi", "sess_est:pdi/sdf_filter=%r" % fd.decode(errors="replace")[:60],
                        _mutasyonlu("sess_est", [_sdf_pdi(fd)])))
    return out


def kullanici_duzlemi():
    """GTP-U (N3) desenleri: kurulumdan sonra kullanıcı düzlemi yolları. Sınıflar: bozuk iç başlık (IPv4/IPv6 alanları,
    kesik paket), GTP-U başlığı (uzunluk, tür), Error Indication (kısa / bozuk IE), zorunlu IE'si eksik kural + G-PDU
    (iFinder 'Absent Field' kullanıcı düzlemine taşınmış hali). Her biri hem düz hem SDF filtreli PDR ile denenir."""
    out = []
    kur = [{"sablon": "assoc_setup"}, {"sablon": "sess_est", "parametre": {"cp_seid": 7}}]
    ic = []
    for alan in ({"plen": 0}, {"plen": 0, "nxt": 0}, {"plen": 0, "nxt": 6}, {"plen": 0xffff}, {"nxt": 0}, {"nxt": 43}, {"nxt": 60}, {"nxt": 59}):
        ic.append(("ipv6:%s" % alan, {"tur": "gpdu", "ic": "ipv6", "ic_alan": alan}))
    for alan in ({"uzunluk": 0}, {"uzunluk": 0xffff}, {"proto": 6}, {"proto": 1}, {"proto": 0}):
        ic.append(("ipv4:%s" % alan, {"tur": "gpdu", "ic": "ipv4", "ic_alan": alan}))
    ic += [("ihl0", {"tur": "gpdu", "ic_hex": "40" + "00" * 19}), ("ip-surum-0", {"tur": "gpdu", "ic_hex": "00" * 20}),
           ("tek-bayt", {"tur": "gpdu", "ic_hex": "45"}), ("bos-ic", {"tur": "gpdu", "ic": "yok", "yuk_hex": ""}),
           ("ipv6-kesik", {"tur": "gpdu", "ic_hex": "60000000"})]
    for ad, p in ic:
        for sdf in (False, True):
            d = copy.deepcopy(kur)
            if sdf:
                d[1]["mutasyon"] = [_sdf_pdi()]
            out.append(("kullanici-duzlemi", "gpdu:%s%s" % (ad, "+sdf" if sdf else ""), d + [{"sablon": "gtpu", "parametre": p}]))
    for ad, p in (("uzunluk-asiri", {"tur": "gpdu", "uzunluk_zorla": 0xffff}), ("uzunluk-0", {"tur": "gpdu", "uzunluk_zorla": 0}),
                  ("echo-uzunluk", {"tur": "echo", "uzunluk_zorla": 40}), ("bilinmeyen-tur", {"tur": "ham", "gtp_tur": 31, "ham_hex": "00"}),
                  ("son-isaret", {"tur": "ham", "gtp_tur": 254, "ham_hex": ""}),
                  ("hata-gostergesi-bos", {"tur": "ham", "gtp_tur": 26, "ham_hex": ""}),
                  ("hata-gostergesi-kisa", {"tur": "ham", "gtp_tur": 26, "ham_hex": "10"}),
                  ("hata-gostergesi-v6", {"tur": "hata_gostergesi", "es_adresi": "::1"}),
                  ("hata-gostergesi-adres-uzunlugu", {"tur": "ham", "gtp_tur": 26, "ham_hex": "100000000185ffff7f000007"})):
        out.append(("kullanici-duzlemi", "gtp:%s" % ad, copy.deepcopy(kur) + [{"sablon": "gtpu", "parametre": p}]))
    # zorunlu IE'si eksik İKİNCİ PDR + ona G-PDU (kabul edilen eksik kural hızlı yolda kullanılırsa)
    for sil in ("far_id", "precedence", "pdi", "outer_header_removal"):
        alt = [{"tip": "pdr_id", "hex": "0002"}, {"tip": "precedence", "hex": "00000080"},
               {"tip": "pdi", "alt": [{"tip": "source_interface", "hex": "00"}, {"tip": "f_teid", "hex": "05"},
                                      {"tip": "network_instance", "hex": "08696e7465726e6574"}, {"tip": "ue_ip_address", "hex": "060a2d0003"}]},
               {"tip": "outer_header_removal", "hex": "00"}, {"tip": "far_id", "hex": "00000001"}]
        alt = [x for x in alt if x["tip"] != sil]
        d = copy.deepcopy(kur)
        d[1]["mutasyon"] = [{"islem": "ie_ekle", "yol": [], "tip": "create_pdr", "alt": alt}]
        out.append(("kullanici-duzlemi", "eksik-kural:%s+gpdu" % sil,
                    d + [{"sablon": "gtpu", "parametre": {"tur": "gpdu", "teid_pdr": 2, "ic_kaynak": "10.45.0.3"}}]))
    return out


SINIFLAR = ("eksik-govde", "sinir-disi-kimlik", "sayi-siniri", "tanimsiz-basvuru", "numaralandirma", "dns-etiketi")
# v0.1b: kullanıcı düzlemi (GTP-U). Ayrı tutuldu: v0.1 desen kıyası (6 sınıf) koşarken katalog değişmesin.
SINIFLAR_TUM = SINIFLAR + ("kullanici-duzlemi", "kisa-deger", "metin-dilbilgisi")


def katalog(kaynak, siniflar=SINIFLAR):
    """(sınıf, ad, dizi) listesi; sınıflar arasında sırayla harmanlanır (bir üst sınırla kesilse de her sınıf denenir)."""
    agac, sinir, okunan = tlv_agaci(kaynak), sinirlar(kaynak), tuketilen(kaynak)
    gruplar = {"eksik-govde": lambda: eksik_govde(agac, okunan), "sinir-disi-kimlik": lambda: sinir_disi_kimlik(agac),
               "sayi-siniri": lambda: sayi_siniri(sinir), "tanimsiz-basvuru": lambda: tanimsiz_basvuru(sinir),
               "numaralandirma": numaralandirma, "dns-etiketi": dns_etiketi, "kullanici-duzlemi": kullanici_duzlemi, "kisa-deger": kisa_deger,
               "metin-dilbilgisi": metin_dilbilgisi}
    listeler = [gruplar[s]() for s in siniflar]
    out = []
    for i in range(max(len(l) for l in listeler)):
        for l in listeler:
            if i < len(l):
                out.append(l[i])
    # kodlanamayan diziler (şablonla uyuşmayan yol) baştan elenir
    temiz = []
    for s, ad, d in out:
        try:
            for j, a in enumerate(d):
                if a.get("sablon") == "gtpu":
                    gtpu.kodla(a.get("parametre"), oturum_teid=1)
                else:
                    pfcp.adim_kodla(a, j + 1, {"up_seid": 1})
            temiz.append((s, ad, d))
        except (ValueError, KeyError, struct.error):
            pass
    return temiz


if __name__ == "__main__":
    import collections
    k = katalog(sys.argv[1])
    print(len(k), dict(collections.Counter(s for s, _, _ in k)))
    for s, ad, _ in k[:12]:
        print(" ", s, ad)
