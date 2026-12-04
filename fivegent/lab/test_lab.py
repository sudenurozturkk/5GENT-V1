#!/usr/bin/env python3
"""Canlı lab testleri: PFCP kodlayıcı/mutasyonlar, durumlu tarama üreteci, canlı kapılar (sahte NF + sahte LLM ile),
ve — derleme ağacı varsa — gerçek ASan+UBSan'lı UPF ile geçerli yaşam döngüsü.
Gerçek UPF yoksa ya da 127.0.0.7:8805 meşgulse ilgili kısım ATLANIR (atlandığı açıkça yazılır)."""
import copy
import os
import socket
import struct
import sys
import tempfile

_KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, _KOK)
sys.path.insert(0, os.path.join(_KOK, "fivegent", "ajan", "testler"))
from test_ajan import ONAY, SahteLLM, cagri, kaynak_agaci   # noqa: E402
import test_ajan                                             # noqa: E402
from fivegent.lab import pfcp, durumlu_tarama                  # noqa: E402
from fivegent.lab.canli_operasyon import LabKutusu, CanliOperasyon  # noqa: E402
from fivegent.ajan.orkestrator import Orkestrator              # noqa: E402

UPF = "/tmp/open5gs_fuzz_build/open5gs/build_ubsan/src/upf/open5gs-upfd"


def test_kodlayici():
    print("\n[L1] PFCP kodlayıcı / çözücü / mutasyonlar")
    tip, ies = pfcp.sablon("sess_est", {"cp_seid": 7})
    v = pfcp.mesaj_kodla(tip, ies, 5, seid=0)
    ONAY(v[0] == 0x21 and v[1] == 50 and struct.unpack("!H", v[2:4])[0] == len(v) - 4, "başlık: S bayrağı, tür, uzunluk")
    ONAY(pfcp.baslik_seq(v) == (50, 5), "sıra numarası çözümü (SEID'li başlık)")
    ONAY(pfcp.baslik_seq(pfcp.mesaj_kodla(1, [], 9)) == (1, 9), "sıra numarası çözümü (SEID'siz başlık)")
    far = [x for x in pfcp.ie_coz(v[16:]) if x["tip"] == pfcp.IE["create_far"]][0]
    aa = [x for x in far["alt"] if x["tip"] == pfcp.IE["apply_action"]][0]
    ONAY(len(aa["deger"]) == 2, "Apply Action 2 bayt (Open5GS UINT16 bekler; 1 bayt reddedilir)")
    m = copy.deepcopy(ies)
    pfcp.mutasyon_uygula(m, {"islem": "ie_sil", "yol": [1, 56]})
    ONAY(56 not in [x["tip"] for x in m[2]["alt"]], "ie_sil iç içe yolda")
    m = copy.deepcopy(ies)
    pfcp.mutasyon_uygula(m, {"islem": "uzunluk_boz", "yol": [57], "uzunluk": 40})
    ONAY(struct.unpack("!HH", pfcp.ie_kodla(m[1])[:4]) == (57, 40), "uzunluk_boz başlığa yazar, gövde aynı")
    m = copy.deepcopy(ies)
    pfcp.mutasyon_uygula(m, {"islem": "ie_ekle", "yol": [], "tip": 16, "alt": [{"tip": 108, "hex": "00000009"}], "tekrar": 3})
    ONAY([x["tip"] for x in m].count(16) == 3 and m[-1]["alt"][0]["deger"] == b"\x00\x00\x00\x09", "ie_ekle gruplu + tekrar")
    t, n3 = pfcp.sablon("sess_est", {"kural_sayisi": 3})
    ONAY([x["tip"] for x in n3].count(1) == 3 and [x["tip"] for x in n3].count(3) == 3, "kural_sayisi: N PDR + N FAR")
    t, md = pfcp.sablon("sess_mod", {"kaldir_pdr": [4], "yeni_pdr": [9]})
    ONAY([x["tip"] for x in md] == [10, 15, 1], "sess_mod: Update FAR + Remove PDR + Create PDR")
    k = pfcp.adim_kodla({"sablon": "sess_est", "kes": 20}, 1, {})
    ONAY(len(k) == 20, "kes")
    hatali = False
    try:
        pfcp.mutasyon_uygula(copy.deepcopy(ies), {"islem": "ie_sil", "yol": [999]})
    except ValueError:
        hatali = True
    ONAY(hatali, "olmayan yol açık hata verir (sessizce geçmez)")
    ONAY(pfcp.tip_coz("qer_id") == 109 and pfcp.tip_coz("7") == 7 and len(pfcp.TABLO) > 350,
         "IE adı/numarası çözümü; tam tablo Open5GS tanımlarından (%d IE)" % len(pfcp.TABLO))
    t, q = pfcp.sablon("sess_est", {"qer_sayisi": 2, "urr_sayisi": 1})
    ONAY([x["tip"] for x in q].count(7) == 2 and [x["tip"] for x in q].count(6) == 1 and
         109 in [x["tip"] for x in q[2]["alt"]], "sess_est: QER/URR + ilk PDR'dan başvuru")
    m = copy.deepcopy(ies)
    pfcp.mutasyon_uygula(m, {"islem": "ie_sil", "yol": ["create_pdr", "pdr_id"]})
    ONAY(56 not in [x["tip"] for x in m[2]["alt"]], "mutasyon yolu IE adlarıyla")
    t, o = pfcp.sablon("sess_est", {"ohc_ip": "127.0.0.99"})
    far = [x for x in o if x["tip"] == 3][0]
    fp = [x for x in far["alt"] if x["tip"] == 4][0]
    ohc = [x for x in fp["alt"] if x["tip"] == 84][0]["deger"]
    ONAY(ohc[:2] == b"\x01\x00" and len(ohc) == 10, "Outer Header Creation (GTP-U/IPv4: açıklama + TEID + adres)")
    t, o6 = pfcp.sablon("sess_mod", {"ohc_ip": "::1"})
    ufp = [x for x in o6[0]["alt"] if x["tip"] == pfcp.IE["update_forwarding_parameters"]]
    ONAY(ufp and len([x for x in ufp[0]["alt"] if x["tip"] == 84][0]["deger"]) == 22, "Update FAR: IPv6 OHC (22 bayt)")
    l = durumlu_tarama.diziler()
    ONAY(len(l) > 100 and len({a for a, _ in l}) == len(l), "durumlu tarama: %d benzersiz dizi" % len(l))


def test_assert_haritasi():
    print("\n[L4] assert haritası (modelsiz)")
    from fivegent.lab import assert_haritasi
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "src", "nf"))
        open(os.path.join(d, "src", "nf", "h.c"), "w").write(
            "int nf_handle_req(msg_t *req)\n{\n    ogs_assert(req);\n    yardimci(req->len);\n    return 0;\n}\n\n"
            "static void yardimci(int len)\n{\n    ogs_assert(len < 16);\n}\n\n"
            "void kopuk(int x)\n{\n    ogs_assert(x->type == 1);\n}\n")
        h = assert_haritasi.harita(d, ["src/nf"], [r"nf_handle_\w+"])
        a = {x["islev"] + ":" + x["kosul"]: x for x in h["assertler"]}
        ONAY(h["assert_sayisi"] == 3, "3 assert bulundu")
        ONAY(a["yardimci:len < 16"]["erisilebilir"] and a["yardimci:len < 16"]["yol"] == ["nf_handle_req", "yardimci"] and
             a["yardimci:len < 16"]["satir"] == 10, "girişten çağrı yoluyla erişilebilir assert ve doğru satır")
        ONAY(a["nf_handle_req:req"]["parametre_onkosulu"], "yalın parametre ön koşulu işaretlendi")
        ONAY(not a["kopuk:x->type == 1"]["erisilebilir"], "girişten erişilmeyen işlev 'erişilemez' (kesin güvenli değil)")
        ONAY(h["assertler"][0]["islev"] == "yardimci", "sıralama: erişilebilir + veri bağımlı önde")


class SahteNF:
    """Senaryo NF'i: dizi_calistir için sıradaki sonuçları döndürür."""
    def __init__(self, sonuclar):
        self.sonuclar = list(sonuclar); self.cagri = 0

    def dizi_calistir(self, dizi, taze=True):
        self.cagri += 1
        return copy.deepcopy(self.sonuclar.pop(0) if self.sonuclar else {"durum": "temiz", "adimlar": []})


COKME = {"durum": "cokme", "adimlar": [{"adim": 0, "sablon": "sess_est", "yanit": {"ad": "yok"}}],
         "siniflandirma": {"hata_sinifi": "iddia-abort", "kategori": "iddia-abort",
                           "kaynak_konum": "../lib/pfcp/context.c:999", "cerceveler": ["ogs_pfcp_handle_create_pdr", "upf_n4_handle_session_establishment_request"]},
         "ozet": "FATAL: ogs_pfcp_handle_create_pdr: Assertion `x' failed. (../lib/pfcp/context.c:999)"}


def _ork(d, nf, llm_yanitlari, den_yanitlari):
    kaynak_agaci(d)
    os.makedirs(os.path.join(d, "lib", "pfcp"))
    open(os.path.join(d, "lib", "pfcp", "context.c"), "w").write("void g(void)\n{\n    ogs_assert(pdr);\n}\n")
    prof = {"ad": "t", "aciklama": "t", "giris_noktalari": "", "harness_basliklari": [], "hedef_dizinler": ["lib", "src"],
            "giris_islevleri": ["upf_.*handle_"]}
    k = LabKutusu(d, d, os.path.join(d, "cal"), nf=nf)
    k.profil = dict(k.profil, **prof)
    llm = {"durumcu": SahteLLM(llm_yanitlari), "denetci": SahteLLM(den_yanitlari)}
    return Orkestrator(llm, k, os.path.join(d, "cal")), k


def test_kapilar():
    print("\n[L2] canlı kapılar (sahte NF + sahte model)")
    den_gercek = [cagri("sonuc_bildir", {"karar": "gercek", "neden": "assert ağdan tetikleniyor", "harness_sozlesmeye_uygun": True,
                                         "etki_erisim": "dos", "alintilar": [{"dosya": "lib/pfcp/context.c", "satir": 3,
                                                                               "metin": "ogs_assert(pdr);"}]})]
    dizi = [{"sablon": "assoc_setup"}, {"sablon": "sess_est", "mutasyon": {"islem": "ie_sil", "yol": [1, 56]}}]
    durumcu = [cagri("canli_dizi_dene", {"dizi": dizi, "not": "pdr id yok"}),
               cagri("sonuc_bildir", {"denemeler": [{"hipotez": "x"}], "bulgular": [], "ozet": "bulamadım"})]
    with tempfile.TemporaryDirectory() as d:
        ork, k = _ork(d, SahteNF([COKME, COKME, COKME]), durumcu, den_gercek)
        defter = CanliOperasyon(ork, k.nf).calistir(["kimlik"])
        b = defter["bulgular"]
        ONAY(isinstance(k.diziler["d1"]["dizi"][1]["mutasyon"], list), "tekil mutasyon nesnesi listeye çevrildi")
        ONAY(len(b) == 1, "T: model 'bulamadım' dese de araç kaydındaki çökme kapılara girdi")
        ONAY(b and k.nf.cagri == 3, "K1c: dizi taze süreçte 2 kez yeniden oynatıldı")
        ONAY(b and b[0].get("sinif") == "uzaktan-dos", "K2c: hedef koddaki assert -> uzaktan DoS sınıfı")
        ONAY(b and b[0]["sonuc"] == "dogrulandi-yamasiz", "denetçi + D2 alıntı doğrulaması -> doğrulandı")
        ONAY(os.path.exists(os.path.join(d, "cal", "canli.md")), "canlı defter yazıldı")
    with tempfile.TemporaryDirectory() as d:
        ork, k = _ork(d, SahteNF([COKME, {"durum": "temiz", "adimlar": []}, COKME]),
                      copy.deepcopy(durumcu), copy.deepcopy(den_gercek))
        b = CanliOperasyon(ork, k.nf).calistir(["kimlik"])["bulgular"]
        ONAY(b and b[0]["sonuc"] == "elendi:K1c", "K1c: tekrarlanamayan çökme elendi")
    dis = copy.deepcopy(COKME); dis["siniflandirma"]["kaynak_konum"] = "/usr/lib/libc.so.6"
    with tempfile.TemporaryDirectory() as d:
        ork, k = _ork(d, SahteNF([dis, dis, dis]), copy.deepcopy(durumcu), copy.deepcopy(den_gercek))
        b = CanliOperasyon(ork, k.nf).calistir(["kimlik"])["bulgular"]
        ONAY(b and b[0]["sonuc"] == "elendi:K2c", "K2c: hedef kod dışı konum elendi")
        op = CanliOperasyon(ork, k.nf)
        ONAY(op._hedefte("../kaynak/lib/pfcp/context.c:3:1") and op._hedefte(os.path.join(d, "lib", "pfcp", "context.c") + ":3") and
             op._hedefte("../lib/pfcp/context.c:3"), "K2c: kardeş derleme dizinli göreli yol (../kaynak/lib/…) tanınıyor (Bench-v0 dersi)")
        ONAY(not op._hedefte("../kaynak/lib/pfcp/olmayan.c:3") and not op._hedefte("/usr/lib/x86_64-linux-gnu/libc.so.6"),
             "K2c: kaynakta olmayan dosya ve sistem kütüphanesi hedef sayılmıyor")
    uydurma = [cagri("sonuc_bildir", {"karar": "gercek", "neden": "x", "harness_sozlesmeye_uygun": True, "etki_erisim": "dos",
                                      "alintilar": [{"dosya": "lib/pfcp/context.c", "satir": 3, "metin": "ogs_assert(far);"}]})]
    with tempfile.TemporaryDirectory() as d:
        ork, k = _ork(d, SahteNF([COKME, COKME, COKME]), copy.deepcopy(durumcu), uydurma)
        b = CanliOperasyon(ork, k.nf).calistir(["kimlik"])["bulgular"]
        ONAY(b and b[0]["sonuc"] == "denetci:belirsiz", "D2: tutmayan alıntı 'gercek'i 'belirsiz'e düşürdü")
    with tempfile.TemporaryDirectory() as d:
        ork, k = _ork(d, SahteNF([]), [cagri("canli_dizi_dene", {"dizi": "bozuk"}),
                                       cagri("sonuc_bildir", {"denemeler": [], "bulgular": [], "ozet": ""})], [])
        CanliOperasyon(ork, k.nf).calistir(["sira"])
        ONAY(not k.diziler, "geçersiz dizi reddedildi, NF'e gitmedi")


def test_oylama():
    print("\n[L5] denetçi oylaması ve bağlam sıkıştırma")
    from fivegent.ajan.orkestrator import denetci_oyla, _sikistir
    def ork_(yanitlar):
        d = tempfile.mkdtemp()
        ork, k = _ork(d, SahteNF([]), [], [])
        ork.llm_rol["denetci"] = SahteLLM([cagri("sonuc_bildir", {"karar": x, "neden": "-", "harness_sozlesmeye_uygun": True,
                                                                   "etki_erisim": "dos", "alintilar": []}) for x in yanitlar])
        return ork
    o = ork_(["gercek", "gercek", "yanlis-alarm"])
    r = denetci_oyla(o, "g", 3)
    ONAY(r["karar"] == "gercek" and r["oylar"] == ["gercek", "gercek"], "iki aynı oy: erken durur, karar gercek")
    r = denetci_oyla(ork_(["gercek", "yanlis-alarm", "yanlis-alarm"]), "g", 3)
    ONAY(r["karar"] == "yanlis-alarm" and len(r["oylar"]) == 3, "1'e 2: çoğunluk yanlis-alarm")
    r = denetci_oyla(ork_(["gercek", "yanlis-alarm", "belirsiz"]), "g", 3)
    ONAY(r["karar"] == "belirsiz", "üç farklı oy: belirsiz")
    m = [{"role": "system", "content": "s"}] + [{"role": "tool", "content": "x" * 2000} for _ in range(10)]
    k = _sikistir(m)
    ONAY(all(len(x["content"]) < 800 for x in k[1:5]) and all(len(x["content"]) == 2000 for x in k[5:]) and len(m[1]["content"]) == 2000,
         "bağlam sıkıştırma: eski 4 araç çıktısı kısaltıldı, son 6 tam; asıl liste değişmedi")


def _port_bos(adres, port):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.bind((adres, port)); return True
    except OSError:
        return False
    finally:
        s.close()


def test_gercek_upf():
    print("\n[L3] gerçek UPF (ASan+UBSan): geçerli yaşam döngüsü ve red yolları")
    if not os.path.exists(UPF):
        print("  [ATLANDI] UPF ikilisi yok"); return
    if not (_port_bos("127.0.0.27", 8805) and _port_bos("127.0.0.28", 8805)):
        print("  [ATLANDI] 127.0.0.27/28:8805 meşgul"); return
    from fivegent.lab.nf import CanliNF
    with tempfile.TemporaryDirectory() as d:
        nf = CanliNF(UPF, d, adres="127.0.0.27", cp_adres="127.0.0.28", metrik=19090, tun="ogstun9")
        try:
            r = nf.dizi_calistir(durumlu_tarama.YASAM)
            causes = [(a.get("yanit") or {}).get("cause") for a in r.get("adimlar", [])]
            ONAY(r["durum"] == "temiz" and causes == [1, 1, 1, 1], "assoc/est/mod/del: hepsi Request accepted (%s)" % causes)
            r = nf.dizi_calistir([durumlu_tarama.YASAM[0], durumlu_tarama.YASAM[2]], taze=False)
            ONAY((r["adimlar"][1].get("yanit") or {}).get("cause") == 65, "oturumsuz değişiklik: Session context not found")
            r = nf.dizi_calistir([durumlu_tarama.YASAM[0], {"sablon": "sess_est", "kes": 40}, {"sablon": "heartbeat"}], taze=False)
            ONAY(r["durum"] == "temiz" and (r["adimlar"][2].get("yanit") or {}).get("ad") == "Heartbeat Response",
                 "kesik mesajdan sonra süreç sağlıklı (Heartbeat yanıtı)")
            r = nf.dizi_calistir([durumlu_tarama.YASAM[0], {"sablon": "sess_est", "parametre": {"cp_seid": 9, "qer_sayisi": 1, "urr_sayisi": 1}}])
            up = (r["adimlar"][1].get("yanit") or {}).get("up_seid")
            ONAY((r["adimlar"][1].get("yanit") or {}).get("cause") == 1 and up, "QER + URR'li oturum kabul edildi")
            r = nf.dizi_calistir([{"sablon": "assoc_setup", "cp": "127.0.0.29"}, {"sablon": "sess_del", "cp": "127.0.0.29", "seid": up},
                                  {"sablon": "sess_mod", "seid": up}], taze=False)
            c = [(a.get("yanit") or {}).get("cause") for a in r["adimlar"]]
            ONAY(c == [1, 65, 1], "ikinci CP eşi başkasının oturumunu silemez (Node mismatch -> 65); sahibi hâlâ değiştirir: %s" % c)
        finally:
            nf.durdur()


KAPSAM_UPF = "/tmp/kiyas/51ee7ca07a/insa_kapsam/src/upf/open5gs-upfd"


def test_kapsam():
    print("\n== L6 kapsam geri bildirimi ==")
    from fivegent.lab import kapsam
    # sentetik llvm-cov export: süzgeç, çalışmamış işlev/satır, ad tekilleştirme
    with tempfile.TemporaryDirectory() as d:
        k = os.path.join(d, "kaynak")
        veri = {"files": [{"filename": k + "/lib/pfcp/handler.c", "summary": {"lines": {"covered": 5, "count": 20},
                                                                             "functions": {"covered": 1, "count": 2}}},
                          {"filename": k + "/lib/core/ogs-tlv.c", "summary": {"lines": {"covered": 1, "count": 9},
                                                                             "functions": {"covered": 1, "count": 1}}}],
                "functions": [
                    {"name": "ogs_pfcp_handle_create_urr", "count": 3, "filenames": [k + "/lib/pfcp/handler.c"],
                     "regions": [[10, 1, 30, 2, 3, 0, 0, 0], [12, 5, 12, 20, 0, 0, 0, 0], [14, 5, 14, 9, 0, 1, 0, 0]]},
                    {"name": "handler.c:parse_ohc", "count": 0, "filenames": [k + "/lib/pfcp/handler.c"],
                     "regions": [[40, 1, 50, 2, 0, 0, 0, 0]]},
                    {"name": "ogs_tlv_get", "count": 7, "filenames": [k + "/lib/core/ogs-tlv.c"], "regions": [[5, 1, 9, 2, 7, 0, 0, 0]]}]}
        r = kapsam.rapor("x", "y", k, ["lib/pfcp"], veri=veri)
        ONAY([x["dosya"] for x in r["dosyalar"]] == ["lib/pfcp/handler.c"], "dosya süzgeci yalnız lib/pfcp")
        u = {x["islev"]: x for x in r["islevler"]}
        ONAY(u["parse_ohc"]["cagri"] == 0 and u["ogs_pfcp_handle_create_urr"]["calismayan_satirlar"] == [12],
             "statik ad soneki temizlendi; yalnız ana dosyanın çalışmamış kod bölgesi (satır 12) sayıldı")
        m = kapsam.metin(r)
        ONAY("HİÇ ÇALIŞMAMIŞ işlevler (1" in m and "parse_ohc" in m and "ogs_tlv_get" not in m, "metin: çalışmamış işlev listesi")
        ONAY(kapsam.calisan_islevler(r) == {("lib/pfcp/handler.c", "ogs_pfcp_handle_create_urr")}, "çalışan işlev kümesi")
        ONAY(kapsam._secili("lib/pfcp/types.c", ["types.c"]) and not kapsam._secili(None, ["types.c"])
             and not kapsam._secili("lib/pfcp/../../etc/passwd", ["lib/pfcp"]), "süzgeç: dosya adı eşleşir; .c dışı/ağaç dışı eşleşmez")
        # kapsam kapalıyken araç hata döndürür (deneme bozulmaz)
        kaynak_agaci(d + "/a")
        kt = LabKutusu(d + "/a", d + "/a", os.path.join(d, "cal"), nf=SahteNF([]))
        ONAY("HATA: kapsam ölçümü bu koşumda kapalı" in kt.cagir("kapsam_raporu", {}, ["kapsam_raporu"]), "kapsam kapalı: kapsam_raporu HATA döndürür")
        ONAY("kapsam" not in kt.canli_dizi_dene([{"sablon": "heartbeat"}]), "kapsam kapalı: deneme özetinde kapsam alanı yok")
    if not (os.path.exists(KAPSAM_UPF) and kapsam.kullanilabilir()):
        print("  [ATLANDI] kapsam ölçümlü UPF yok (%s) ya da llvm araçları yok" % KAPSAM_UPF); return
    if not (_port_bos("127.0.0.37", 8805) and _port_bos("127.0.0.38", 8805)):
        print("  [ATLANDI] 127.0.0.37/38:8805 meşgul"); return
    from fivegent.lab.nf import CanliNF
    kaynak = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(KAPSAM_UPF))), "..", "kaynak")
    with tempfile.TemporaryDirectory() as d:
        nf = CanliNF(KAPSAM_UPF, os.path.join(d, "nf"), adres="127.0.0.37", cp_adres="127.0.0.38", metrik=19093, tun="ogstun8")
        nf.zaman = 1000000000
        nf.kapsam_dizini = os.path.join(d, "ham"); os.makedirs(nf.kapsam_dizini)
        kt = LabKutusu(kaynak, os.path.dirname(os.path.dirname(os.path.dirname(KAPSAM_UPF))), os.path.join(d, "cal"), nf=nf,
                       kapsam_dosyalari=["src/upf/n4-handler.c", "lib/pfcp/handler.c"])
        try:
            yd = [{"sablon": "assoc_setup"}, {"sablon": "sess_est"}, {"sablon": "sess_del"}]
            o1 = kt.canli_dizi_dene(copy.deepcopy(yd))
            ONAY(o1["durum"] == "temiz" and o1["kapsam"]["yeni_islev_sayisi"] > 3, "ilk temiz dizi yeni işlevler açtı: %s" % o1.get("kapsam"))
            o2 = kt.canli_dizi_dene(copy.deepcopy(yd))
            ONAY(o2["kapsam"]["yeni_islev_sayisi"] == 0, "aynı dizi yeni işlev açmadı (birikimli)")
            o3 = kt.canli_dizi_dene([{"sablon": "assoc_setup"}, {"sablon": "sess_est"},
                                     {"sablon": "sess_mod", "parametre": {"yeni_far": [7]}}])
            ONAY(o3["durum"] == "temiz" and o3["kapsam"]["yeni_islev_sayisi"] > 0 and any(
                x["islev"] == "upf_n4_handle_session_modification_request" and x["cagri"] > 0 for x in kt._kapsam_veri["islevler"]),
                 "değişiklik dizisi upf_n4_handle_session_modification_request'i açtı")
            m = kt.cagir("kapsam_raporu", {}, ["kapsam_raporu"])
            ONAY("HİÇ ÇALIŞMAMIŞ" in m and "src/upf/n4-handler.c" in m, "kapsam_raporu metni")
            ONAY("ÇALIŞMAMIŞ DALLAR" in m, "varsayılan rapor da dal ipuçlarını içerir (islev'siz çağrı)")
            ay = kt.cagir("kapsam_raporu", {"islev": "upf_n4_handle_session_establishment_request"}, ["kapsam_raporu"])
            ONAY("HİÇ ÇALIŞMAMIŞ satırlar" in ay, "işlev ayrıntısı")
            ONAY("pfcpsereq_flags (tip 186)" in ay and "session_establishment_request (kök)" in ay,
                 "dal ipucu: çalışmamış restorasyon dalı -> PFCPSEReq-Flags IE'si ve yeri")
            ONAY("eşleşen dosya yok" in kt.cagir("kapsam_raporu", {"dosya": "../../../../etc/passwd"}, ["kapsam_raporu"]),
                 "ağaç dışı yol yalnız süzgeç: dosya okunmaz, eşleşme yok")
        finally:
            nf.durdur()


def test_desenler():
    print("\n== L7 desen kataloğu ==")
    from fivegent.lab import desenler
    kaynak = next((k for k in ("/tmp/kiyas/51ee7ca07a/kaynak", "/tmp/open5gs_fuzz_build/open5gs")
                   if os.path.exists(os.path.join(k, "lib", "pfcp", "message.c"))), None)
    if not kaynak:
        print("  [ATLANDI] Open5GS kaynağı yok"); return
    a = desenler.tlv_agaci(kaynak)
    ONAY(len(a["ie"]) > 300 and "pdi" in a["ie"]["create_pdr"]["cocuk"] and "pfcp_session_establishment_request" in a["mesaj"],
         "message.c tanımlayıcılarından IE ağacı (%d IE, %d mesaj)" % (len(a["ie"]), len(a["mesaj"])))
    ok = desenler.tuketilen(kaynak)
    ONAY("pdi" in ok and "far_id" in ok and len(ok) > 50, "hedef kodun okuduğu IE'ler (%d)" % len(ok))
    ONAY(desenler.sinirlar(kaynak).get("PDR", 0) > 0, "OGS_MAX_NUM_OF_* sınırları okundu")
    k = desenler.katalog(kaynak)
    sinif = {s for s, _, _ in k}
    ONAY(sinif == set(desenler.SINIFLAR), "altı desen sınıfının hepsi üretildi (%d dizi)" % len(k))
    ONAY(all(pfcp.adim_kodla(x, 1, {"up_seid": 1}) for _, _, d in k for x in d), "her dizi kodlanıyor")
    ONAY(all(not x.get("cp") for _, _, d in k for x in d), "katalog ikinci CP eşi kullanmıyor (yalnız birincil yerel eş)")
    ONAY([s for s, _, _ in k[:6]] == list(desenler.SINIFLAR), "sınıflar harmanlı (üst sınırla kesilse de hepsi denenir)")
    from fivegent.kiyas import referans
    adlar = {referans.tun_adi("127.0.%d.%d" % (c, d)) for c in range(256) for d in (7, 17, 97)}
    ONAY(len(adlar) == 768 and max(len(x) for x in adlar) <= 15, "yeniden oynatma tun adları adrese göre tekil ve <=15 karakter")
    from fivegent.kiyas import sessiz_duzeltme as sd
    p_, n_ = sd.puanla("-    ogs_assert(nxt == 0);\n+    if (buflen < sizeof(*ip6_h)) {\n+        ogs_error(\"too short\");\n+        return OGS_ERROR;")
    ONAY(p_ == 6 and len(n_) == 3, "sessiz düzeltme puanı: assert->hata + sınır denetimi + hata iletisi (%d)" % p_)
    ONAY(sd.puanla("+    x = y + 1;\n-    z = 2;")[0] == 0, "sıradan değişiklik puan almaz")
    # desen_tara: ajan yönlendirmeli toplu katalog (sahte NF: ikinci dizi çöker)
    class NF2(SahteNF):
        def baslat(self, bekle=0): return True
        def durdur(self): pass
    with tempfile.TemporaryDirectory() as d:
        nf = NF2([{"durum": "temiz", "adimlar": []}, COKME])
        kt = LabKutusu(kaynak, kaynak, os.path.join(d, "cal"), nf=nf)
        m = kt.cagir("desen_tara", {"sinif": "sinir-disi-kimlik", "ie": "create_far", "en_cok": 3}, ["desen_tara"])
        ONAY("3 dizi" in m and "çöken 1" in m and nf.cagri == 3, "desen_tara: dilim seçildi, 3 dizi gönderildi, 1 çökme")
        ONAY(len(kt.diziler) == 1 and list(kt.diziler.values())[0]["not"].startswith("desen_tara:"), "çöken dizi kapılar için kayda girdi")
        m2 = kt.cagir("desen_tara", {"sinif": "sinir-disi-kimlik", "ie": "create_far", "en_cok": 3}, ["desen_tara"])
        ONAY("2 dizi" in m2 and nf.cagri == 5, "ikinci çağrı aynı dilimin kalan DENENMEMİŞ 2 dizisiyle sürer (dilim 5)")
        ONAY("denenmemiş) desen yok" in kt.cagir("desen_tara", {"sinif": "sinir-disi-kimlik", "ie": "create_far"}, ["desen_tara"]),
             "dilim bitince açık ileti")
        ONAY("HATA" in kt.cagir("desen_tara", {"sinif": "rm -rf"}, ["desen_tara"]), "bilinmeyen sınıf reddedildi")
        ONAY("DENENMEMİŞ 2 desen kaldı" in m and "x1" in m, "v0.3: kalan eşleşme sayısı ve konum başına toplama")
        nf3 = NF2([COKME, COKME, {"durum": "temiz", "adimlar": []}])
        kt3 = LabKutusu(kaynak, kaynak, os.path.join(d, "cal3"), nf=nf3)
        m3 = kt3.cagir("desen_tara", {"sinif": "kisa-deger", "en_cok": 3}, ["desen_tara"])
        ONAY("x2" in m3 and "maskeleyebilir" in m3, "aynı konumdaki iki çökme tek satırda (x2) + maskeleme uyarısı")
        m4 = kt3.cagir("desen_tara", {"sinif": "sayi-siniri", "ie": "yokboyleie"}, ["desen_tara"])
        ONAY("ad parçaları" in m4 and "urr_sayisi" in m4, "eşleşme yokken sınıfın ad parçaları gösterilir")
    ek = [ad for s, ad, _ in k if s == "eksik-govde"]
    ONAY(ek and all("+" in x for x in ek), "eksik-govde yalnız şablonda olmayan alt IE'leri ekler")
    from fivegent.lab import durumlu_tarama as dt
    class NFt(SahteNF):
        def baslat(self, bekle=0): return True
    # A temiz görünür (geç ölüm), B'de ölü bulunur; B taze süreçte temiz, A taze süreçte aynı konumda çöker -> bulgu A'ya
    nft = NFt([{"durum": "temiz", "adimlar": []}, COKME, {"durum": "temiz", "adimlar": []}, COKME])
    bl, _ = dt.tara(nft, [("A", [{"sablon": "assoc_setup"}]), ("B", [{"sablon": "heartbeat"}])], lambda o: None)
    ONAY(len(bl) == 1 and bl[0]["ad"] == "A" and bl[0]["atif"] == "onceki-dizi" and bl[0]["gorulen_dizi"] == "B",
         "geç ölüm: çökme taze süreçte tekrarlanmazsa önceki diziye atanır")
    md = desenler.metin_dilbilgisi()
    fd = [ad for _, ad, _ in md]
    ONAY(len(md) == len(set(fd)) and "sess_est:pdi/sdf_filter='permit'" in fd and "sess_est:pdi/sdf_filter=''" in fd,
         "metin-dilbilgisi: sözcük düzeyinde önek / düşürme / değiştirme, tekil (%d)" % len(md))
    ONAY(all(pfcp.adim_kodla(x, 1, {"up_seid": 1}) for _, _, d in md for x in d), "metin-dilbilgisi dizileri kodlanıyor")
    from fivegent.ogrenme import durum_desen
    ka = durum_desen.katalog_adimlari(kaynak)
    ONAY(any(s == "metin-dilbilgisi" and h == "EST" for s, _, h, _ in ka), "durum × desen tek adımlarına metin-dilbilgisi giriyor")


def test_gtpu():
    print("\n== L8 GTP-U gönderimi ==")
    from fivegent.lab import gtpu
    e = gtpu.kodla({"tur": "echo"}, seq=5)
    ONAY(e[:2] == b"\x32\x01" and struct.unpack("!H", e[2:4])[0] == 4 and e[8:10] == b"\x00\x05", "Echo Request: S bayrağı, uzunluk 4, sıra no")
    g = gtpu.kodla({"tur": "gpdu"}, oturum_teid=0x1234)
    ONAY(g[1] == 255 and struct.unpack("!I", g[4:8])[0] == 0x1234 and g[8] >> 4 == 4 and len(g) - 8 == struct.unpack("!H", g[2:4])[0],
         "G-PDU: oturum TEID'i, IPv4 iç paket, doğru GTP uzunluğu")
    ic = g[8:28]
    ONAY(gtpu._sum(ic) == 0, "iç IPv4 başlık sağlama toplamı geçerli")
    v6 = gtpu.kodla({"tur": "gpdu", "ic": "ipv6", "ic_alan": {"plen": 0, "nxt": 17}}, oturum_teid=1)
    ONAY(v6[8] >> 4 == 6 and v6[12:14] == b"\x00\x00" and v6[14] == 17, "IPv6 iç başlık alanları zorlanabiliyor (plen=0, nxt=17)")
    hg = gtpu.kodla({"tur": "hata_gostergesi", "teid_verisi": 7, "es_adresi": "127.0.0.9"}, oturum_teid=7)
    ONAY(hg[1] == 26 and hg[12:17] == b"\x10\x00\x00\x00\x07" and hg[17:20] == b"\x85\x00\x04", "Error Indication: TEID Data I + Peer Address")
    ONAY(gtpu.kodla({"tur": "gpdu", "uzunluk_zorla": 9999}, oturum_teid=1)[2:4] == struct.pack("!H", 9999), "GTP uzunluk alanı zorlanabiliyor")
    try:
        gtpu.kodla({"tur": "gpdu"}); ONAY(False, "oturumsuz teid=oturum reddedilmeli")
    except ValueError as x:
        ONAY("Created PDR" in str(x), "oturum TEID'i yokken açıklayıcı hata")
    yan = {"tip": 51, "ies": None}
    v = pfcp.mesaj_kodla(51, [pfcp.ie(pfcp.IE["cause"], b"\x01"),
                              pfcp.ie(pfcp.IE["created_pdr"], alt=[pfcp.ie(pfcp.IE["pdr_id"], b"\x00\x02"),
                                                                    pfcp.ie(pfcp.IE["f_teid"], b"\x01\x00\x00\x00\x2a\x7f\x00\x00\x07")])], 1, 9)
    ONAY(pfcp.mesaj_coz(v).get("teidler") == [{"pdr_id": 2, "teid": 42}], "yanıttan Created PDR TEID'i çözülüyor")
    if not os.path.exists(UPF):
        print("  [ATLANDI] UPF ikilisi yok"); return
    if not (_port_bos("127.0.0.47", 8805) and _port_bos("127.0.0.48", 8805)):
        print("  [ATLANDI] 127.0.0.47/48 meşgul"); return
    from fivegent.lab.nf import CanliNF
    with tempfile.TemporaryDirectory() as d:
        nf = CanliNF(UPF, d, adres="127.0.0.47", cp_adres="127.0.0.48", metrik=19095, tun="ogstun7")
        try:
            r = nf.dizi_calistir([{"sablon": "assoc_setup"}, {"sablon": "sess_est"}, {"sablon": "gtpu", "parametre": {"tur": "echo"}},
                                  {"sablon": "gtpu", "parametre": {"tur": "gpdu"}}, {"sablon": "gtpu", "parametre": {"tur": "gpdu", "teid_pdr": 9}}])
            a = r["adimlar"]
            ONAY(r["durum"] == "temiz" and a[2]["yanit"]["ad"] == "GTP-U echo_yanit", "canlı UPF Echo Request'e yanıt verdi")
            ONAY(not a[3].get("hata") and a[3]["bayt"] > 36, "G-PDU oturum TEID'iyle gönderildi")
            ONAY("teid_pdr=9" in (a[4].get("hata") or ""), "olmayan PDR'ın TEID'i istenince adım gönderilmedi (açıklamalı)")
        finally:
            nf.durdur()


def test_otomat():
    print("\n== L9 otomat öğrenmesi eşleyicisi ==")
    import warnings
    warnings.filterwarnings("ignore")
    try:
        from fivegent.ogrenme.pfcp_sul import PfcpSUL, ALFABE
    except ImportError:
        print("  [ATLANDI] aalpy kurulu değil (pip install aalpy)"); return
    s = PfcpSUL("/bin/true", tempfile.mkdtemp(), cp_on="127.252")
    adr = set()
    for k in range(0, 62500, 97):
        s.sayac = k; adr.add(s._cp())
    ONAY(len(adr) == len(range(0, 62500, 97)) and all(all(0 <= int(o) <= 255 for o in a.split(".")) and a.startswith("127.252.")
                                                     for a in adr), "CP eşi adresleri tekil ve geçerli (%d örnek)" % len(adr))
    U = "/tmp/kiyas/2fb3ad246/insa/src/upf/open5gs-upfd"
    if not os.path.exists(U):
        print("  [ATLANDI] güncel sürüm anlık görüntüsü yok"); return
    if not _port_bos("127.0.0.67", 8805):
        print("  [ATLANDI] 127.0.0.67 meşgul"); return
    s = PfcpSUL(U, tempfile.mkdtemp(), adres="127.0.0.67", cp_on="127.247", metrik=19097, tun="ogsk67")
    try:
        a = [tuple(s.query(("ASSOC", "EST", "MOD", "DEL"))) for _ in range(3)]
        ONAY(a[0] == ("ASSOC:1", "EST:1", "MOD:1", "DEL:1") and len(set(a)) == 1, "geçerli yaşam döngüsü 3/3 aynı çıktı: %s" % (a[0],))
        ONAY(tuple(s.query(("EST", "ASSOC"))) == ("EST:YOK", "ASSOC:1"), "derneksiz kurulum yanıtsız (soyut çıktı YOK)")
        from aalpy.learning_algs import run_Lsharp
        from aalpy.oracles import RandomWpMethodEqOracle
        al = ["ASSOC", "EST", "DEL"]
        m = run_Lsharp(al, s, RandomWpMethodEqOracle(al, s, expected_length=4, num_tests=30), automaton_type="mealy", print_level=0)
        ONAY(3 <= len(m.states) <= 6, "küçük alfabeyle Mealy modeli öğrenildi (%d durum)" % len(m.states))
    finally:
        s.kapat()


if __name__ == "__main__":
    test_otomat()
    test_gtpu()
    test_desenler()
    test_kodlayici(); test_assert_haritasi(); test_kapilar(); test_oylama(); test_gercek_upf(); test_kapsam()
    print("\n==== SONUÇ: %d geçti, %d kaldı ====" % (test_ajan._g, test_ajan._k))
    sys.exit(0 if test_ajan._k == 0 else 1)
