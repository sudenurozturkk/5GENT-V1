#!/usr/bin/env python3
"""GTPv2-C labı testleri: kodlayıcı/çözücü, şablonlar, mutasyonlar, desen kataloğu ve — ASan'lı SGW-C/SGW-U ikilileri
varsa — canlı yaşam döngüsü. İkililer yoksa ya da adresler meşgulse canlı kısım ATLANIR (atlandığı açıkça yazılır).
İkili yolları: FIVEGENT_SGWC, FIVEGENT_SGWU (derleme: fivegent/lab/gtpc_derle.sh)."""
import os
import socket
import struct
import sys
import tempfile

_KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, _KOK)
sys.path.insert(0, os.path.join(_KOK, "fivegent", "ajan", "testler"))
from test_ajan import ONAY             # noqa: E402
import test_ajan                       # noqa: E402
from fivegent.lab import gtpv2 as g    # noqa: E402
from fivegent.lab import gtpc_katalog  # noqa: E402

SGWC = os.environ.get("FIVEGENT_SGWC", "/tmp/gtpc/open5gs/build-gtpc/src/sgwc/open5gs-sgwcd")
SGWU = os.environ.get("FIVEGENT_SGWU", "/tmp/gtpc/open5gs/build-gtpc/src/sgwu/open5gs-sgwud")


def test_kodlayici():
    print("\n[G1] GTPv2-C başlık, IE kodlama ve çözme")
    v = g.mesaj_uret("create_session_request", seq=0x123456, teid=0)
    ONAY(v[0] == 0x48 and v[1] == 32, "başlık: sürüm 2, T bayrağı, Create Session Request")
    ONAY(struct.unpack("!H", v[2:4])[0] == len(v) - 4, "uzunluk alanı = ilk 4 bayttan sonrası")
    ONAY(g.baslik(v) == (32, 0, 0x123456), "başlık çözümü (TEID'li): tür, TEID, sıra no")
    e = g.mesaj_uret("echo_request", seq=7)
    ONAY(e[0] == 0x40 and g.baslik(e) == (1, None, 7), "Echo Request TEID'siz başlık")
    ONAY(g.baslik(b"\x48\x20") == (None, None, None) and g.baslik(b"\x48" + b"\x00" * 8) == (None, None, None),
         "kısa başlık çözülmez (TEID'li başlık 12 bayttan kısa)")
    c = g.mesaj_coz(v)
    ONAY(c["ad"] == "create_session_request" and c["seq"] == 0x123456, "mesaj_coz: ad ve sıra no")
    mme = [f for f in c["f_teid"] if f.get("arayuz") == g.ARAYUZ["s11_mme"]]
    ONAY(len(mme) == 1 and mme[0]["teid"] == g.VARSAYILAN["mme_teid"] and mme[0]["ip"] == g.VARSAYILAN["mme_ip"],
         "S11 MME F-TEID çözüldü (arayüz, TEID, IPv4)")
    ONAY(c["ebi"] == [5], "taşıyıcı bağlamındaki EBI çözüldü")
    r = g.mesaj_coz(g.mesaj_uret("create_session_response", seq=1, teid=9))
    ONAY(r["cause"] == 16 and r["cause_ad"] == "Request accepted", "Cause 16 = Request accepted")
    ONAY(any(f.get("grup") and f.get("arayuz") == g.ARAYUZ["s5u_pgw"] for f in r["f_teid"]),
         "gruplu IE içindeki F-TEID 'grup' işaretiyle döner")
    ONAY(g.tbcd("001010000000001")[:2] == b"\x00\x01" and g.tbcd("123")[-1] == 0xf3, "TBCD: tek haneli sona F dolgu")
    ONAY(g.plmn("001", "01") == b"\x00\xf1\x10" and g.plmn("286", "001") == b"\x82\x16\x00",
         "PLMN kodlaması (TS 24.008 hane düzeni; iki ve üç haneli MNC)")


def test_sablonlar():
    print("\n[G2] Her şablon kodlanır ve kendi türüyle çözülür")
    hepsi = g.S11_ISTEK + g.S11_YANIT + g.S5_YANIT + g.S5_ISTEK
    kotu = []
    for ad in hepsi:
        c = g.mesaj_coz(g.mesaj_uret(ad, seq=3, teid=None if ad == "echo_request" else 1))
        if c.get("ad") != ad:
            kotu.append(ad)
    ONAY(not kotu, "%d şablon kendi türüyle döndü%s" % (len(hepsi), (": bozuk " + ", ".join(kotu)) if kotu else ""))
    try:
        g.sablon("yok_boyle_mesaj")
        ONAY(False, "bilinmeyen şablon hata vermeli")
    except ValueError:
        ONAY(True, "bilinmeyen şablon ValueError verir")


def test_mutasyonlar():
    print("\n[G3] Mutasyonlar")
    _, ies = g.sablon("create_session_request")
    yollar = g.yollari_listele(ies)
    ONAY("bearer_context/ebi" in yollar and "f_teid#1" in yollar, "yollar: gruplu alt IE ve instance gösterimi")

    def coz(m):
        return g.ie_coz(g.mesaj_uret("create_session_request", mutasyon=m, teid=0)[12:])
    s = coz([{"islem": "ie_sil", "yol": ["imsi"]}])
    ONAY(all(x["tip"] != g.IE["imsi"] for x in s), "ie_sil: IMSI yok")
    s = coz([{"islem": "ie_deger", "yol": ["bearer_context", "ebi"], "hex": "0f"}])
    bc = next(x for x in s if x["tip"] == g.IE["bearer_context"])
    ONAY(next(y for y in bc["alt"] if y["tip"] == g.IE["ebi"])["deger"] == b"\x0f", "ie_deger: gruplu IE içindeki EBI = 0x0f")
    v = g.mesaj_uret("create_session_request", mutasyon=[{"islem": "uzunluk_boz", "yol": ["imsi"], "uzunluk": 200}], teid=0)
    ONAY(v[12] == g.IE["imsi"] and struct.unpack("!H", v[13:15])[0] == 200, "uzunluk_boz: IMSI uzunluk alanı 200, değer aynı")
    s = coz([{"islem": "kes", "yol": ["bearer_context"], "n": 3}])
    ONAY(next(x for x in s if x["tip"] == g.IE["bearer_context"])["deger"] == b"\x49\x00\x01", "kes: grup 3 bayta kesildi")
    s = coz([{"islem": "instance", "yol": ["f_teid#1"], "ins": 7}])
    ONAY(sorted(x["ins"] for x in s if x["tip"] == g.IE["f_teid"]) == [0, 7], "instance: ikinci F-TEID instance 7")
    s = coz([{"islem": "cogalt", "yol": ["bearer_context"], "tekrar": 3}])
    ONAY(sum(x["tip"] == g.IE["bearer_context"] for x in s) == 4, "cogalt: 1 + 3 taşıyıcı bağlamı")
    s = coz([{"islem": "ie_ekle", "yol": [], "tip": "200", "hex": "aabb"}])
    ONAY(s[-1]["tip"] == 200 and s[-1]["deger"] == b"\xaa\xbb", "ie_ekle: köke bilinmeyen IE")
    for m, ad in (([{"islem": "ie_sil", "yol": ["yok"]}], "bilinmeyen IE adı"),
                  ([{"islem": "ie_sil", "yol": ["tmsi"]}], "yol bulunamadı"),
                  ([{"islem": "ie_sil", "yol": ["imsi", "ebi"]}], "gruplu olmayan IE"),
                  ([{"islem": "uydurma"}], "bilinmeyen mutasyon")):
        try:
            g.mesaj_uret("create_session_request", mutasyon=m)
            ONAY(False, "hata beklenirdi: " + ad)
        except ValueError as e:
            ONAY(ad in str(e), "anlaşılır hata: " + ad)


def test_katalog():
    print("\n[G4] Desen kataloğu (modelsiz)")
    v = gtpc_katalog.katalog()
    ONAY(len(v) == len(gtpc_katalog.katalog()) and [x["ad"] for x in v] == [x["ad"] for x in gtpc_katalog.katalog()],
         "katalog deterministik (%d vaka)" % len(v))
    siniflar = {x["sinif"] for x in v}
    ONAY(siniflar == {"eksik-alan", "bozuk-alan", "gecersiz-deger", "gecersiz-basvuru", "gecersiz-durum", "kaynak-tuketimi"},
         "altı hata sınıfının hepsi var")
    ONAY(len({x["ad"] for x in v}) == len(v), "vaka adları benzersiz")
    kotu = []
    for x in v:
        for a in x["dizi"]:
            if "sablon" in a:
                try:
                    g.mesaj_uret(a["sablon"], a.get("parametre"), a.get("mutasyon"), 1, 1)
                except ValueError as e:
                    kotu.append("%s: %s" % (x["ad"], e))
        for m in (x["secenek"].get("pgw_mutasyon") or {}).items():
            try:
                g.mesaj_uret(m[0], None, m[1], 1, 1)
            except ValueError as e:
                kotu.append("%s: %s" % (x["ad"], e))
    ONAY(not kotu, "her vakanın her adımı kodlanabiliyor%s" % ((": " + kotu[0]) if kotu else ""))
    ONAY(len(gtpc_katalog.katalog(["gecersiz-durum"])) == sum(x["sinif"] == "gecersiz-durum" for x in v), "sınıf süzgeci")


def test_bellek():
    print("\n[G6] Bellek şişirme kapısı (sahte ölçümlerle)")
    from fivegent.lab import bellek
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "42"))
        open(os.path.join(d, "42", "status"), "w").write("Name:\tx\nVmRSS:\t  6104 kB\nThreads:\t3\n")
        ONAY(bellek.rss_kb(42, proc=d) == 6104 and bellek.rss_kb(43, proc=d) is None and bellek.rss_kb(None) is None,
             "VmRSS okunur; süreç yoksa None")
    ONAY(bellek.tek_olcum(6000, 6000 + 20 * 1024)["karar"] == "sisme" and bellek.tek_olcum(6000, 6200)["karar"] == "normal"
         and bellek.tek_olcum(None, 6200)["karar"] == "olculemedi", "tek ölçüm: eşik, normal, ölçülemedi")

    def kapi(dizi_olcum, durumlar=None, esik=1024):
        it = iter(dizi_olcum)
        dr = iter(durumlar or ["temiz"] * 10)
        return bellek.tekrar_kapisi(lambda: next(it), lambda: {"durum": next(dr)}, n=len(dizi_olcum) - 1, esik_tur_kb=esik)
    ONAY(kapi([6000, 8000, 10000, 12000, 14000])["karar"] == "bulundu", "her tur ~2 MB büyüme: bulundu")
    ONAY(kapi([6000, 6010, 6030, 6040, 6050])["karar"] == "yok", "tur başına birkaç kB (olağan): yok")
    ONAY(kapi([6000, 30000, 30000, 30000, 30000])["karar"] == "yok", "tek seferlik ısınma (sonra düz): yok")
    ONAY(kapi([6000, 8000, 7000, 9000, 11000])["karar"] == "yok", "tekdüze olmayan büyüme bulundu sayılmaz")
    r = kapi([6000, 8000, 10000], ["temiz", "cokme"])
    ONAY(r["karar"] == "durdu" and r["durum"] == "cokme", "süreç ölürse kapı durur, bellek kararı vermez")


def test_sahte_up():
    print("\n[G7] Sahte UP (kontrol tarafı PFCP labı)")
    from fivegent.lab import pfcp, pfcp_up, pfcp_up_katalog
    st = {}
    v = pfcp.adim_kodla({"sablon": "sess_est", "parametre": {"cp_seid": 9, "kural_sayisi": 2}}, 7, st, "127.0.0.3")
    ist = pfcp_up.istek_coz(v)
    ONAY(ist["tip"] == pfcp.SESS_EST_REQ and ist["seq"] == 7 and ist["cp_seid"] == 9 and ist["ch_pdr"] == [1, 2],
         "Session Establishment Request çözümü: sıra no, CP SEID, CH bayraklı PDR'lar")
    ies = pfcp_up.yanit_ies("sess_est_response", ist, "127.0.0.6", 0x5000)
    c = pfcp.mesaj_coz(pfcp.mesaj_kodla(pfcp.SESS_EST_RESP, ies, 7, 9))
    ONAY(c["cause"] == 1 and c["up_seid"] == 0x5000 and [t["pdr_id"] for t in c["teidler"]] == [1, 2],
         "Session Establishment Response: Cause 1, UP F-SEID, her CH PDR için Created PDR")
    a = pfcp.mesaj_coz(pfcp.mesaj_kodla(pfcp.ASSOC_SETUP_RESP, pfcp_up.yanit_ies("assoc_setup_response", {}, "127.0.0.6", 0), 1))
    ONAY(pfcp.IE["up_function_features"] in a["ie_turleri"], "Association Setup Response FTUP bildiriyor")
    k = pfcp_up_katalog.katalog()
    ONAY(len(k) == len({x["ad"] for x in k}) and {x["sinif"] for x in k} >= {"eksik-alan", "bozuk-alan", "gecersiz-deger",
                                                                               "gecersiz-durum"},
         "kontrol tarafı kataloğu: %d vaka, adlar benzersiz, dört sınıf" % len(k))
    kotu = []
    for x in k:
        for ad, ms in (x["secenek"].get("up_mutasyon") or {}).items():
            try:
                pfcp.mesaj_kodla(51, [pfcp.mutasyon_uygula(i, m) for i in [pfcp_up_katalog._ornek_ies(ad)] for m in ms][-1], 1)
            except ValueError as e:
                kotu.append("%s: %s" % (x["ad"], e))
    ONAY(not kotu, "her yanıt mutasyonu uygulanabiliyor%s" % ((": " + kotu[0]) if kotu else ""))
    if not os.path.exists(SGWC):
        print("  [ATLANDI] SGW-C ikilisi yok (%s)" % SGWC)
        return
    if not all(_adres_bos(ip) for ip in ("127.0.0.43", "127.0.0.50", "127.0.0.51")) or not _adres_bos("127.0.0.46", 8805):
        print("  [ATLANDI] 127.0.0.43/46/50/51 meşgul")
        return
    from fivegent.lab.gtpc_lab import GtpcLab
    from fivegent.lab import gtpc_katalog as gk
    with tempfile.TemporaryDirectory() as d:
        lab = GtpcLab(SGWC, None, d, sgwc="127.0.0.43", sgwu="127.0.0.46", mme="127.0.0.50", pgw="127.0.0.51", sahte_sgwu=True)
        try:
            r = lab.dizi_calistir([gk.CSR, gk.MBR, {"yon": "up", "rapor": True},
                                   {"yon": "s11", "sablon": "delete_session_request"}],
                                  parametre={"mme_ip": "127.0.0.50", "pgw_ip": "127.0.0.51"})
            yan = [(a.get("yanit") or {}).get("ad") for a in r["adimlar"] if a.get("yon") == "s11"]
            ONAY(r["durum"] == "temiz" and yan == ["create_session_response", "modify_bearer_response", "delete_session_response"],
                 "sahte UP ile yaşam döngüsü temiz")
            up = next(a for a in r["adimlar"] if a.get("yon") == "up")
            ONAY(up["rapor"] and any(t["gelen"] == "downlink_data_notification" for t in up["trafik"]),
                 "UP'nin Downlink Data Report'u MME'ye Downlink Data Notification olarak ulaştı")
        finally:
            lab.durdur()


def _adres_bos(ip, port=2123):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.bind((ip, port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def test_canli():
    print("\n[G5] Canlı SGW-C + SGW-U (ASan'lı Open5GS)")
    if not (os.path.exists(SGWC) and os.path.exists(SGWU)):
        print("  [ATLANDI] SGW-C/SGW-U ikilisi yok (%s); derleme: fivegent/lab/gtpc_derle.sh" % SGWC)
        return
    if not all(_adres_bos(ip) for ip in ("127.0.0.3", "127.0.0.10", "127.0.0.11")):
        print("  [ATLANDI] 127.0.0.3/10/11:2123 meşgul (başka bir lab koşuyor)")
        return
    from fivegent.lab.gtpc_lab import GtpcLab
    with tempfile.TemporaryDirectory() as d:
        lab = GtpcLab(SGWC, SGWU, d)
        try:
            ONAY(lab.baslat(), "SGW-C ve SGW-U başladı, PFCP derneği kuruldu, S11 Echo yanıtlandı")
            r = lab.dizi_calistir([{"yon": "s11", "sablon": "create_session_request"},
                                   {"yon": "s11", "sablon": "modify_bearer_request"},
                                   {"yon": "s11", "sablon": "delete_session_request"}], taze=False)
            yan = [(a.get("yanit") or {}).get("ad") for a in r["adimlar"]]
            cause = [(a.get("yanit") or {}).get("cause_ad") for a in r["adimlar"]]
            ONAY(r["durum"] == "temiz", "yaşam döngüsü temiz bitti")
            ONAY(yan == ["create_session_response", "modify_bearer_response", "delete_session_response"],
                 "S11 yanıtları: CSR, MBR, DSR")
            ONAY(cause == ["Request accepted"] * 3, "üç yanıt da Request accepted")
            ONAY(r.get("sgw_s11_teid"), "SGW S11 TEID yanıttan alındı ve sonraki isteklerde kullanıldı")
            s5 = [t["gelen"] for a in r["adimlar"] for t in a.get("trafik", []) if t["rol"] == "pgw"]
            ONAY(s5[:3] == ["create_session_request", "modify_bearer_request", "delete_session_request"] or
                 s5[:2] == ["create_session_request", "delete_session_request"],
                 "SGW-C istekleri sahte PGW'ye S5'ten iletti: %s" % s5)
        finally:
            lab.durdur()


if __name__ == "__main__":
    test_kodlayici(); test_sablonlar(); test_mutasyonlar(); test_katalog(); test_bellek(); test_sahte_up(); test_canli()
    print("\n==== SONUÇ: %d geçti, %d kaldı ====" % (test_ajan._g, test_ajan._k))
    sys.exit(0 if test_ajan._k == 0 else 1)
