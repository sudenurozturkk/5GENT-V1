#!/usr/bin/env python3
"""PGW-C labı testleri: Diameter kodlayıcısı, sahte PCRF (TCP üzerinden gerçek CER/CCR alışverişi), S5/S8-C şablonları,
desen kataloğu ve — ASan'lı SMF ikilisi ile freeDiameter eklentileri varsa — canlı yaşam döngüsü (adanmış taşıyıcı dahil).
İkili ya da adresler yoksa canlı kısım ATLANIR (atlandığı açıkça yazılır). İkili yolu: FIVEGENT_SMF."""
import os
import socket
import struct
import sys
import tempfile
import time

_KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, _KOK)
sys.path.insert(0, os.path.join(_KOK, "fivegent", "ajan", "testler"))
from test_ajan import ONAY              # noqa: E402
import test_ajan                        # noqa: E402
from fivegent.lab import diameter as d  # noqa: E402
from fivegent.lab import gtpv1 as g1    # noqa: E402
from fivegent.lab import gtpv2 as g     # noqa: E402
from fivegent.lab import pgwc_katalog   # noqa: E402

SMF = os.environ.get("FIVEGENT_SMF", "/tmp/gtpc/open5gs/build-gtpc/src/smf/open5gs-smfd")


def test_diameter_kodlayici():
    print("\n[P1] Diameter AVP ve mesaj kodlama/çözme")
    a = d.avp(d.RESULT_CODE, 2001)
    ONAY(len(a) == 12 and a[4] == 0x40 and int.from_bytes(a[5:8], "big") == 12, "Unsigned32 AVP: M bayrağı, uzunluk 12")
    v = d.avp(d.QCI, 9)
    ONAY(v[4] == 0xC0 and struct.unpack("!I", v[8:12])[0] == d.VENDOR_3GPP and len(v) == 16,
         "3GPP AVP'si V+M bayrağı ve Vendor-Id 10415 taşır")
    s = d.avp(d.SESSION_ID, "abcde")
    ONAY(int.from_bytes(s[5:8], "big") == 13 and len(s) == 16, "uzunluk alanı dolgusuz, kodlama 4'e dolgulu")
    m = d.mesaj(d.CMD_CC, d.F_REQ, d.GX_APP, 7, 8, d.cca_avpleri("s;1", "h", "r", 1, 0))
    c = d.mesaj_coz(m)
    ONAY(c["cmd"] == 272 and c["app"] == d.GX_APP and c["hbh"] == 7 and c["uzunluk"] == len(m), "başlık çözümü")
    ONAY([x[0] for x in c["avp"]][:7] == [263, 258, 264, 296, 268, 416, 415], "CCA-I zorunlu AVP sırası")
    ic = d.avp_coz(d.bul(c["avp"], d.DEF_EPS_QOS))
    ONAY([x[0] for x in ic] == [d.QCI, d.ARP], "Default-EPS-Bearer-QoS grubu çözüldü (QCI, ARP)")
    ONAY(d.avp_coz(b"\x00\x00\x01\x08\x40\x00\x00\x40abc") == [], "taşan uzunluklu AVP çözülmez, döngü durur")
    try:
        d.mesaj_coz(b"\x01\x00")
        ONAY(False, "kısa başlık hata vermeli")
    except ValueError:
        ONAY(True, "kısa Diameter başlığı ValueError")
    k = d.kural_kurulumu(yon=None)
    ONAY(d.FLOW_DIR.to_bytes(4, "big") not in k and d.FLOW_DIR.to_bytes(4, "big") in d.kural_kurulumu(yon=3),
         "kural_kurulumu: yon=None Flow-Direction koymaz")


def test_diameter_mutasyon():
    print("\n[P2] Diameter mutasyonları")
    liste = d.cca_avpleri("s", "h", "r", 1, 0)
    kod = [struct.unpack("!I", b[:4])[0] for b in d.mutasyon_uygula(liste, {"islem": "sil", "kod": d.RESULT_CODE})]
    ONAY(d.RESULT_CODE not in kod and len(kod) == len(liste) - 1, "sil: üst düzey AVP kaldırıldı")
    y = d.mutasyon_uygula(liste, {"islem": "degistir", "kod": d.RESULT_CODE, "veri": d.avp(d.RESULT_CODE, 5012)})
    ONAY(d.avp(d.RESULT_CODE, 5012) in y, "degistir: değer değişti")
    ONAY(len(d.mutasyon_uygula(liste, {"islem": "cogalt", "kod": d.QOS_INFO, "adet": 5})) == len(liste) + 4, "cogalt")
    ONAY(len(d.mutasyon_uygula(liste, {"islem": "ekle", "veri": d.kural_kurulumu()})) == len(liste) + 1, "ekle")
    try:
        d.mutasyon_uygula(liste, {"islem": "yok"})
        ONAY(False, "bilinmeyen mutasyon hata vermeli")
    except ValueError:
        ONAY(True, "bilinmeyen mutasyon ValueError")


def _oku(k):
    t = b""
    while len(t) < 4 or len(t) < int.from_bytes(t[1:4], "big"):
        t += k.recv(65536)
    return d.mesaj_coz(t)


def test_sahte_pcrf():
    print("\n[P3] Sahte PCRF: TCP üzerinden CER/CEA, CCR/CCA, DWR/DWA, mutasyon")
    p = d.SahtePCRF("127.0.0.89", port=38689)
    try:
        p.baslat()
    except OSError:
        print("  [ATLANDI] 127.0.0.89:38689 meşgul")
        return
    p.cca_mutasyon = [{"tur": 1, "islem": "degistir", "kod": d.RESULT_CODE, "veri": d.avp(d.RESULT_CODE, 5012)}]
    k = socket.create_connection(("127.0.0.89", 38689), timeout=3)
    try:
        k.sendall(d.mesaj(d.CMD_CE, d.F_REQ, 0, 1, 1, [d.avp(d.ORIGIN_HOST, "smf.localdomain"),
                                                       d.avp(d.ORIGIN_REALM, "localdomain")]))
        cea = _oku(k)
        ONAY(cea["cmd"] == d.CMD_CE and not cea["bayrak"] & d.F_REQ and d.bul(cea["avp"], d.RESULT_CODE) ==
             struct.pack("!I", 2001), "CEA: 2001 ve istek bayrağı kapalı")
        ONAY(p.bagli.wait(1), "bağlantı durumu işaretlendi")
        ONAY(d.bul(cea["avp"], d.AUTH_APP) == struct.pack("!I", d.GX_APP), "CEA Gx uygulamasını ilan ediyor")
        k.sendall(d.mesaj(d.CMD_CC, d.F_REQ | d.F_PROXY, d.GX_APP, 2, 2, [
            d.avp(d.SESSION_ID, "smf;1"), d.avp(d.CC_REQ_TYPE, 1), d.avp(d.CC_REQ_NUM, 0)]))
        cca = _oku(k)
        ONAY(cca["hbh"] == 2 and d.bul(cca["avp"], d.SESSION_ID) == b"smf;1", "CCA aynı hop-by-hop ve Session-Id ile")
        ONAY(d.bul(cca["avp"], d.RESULT_CODE) == struct.pack("!I", 5012), "CCA'ya mutasyon uygulandı")
        ONAY(p.oturumlar == [b"smf;1"], "CCR-I oturumu RAR için kaydedildi")
        k.sendall(d.mesaj(d.CMD_DW, d.F_REQ, 0, 3, 3, []))
        ONAY(_oku(k)["cmd"] == d.CMD_DW, "DWA")
        ONAY(p.rar_gonder(b"smf;1", [d.kural_kurulumu()]), "RAR gönderildi")
        rar = _oku(k)
        ONAY(rar["cmd"] == d.CMD_RA and rar["bayrak"] & d.F_REQ and d.bul(rar["avp"], d.CR_INSTALL) is not None,
             "RAR: istek bayrağı ve Charging-Rule-Install")
    finally:
        k.close()
        p.durdur()


def test_sablonlar():
    print("\n[P4] S5/S8-C şablonları (sahte SGW-C rolü)")
    c = g.mesaj_coz(g.mesaj_uret("s5_create_session_request", seq=3, teid=0))
    ONAY(c["ad"] == "create_session_request", "S5 CSR mesaj tipi 32")
    sgw = [f for f in c["f_teid"] if f.get("arayuz") == g.ARAYUZ["s5c_sgw"] and not f.get("grup")]
    ONAY(len(sgw) == 1 and sgw[0]["teid"] == g.VARSAYILAN["sgw_c_teid"], "gönderen F-TEID: S5/S8-C SGW")
    u = [f for f in c["f_teid"] if f.get("grup")]
    ONAY(len(u) == 1 and u[0]["arayuz"] == g.ARAYUZ["s5u_sgw"] and u[0]["ins"] == 2, "taşıyıcıda S5/S8-U SGW F-TEID, instance 2")
    ONAY(not any(f.get("arayuz") == g.ARAYUZ["s11_mme"] for f in c["f_teid"]), "S11 MME F-TEID yok")
    for ad in g.S5C_ISTEK + g.S5C_YANIT:
        ONAY(g.mesaj_coz(g.mesaj_uret(ad, seq=1, teid=1))["ad"], "şablon çözülebilir: " + ad)
    r = g.mesaj_coz(g.mesaj_uret("s5_create_bearer_response", {"pgw_s5u_teid": 0x77, "pgw_s5u_ip": "127.0.0.9"}, seq=1, teid=1))
    pg = [f for f in r["f_teid"] if f.get("arayuz") == g.ARAYUZ["s5u_pgw"]]
    ONAY(pg and pg[0]["teid"] == 0x77 and pg[0]["ins"] == 3, "CBResp, CBReq'teki PGW S5-U TEID'ini geri yansıtır")


def test_katalog():
    print("\n[P5] PGW-C desen kataloğu")
    v = pgwc_katalog.katalog()
    ONAY(len(v) > 400, "katalogda %d vaka" % len(v))
    ONAY(len({x["ad"] for x in v}) == len(v), "vaka adları tekil")
    s = {x["sinif"] for x in v}
    ONAY({"eksik-alan", "bozuk-alan", "gecersiz-deger", "gecersiz-basvuru", "gecersiz-durum", "kaynak-tuketimi"} <= s,
         "altı hata sınıfının hepsi var")
    ONAY(any(x["ad"].startswith("Gx RAR") for x in v) and any("cca_mutasyon" in x["secenek"] for x in v),
         "Gx yüzeyi: RAR kural varyantları ve CCA mutasyonları")
    ONAY(any("sgw_mutasyon" in x["secenek"] for x in v), "SMF'nin S5 isteklerine mutasyonlu yanıtlar")
    for x in v:
        for adim in x["dizi"]:
            if adim.get("sablon"):
                (g1 if adim.get("yon") == "gn" else g).mesaj_uret(adim["sablon"], adim.get("parametre"), adim.get("mutasyon"), 1, 1)
    ONAY(True, "her vakadaki her GTPv1-C/GTPv2-C adımı kodlanabiliyor")
    ONAY(sum(1 for x in v if x["ad"].startswith("Gn ")) > 150, "Gn/Gp (GTPv1-C) vakaları var")
    ONAY(len(pgwc_katalog.katalog(["gecersiz-durum"])) < len(v), "sınıf süzgeci")


def test_gtpv1():
    print("\n[P7] GTPv1-C (Gn/Gp) kodlayıcısı ve mutasyonları")
    v = g1.mesaj_uret("create_pdp_context_request", seq=0x1234, teid=0)
    ONAY(v[0] == 0x32 and v[1] == 16, "başlık: sürüm 1, PT, S bayrağı; Create PDP Context Request")
    ONAY(struct.unpack("!H", v[2:4])[0] == len(v) - 8, "uzunluk alanı = ilk 8 bayttan sonrası")
    c = g1.mesaj_coz(v)
    ONAY(c["ad"] == "create_pdp_context_request" and c["seq"] == 0x1234, "çözüm: ad ve sıra no")
    tipler = [x["tip"] for x in c["ies"]]
    ONAY(tipler == sorted(tipler), "IE'ler TS 29.060'taki gibi artan tür sırasında")
    ONAY(tipler.count(g1.IE["gsn_address"]) == 2, "iki GSN adresi (sinyalleşme ve kullanıcı trafiği)")
    ONAY(c["teid_c"] == g1.VARSAYILAN["teid_c"], "TEID (kontrol düzlemi) çözüldü")
    s = g1.mesaj_coz(g1.mesaj_uret("create_pdp_context_request", mutasyon=[{"islem": "sil", "ie": "gsn_address", "sira": 1}]))
    ONAY([x["tip"] for x in s["ies"]].count(g1.IE["gsn_address"]) == 1, "sil: aynı türün ikincisi kaldırıldı")
    u = g1.mesaj_uret("create_pdp_context_request", mutasyon=[{"islem": "uzunluk_boz", "ie": "apn", "uzunluk": 400}])
    ONAY(struct.pack("!BH", g1.IE["apn"], 400) in u, "uzunluk_boz: TLV uzunluk alanı bozuldu")
    try:
        g1.mutasyon_uygula(g1.sablon("delete_pdp_context_request")[1], {"islem": "uzunluk_boz", "ie": "nsapi", "uzunluk": 9})
        ONAY(False, "TV IE'ye uzunluk_boz hata vermeli")
    except ValueError:
        ONAY(True, "TV IE'nin uzunluk alanı yok: ValueError")
    ONAY(g1.mesaj_coz(b"\x48\x20" + b"\x00" * 10)["ad"] is None, "GTPv2 başlığı GTPv1 olarak çözülmez")


def _adres_bos(ip, port=2123):
    k = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        k.bind((ip, port))
        return True
    except OSError:
        return False
    finally:
        k.close()


def test_canli():
    print("\n[P6] Canlı SMF (PGW-C, 4G): S5 CSR -> Gx -> PFCP, adanmış taşıyıcı, MBR, DSR")
    from fivegent.lab.pgwc_lab import PgwcLab
    with tempfile.TemporaryDirectory() as dz:
        lab = PgwcLab(SMF, dz, smf="127.0.0.74", sgw="127.0.0.73", upf="127.0.0.77", pcrf="127.0.0.79")
        if not lab.hazir_mi():
            print("  [ATLANDI] SMF ikilisi ya da freeDiameter eklentileri yok (%s); derleme: fivegent/lab/gtpc_derle.sh" % SMF)
            return
        if not all(_adres_bos(ip) for ip in ("127.0.0.73", "127.0.0.74")):
            print("  [ATLANDI] 127.0.0.73/74:2123 meşgul")
            return
        try:
            t = time.time()
            r = lab.dizi_calistir([{"yon": "s5", "sablon": "s5_create_session_request", "parametre": {"sgw_ip": "127.0.0.73"}},
                                   {"yon": "pcrf", "rar": [d.kural_kurulumu()], "bekle_yanit": 2.5},
                                   {"yon": "s5", "sablon": "s5_modify_bearer_request", "parametre": {"sgw_ip": "127.0.0.73"}},
                                   {"yon": "s5", "sablon": "s5_delete_session_request"}])
            ONAY(r["durum"] == "temiz", "yaşam döngüsü temiz bitti (%.1f sn)" % (time.time() - t))
            yan = [((a.get("yanit") or {}).get("ad"), (a.get("yanit") or {}).get("cause_ad")) for a in r["adimlar"]]
            ONAY(yan[0] == ("create_session_response", "Request accepted"), "S5 CSR kabul edildi")
            ONAY(r.get("pgw_s5c_teid"), "PGW S5-C TEID yanıttan alındı")
            ONAY((d.CMD_CC, d.F_REQ | d.F_PROXY) in r["gx"], "SMF Gx CCR gönderdi")
            ONAY("Session Establishment Request" in r["pfcp"], "SMF sahte UPF'e PFCP Session Establishment gönderdi")
            ONAY("create_bearer_request" in [t["gelen"] for t in r["adimlar"][1]["trafik"]],
                 "RAR kural kurulumu SMF'ye Create Bearer Request gönderttirdi")
            ONAY(yan[2][1] == "Request accepted" and yan[3][1] == "Request accepted", "MBR ve DSR kabul edildi")
            P = {"sgsn_ip": "127.0.0.73"}
            r = lab.dizi_calistir([{"yon": "gn", "sablon": "create_pdp_context_request", "parametre": P},
                                   {"yon": "gn", "sablon": "update_pdp_context_request", "parametre": P},
                                   {"yon": "gn", "sablon": "delete_pdp_context_request", "parametre": P}])
            yan = [(a.get("yanit") or {}).get("cause_ad") for a in r["adimlar"]]
            ONAY(r["durum"] == "temiz" and yan == ["Request accepted"] * 3, "Gn: Create/Update/Delete PDP Context kabul edildi")
        finally:
            lab.durdur()


if __name__ == "__main__":
    test_diameter_kodlayici(); test_diameter_mutasyon(); test_sahte_pcrf(); test_sablonlar(); test_katalog(); test_gtpv1(); test_canli()
    print("\n==== SONUÇ: %d geçti, %d kaldı ====" % (test_ajan._g, test_ajan._k))
    sys.exit(0 if test_ajan._k == 0 else 1)
