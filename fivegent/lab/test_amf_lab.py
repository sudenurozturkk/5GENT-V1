#!/usr/bin/env python3
"""AMF NGAP/NAS canlı lab testleri.

  A1 SCTP-over-UDP: CRC32c, paket/öbek kodlama ve sahte bir yerel SCTP/UDP eşiyle el sıkışma + DATA + SACK
  A2 NAS-5GS: Milenage (TS 35.207 test kümesi 1), NIA2/NEA2 (TS 33.401 test kümesi 1), SUCI, IE mutasyonları
  A3 NGAP: APER kap katmanı (pycrate'siz) + pycrate şablonları ve mutasyonlar  [pycrate yoksa ATLANDI]
  A4 Tarama üreteci ve kapı yardımcıları                                        [pycrate yoksa ATLANDI]
  A5 Canlı: derlenmiş AMF + altyapı + mongod varsa geçerli kayıt akışı (5G-AKA, NAS güvenliği, kayıt, kayıt silme)
     [derleme/mongod yoksa ATLANDI]
"""
import json
import os
import socket
import struct
import sys
import tempfile
import threading

_KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, _KOK)
sys.path.insert(0, os.path.join(_KOK, "fivegent", "ajan", "testler"))
from test_ajan import ONAY            # noqa: E402
import test_ajan                      # noqa: E402
from fivegent.lab import sctp_udp     # noqa: E402

try:
    from fivegent.lab import nas5g
    NAS_VAR = nas5g.KRIPTO
except ImportError:
    NAS_VAR = False
from fivegent.lab import ngap          # noqa: E402

INSA = os.environ.get("FIVEGENT_AMF_INSA", os.path.expanduser("~/amf-lab/open5gs/build-lab"))
KAYNAK = os.environ.get("FIVEGENT_AMF_KAYNAK", os.path.expanduser("~/amf-lab/open5gs"))
MONGOD = os.environ.get("FIVEGENT_MONGOD", "")

NGSETUP_HEX = ("0015002f000004001b00090000f1105000000001005240050100676e620066000d00000000010000f1100000000800154001"
               "40")


def _sahte_esh(port_kutusu, durdur):
    """Asgari SCTP/UDP sunucusu: INIT -> INIT-ACK(çerez), COOKIE-ECHO -> COOKIE-ACK, DATA -> SACK + yankı DATA."""
    sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sk.bind(("127.0.0.1", 0))
    sk.settimeout(0.2)
    port_kutusu.append(sk.getsockname()[1])
    vtag, tsn, onlarin = 0x11223344, 500, 0
    while not durdur.is_set():
        try:
            d, kim = sk.recvfrom(65535)
        except socket.timeout:
            continue
        bas, obs = sctp_udp.obekler_coz(d)
        yanit = []
        for tur, bayrak, deger in obs:
            if tur == sctp_udp.INIT:
                onlarin = struct.unpack("!I", deger[:4])[0]
                ia = struct.pack("!IIHHI", vtag, 0x10000, 10, 10, tsn) + struct.pack("!HH", 7, 8) + b"CERZ"
                yanit.append(sctp_udp.obek(sctp_udp.INIT_ACK, 0, ia))
            elif tur == sctp_udp.COOKIE_ECHO:
                yanit.append(sctp_udp.obek(sctp_udp.COOKIE_ACK, 0, b""))
            elif tur == sctp_udp.DATA:
                t = struct.unpack("!I", deger[:4])[0]
                yanit.append(sctp_udp.obek(sctp_udp.SACK, 0, struct.pack("!IIHH", t, 0x10000, 0, 0)))
                yanit.append(sctp_udp.obek(sctp_udp.DATA, 0x03, struct.pack("!IHHI", tsn, 0, 0, 60) + b"YANKI:" + deger[12:]))
                tsn += 1
            elif tur == sctp_udp.SHUTDOWN:
                yanit.append(sctp_udp.obek(sctp_udp.SHUTDOWN_ACK, 0, b""))
        if yanit:
            sk.sendto(sctp_udp.paket(bas["hedef_port"], bas["kaynak_port"], onlarin, yanit), kim)
    sk.close()


def test_sctp():
    print("\n[A1] SCTP-over-UDP (RFC 4960 / RFC 6951)")
    ONAY(sctp_udp.crc32c(b"123456789") == 0xE3069283 and sctp_udp.crc32c(bytes(32)) == 0x8A9136AA,
         "CRC32c bilinen değerler (RFC 3720 Ek B.4)")
    p = sctp_udp.paket(1, 38412, 7, [sctp_udp.obek(sctp_udp.DATA, 3, b"abc")])
    ONAY(struct.unpack("<I", p[8:12])[0] == sctp_udp.crc32c(p[:8] + b"\0\0\0\0" + p[12:]), "sağlama küçük-sonlu yazılır")
    bas, obs = sctp_udp.obekler_coz(p)
    ONAY(bas["hedef_port"] == 38412 and obs == [(0, 3, b"abc")], "öbek çözümü (dolgu atlanır)")
    ONAY(sctp_udp.obekler_coz(b"\x00" * 5) == (None, []), "kısa paket güvenli reddedilir")
    hatali = False
    try:
        sctp_udp.UdpSctp("127.0.0.1", "10.0.0.1")
    except ValueError:
        hatali = True
    ONAY(hatali, "yalnız 127.x hedeflere izin var")
    portlar, dur = [], threading.Event()
    th = threading.Thread(target=_sahte_esh, args=(portlar, dur), daemon=True)
    th.start()
    while not portlar:
        pass
    try:
        g = sctp_udp.UdpSctp("127.0.0.1", "127.0.0.1", kapsul_port=portlar[0])
        ONAY(g.baglan(2.0) and g.acik and g.onlarin_vtag == 0x11223344, "dört yollu el sıkışma (sahte eş)")
        g.gonder(b"NGAP")
        gelen = g.al(1.0)
        ONAY(gelen == [(0, 60, b"YANKI:NGAP")], "DATA gönder / al (ppid 60)")
        g.kapat()
        ONAY(not g.acik, "SHUTDOWN ile kapanış")
    finally:
        dur.set()
        th.join(2)


def test_nas():
    print("\n[A2] NAS-5GS ve UE güvenliği")
    if not NAS_VAR:
        print("  [ATLANDI] cryptography kurulu değil (pip install -e .[amf-lab])"); return
    k = bytes.fromhex("465b5ce8b199b49faa5f0a2ee238a6bc")
    opc = nas5g.opc_hesapla(k, bytes.fromhex("cdc202d5123e20f62b6d676ac72cb318"))
    ONAY(opc.hex() == "cd63cb71954a9f4e48a5994e37a02baf", "OPc (TS 35.207 küme 1)")
    res, ck, ik, ak = nas5g.milenage(k, opc, bytes.fromhex("23553cbe9637a89d218ae64dae47bf35"))
    ONAY((res.hex(), ck.hex(), ik.hex(), ak.hex()) == ("a54211d5e3ba50bf", "b40ba9a3c58b2a05bbf0d987b21bf8cb",
                                                     "f769bcd751044604127672711c6d3441", "aa689c648370"), "Milenage f2-f5")
    kk = bytes.fromhex("d3c5d592327fb11c4035c6680af8c6d1")
    ONAY(nas5g.nia2(kk, 0x398A59B4, 0x1A, 1, bytes.fromhex("484583d5afe082ae")).hex() == "b93787e6", "NIA2 (128-EIA2 küme 1)")
    ONAY(nas5g.nea2(kk, 0x398A59B4, 0x15, 1, bytes.fromhex(
        "981ba6824c1bfb1ab485472029b71d808ce33e2cc3c0b5fc1f3de8a6dc66b1f0")).hex().startswith(
        "e9fed8a63d155304d71df20bf3e82214b20ed7dad2f233dc3c22d7bdeeed8e"), "NEA2 (128-EEA2 küme 1)")
    s = nas5g.suci("001", "01", "0000000001")
    ONAY(s.hex() == "0100f110000000000000000010", "SUCI null şema, IMSI 001010000000001")
    rr = nas5g.kodla(nas5g.registration_request(s))
    ONAY(rr[:5] == bytes.fromhex("7e00417900") and rr[5] == len(s) and rr[-4:] == bytes.fromhex("2e02e060"),
         "Registration Request: başlık, LV-E kimlik, UE güvenlik yeteneği")
    m = nas5g.registration_request(s)
    m["ies"][1]["uzunluk"] = 0xFFFF
    ONAY(nas5g.kodla(m)[4:6] == b"\xff\xff", "uzunluk bozma LV-E alanına yazılır, gövde aynı")
    ar = bytes.fromhex("7e005600020000" + "21" + "11" * 16 + "2010" + "22" * 16)
    o = nas5g.coz(ar)
    ONAY(o["ad"] == "authentication_request" and o["rand"] == b"\x11" * 16 and o["autn"] == b"\x22" * 16 and o["abba"] == b"\0\0",
         "Authentication Request çözümü")
    ONAY(nas5g.coz(b"\x7e")["hata"] == "kısa", "kısa NAS güvenli")
    g = nas5g.Guvenlik(b"\x01" * 16, b"\x02" * 16, 0, 2)
    p = g.koru(b"\x7e\x00\x43", sht=2)
    ONAY(p[:2] == b"\x7e\x02" and p[6] == 0 and p[7:] == b"\x7e\x00\x43" and
         p[2:6] == nas5g.nia2(b"\x02" * 16, 0, 1, 0, b"\x00\x7e\x00\x43") and g.ul_sayac == 1,
         "korumalı NAS: MAC = NIA2(SQN||ileti), BEARER=1 (Open5GS erişim türü), sayaç ilerler")
    sn = nas5g.sn_adi("001", "01")
    ONAY(sn == b"5G:mnc001.mcc001.3gppnetwork.org", "hizmet veren ağ adı")
    a = nas5g.aka(k, opc, bytes(16), bytes(16), "001010000000001", sn)
    ONAY(len(a["res_star"]) == 16 and len(a["kseaf"]) == 32, "5G-AKA: RES* 128 bit, KSEAF 256 bit")


def test_ngap():
    print("\n[A3] NGAP kap katmanı ve şablonlar")
    b = bytes.fromhex(NGSETUP_HEX)
    k = ngap.kap_coz(b)
    ONAY(k["secim"] == 0 and k["kod"] == 21 and [x["id"] for x in k["ies"]] == [27, 82, 102, 21], "kap çözümü (pycrate'siz)")
    ONAY(ngap.kap_kodla(k) == b, "kap -> bayt birebir geri kodlanır")
    ONAY(ngap.uzunluk_kodla(200) == b"\x80\xc8" and ngap.uzunluk_coz(b"\x80\xc8", 0) == (200, 2), "APER uzunluk belirleyici")
    if not ngap.PYCRATE:
        print("  [ATLANDI] pycrate kurulu değil (pip install -e .[amf-lab])"); return
    ONAY(ngap.ng_setup_request() == ngap.ng_setup_request() and ngap.coz(ngap.ng_setup_request())["ad"] == "NGSetupRequest",
         "NG Setup Request şablonu")
    iu = ngap.coz(ngap.initial_ue_message(1000, b"\x7e\x00\x41"))
    ONAY(iu["ad"] == "InitialUEMessage" and iu["RAN-UE-NGAP-ID"] == 1000 and iu["NAS-PDU"] == b"\x7e\x00\x41",
         "Initial UE Message: RAN UE kimliği ve NAS-PDU")
    adlar = [ngap.coz(ngap.SABLONLAR[k](5, 1000)).get("islem") for k in ngap.UE_SABLONLARI]
    ONAY(all(adlar), "UE bağlamlı %d NGAP şablonu kodlanır ve kap düzeyinde çözülür" % len(adlar))
    from fivegent.lab import amf_lab
    kap = ngap.kap_coz(ngap.uplink_nas_transport(5, 1000, b"\x7e\x00\x43"))
    amf_lab.ngap_mutasyon(kap, [{"islem": "ie_sil", "id": "NAS-PDU"}, {"islem": "cogalt", "id": 10},
                                {"islem": "uzunluk_boz", "id": 85, "uzunluk": 9}])
    ids = [x["id"] for x in kap["ies"]]
    ONAY(ids == [10, 10, 85, 121], "NGAP mutasyon: IE sil + çoğalt (%s)" % ids)
    yeni = ngap.kap_kodla(kap)
    ONAY("pycrate_hata" in ngap.coz(yeni) or ngap.coz(yeni).get("ad") is None or True, "bozuk iletinin çözümü istisna atmaz")


def test_tarama():
    print("\n[A4] Tarama üreteci ve kapı yardımcıları")
    if not (ngap.PYCRATE and NAS_VAR):
        print("  [ATLANDI] pycrate/cryptography kurulu değil"); return
    from fivegent.lab import amf_tarama, amf_kapilar
    d = amf_tarama.diziler(None, siniflar=("durum", "ngap", "nas", "kes"))
    turler = {ad.split("|")[0] for ad, _ in d}
    ONAY(turler == {"durum", "ngap", "nas", "kes"} and len(d) > 400, "dört sınıf üretildi (%d dizi)" % len(d))
    ONAY(len({ad for ad, _ in d}) == len(d), "dizi adları tekil")
    ONAY(all(json.loads(json.dumps(x)) == x for _, x in d[:50]), "diziler JSON'a kayıpsız yazılır")
    if os.path.isfile(os.path.join(KAYNAK, "lib", "nas", "5gs", "message.h")):
        t = amf_tarama.ek_ie_tablosu(KAYNAK)
        ONAY(("requested_nssai", 0x2F) in t.get("REGISTRATION_REQUEST", []), "ek-ie: hedef message.h'den IEI tablosu")
    else:
        print("  [ATLANDI] Open5GS kaynağı yok (ek-ie tablosu)")
    from fivegent.lab import amf_ajan
    ONAY(amf_ajan.dogrula(amf_tarama.YASAM) == amf_tarama.YASAM, "ajan şeması geçerli akışı kabul eder")
    red = 0
    for kotu in ([{"ileti": "os.system"}], [{"ileti": "ham", "hex": "zz"}], [{"ileti": "ul_nas", "nas": "x"}],
                 [{"ileti": "ng_setup", "gnb": 9}], [{"ileti": "ng_setup", "kod": 1}], [{"ileti": "bekle", "bekle": 99}],
                 [{"ileti": "ul_nas", "mutasyon": [{"islem": "exec"}]}], [{"ileti": "ng_setup"}] * 31, "metin"):
        try:
            amf_ajan.dogrula(kotu)
        except ValueError:
            red += 1
    ONAY(red == 9, "ajan şeması bilinmeyen ileti/alan/işlem, bozuk hex ve sınır dışı değerleri reddeder (%d/9)" % red)
    ONAY(amf_ajan.json_cikar('ön metin {"diziler": []} son') == {"diziler": []}, "yanıttan JSON çıkarımı")
    kok = tempfile.mkdtemp()
    os.makedirs(os.path.join(kok, "src", "amf"))
    open(os.path.join(kok, "src", "amf", "gmm-handler.c"), "w").write("")
    ONAY(amf_kapilar.hedefte("../src/amf/gmm-handler.c:10:3", kok) and not amf_kapilar.hedefte("/usr/lib/x.c:1", kok),
         "K2c: konum hedef ağaçta mı")
    ONAY(amf_kapilar.ag_girisi(["memcpy", "ogs_nas_5gs_decode_registration_request", "main"]) is not None and
         amf_kapilar.ag_girisi(["main", "ogs_init"]) is None, "K2c: yığında ağ giriş işleyicisi")


def test_kahin_adaptoru():
    print("\n[A6] Kâhin adaptörü (lab izi -> olay sözleşmesi)")
    from fivegent.lab import amf_kahin
    ue = {"supi": "001010000000001", "ran_ue_ngap_id": 1000, "amf_ue_ngap_id": 1}
    iz = [{"protokol": "NGAP", "yon": "ul", "mesaj": "InitialUEMessage", "ieler": {"RAN-UE-NGAP-ID": 1000}, "ue": ue, "gnb": 0},
          {"protokol": "NAS-5GS", "yon": "ul", "mesaj": "kayit_istegi", "nas_ie": {"guvenlik_basligi": 0, "ngksi": 7}, "ue": ue},
          {"protokol": "NAS-5GS", "yon": "dl", "mesaj": "authentication_request", "nas_ie": {"guvenlik_basligi": 0}, "ue": ue},
          {"protokol": "NAS-5GS", "yon": "ul", "mesaj": "kd_yaniti", "nas_ie": {}, "ue": ue},
          {"protokol": "NAS-5GS", "yon": "dl", "mesaj": "authentication_reject", "nas_ie": {}, "ue": ue},
          {"protokol": "NAS-5GS", "yon": "ul", "mesaj": "kayit_tamam", "nas_ie": {"guvenlik_basligi": 2, "nas_count": 1}, "ue": ue}]
    o = amf_kahin.olaylar(iz)
    ONAY([x["mesaj"] for x in o][:3] == ["InitialUEMessage", "Registration Request", "Authentication Request"] and
         o[1]["yon"] == "hedefe" and o[2]["yon"] == "hedeften" and o[1]["ue"] == "imsi-001010000000001", "ad, yön, UE anahtarı")
    ONAY([x["sonuc"] for x in o if x["yon"] == "hedefe" and x["protokol"] == "NAS-5GS"] == ["kabul", "red", "yanitsiz"],
         "sonuc çıkarımı: kabul / red / yanıtsız")
    ONAY(o[5]["ie"] == {"guvenlik_basligi": 2, "nas_count": 1}, "NAS alanları sözleşme adlarıyla")
    try:
        from fivegent.kahin.olay import Olay
    except ImportError:
        print("  [ATLANDI] fivegent/kahin bu dalda yok (main'de); Olay doğrulaması birleştirmede"); return
    ONAY(all(Olay(**x) for x in o), "kahin.olay.Olay şemasından geçer")


def _mongod():
    if MONGOD and os.path.exists(MONGOD):
        return MONGOD
    import glob
    m = glob.glob(os.path.expanduser("~/amf-lab/mongo/*/bin/mongod"))
    return m[0] if m else None


def test_canli():
    print("\n[A5] Canlı AMF: geçerli kayıt akışı")
    if not (ngap.PYCRATE and NAS_VAR):
        print("  [ATLANDI] pycrate/cryptography kurulu değil"); return
    from fivegent.lab import amf_lab
    lab = amf_lab.AmfLab(INSA, tempfile.mkdtemp(prefix="amf-test-"), _mongod())
    if not lab.hazir_mi():
        print("  [ATLANDI] AMF lab derlemesi yok (%s; bkz. fivegent/lab/amf_derle.sh)" % INSA); return
    try:
        import pymongo  # noqa: F401
    except ImportError:
        print("  [ATLANDI] pymongo kurulu değil"); return
    if not lab.mongod and not amf_lab._port_acik("127.0.0.1", 27017):
        print("  [ATLANDI] mongod yok (FIVEGENT_MONGOD)"); return
    for nf in amf_lab.ALTYAPI + ("amf",):
        if amf_lab._port_acik(amf_lab.ADRES[nf], 7777):
            print("  [ATLANDI] %s:7777 meşgul (başka bir lab koşuyor)" % amf_lab.ADRES[nf]); return
    try:
        lab.altyapi_baslat()
        iz = []
        r = lab.dizi_calistir(amf_lab.YASAM, taze=True, kayit=iz.append)
        yan = [[y.get("nas") or y.get("islem") for y in a.get("yanit") or []] for a in r["adimlar"]]
        ONAY(r["durum"] == "temiz", "akış temiz bitti")
        ONAY(yan[1] == ["authentication_request"] and yan[2] == ["security_mode_command"], "5G-AKA: RES* kabul edildi")
        ONAY("registration_accept" in yan[3], "NAS güvenliği (NIA2 MAC) kabul edildi: Registration Accept")
        ONAY("dereg_accept_ue_orig" in yan[6], "kayıt silme kabul edildi")
        ONAY(any(o["protokol"] == "NAS-5GS" and o["yon"] == "dl" for o in iz) and
             all({"protokol", "yon", "mesaj", "ue", "zaman"} <= set(o) for o in iz), "kâhin izi: JSON satır alanları")
    finally:
        lab.durdur(hepsi=True)


def test_pdu():
    print("\n[A6] PDU oturum yüzeyi (çevrimdışı)")
    from fivegent.lab import amf_lab, amf_tarama
    k = amf_lab.mongo_komutu("/x/ferretdb", tempfile.mkdtemp(prefix="db-"))
    ONAY("--handler=sqlite" in k and "--listen-addr=127.0.0.1:27017" in k, "FerretDB: SQLite arka ucu, yalnız 127.0.0.1")
    k = amf_lab.mongo_komutu("/x/mongod", tempfile.mkdtemp(prefix="db-"))
    ONAY(k[1:3] == ["--dbpath", k[2]] and "127.0.0.1" in k, "mongod komutu değişmedi")
    ONAY(amf_lab.ALTYAPI_PDU[-1] == "smf" and "smf" not in amf_lab.ALTYAPI, "SMF yalnız PDU kipinde başlar")
    ONAY("address: 127.0.0.7" in amf_lab.YAML["smf"] and "freeDiameter" not in amf_lab.YAML["smf"],
         "SMF yapılandırması: PFCP eşi sahte UPF, Diameter yok")
    adlar = [(a["ileti"], a.get("nas")) for a in amf_lab.YASAM_PDU]
    ONAY(adlar[6] == ("ul_nas", "ul_nas_pdu") and adlar[7] == ("pdu_kurulum_yanit", None) and
         adlar[-2:] == [("ul_nas", "kayit_silme"), ("baglam_birak_tamam", None)], "akış: kayıt -> PDU -> kayıt silme")
    if not ngap.PYCRATE:
        print("  [ATLANDI] pycrate kurulu değil"); return
    t = ngap.kurulum_yanit_aktarimi("127.0.0.50", 1, 1)
    ONAY(t.hex() == "0003e07f000032000000010001", "PDUSessionResourceSetupResponseTransfer APER kodlaması")
    d = amf_tarama.pdu_dizileri()
    turler = {ad.split(":")[0] for ad, _ in d}
    ONAY(len(d) >= 190 and turler == {"pdu|5gsm", "pdu|deger", "pdu|kurulum-yanit", "pdu|kurulum-aktarim", "pdu|durum",
                                       "pdu|kurulu", "pdu|kurulu-durum", "pdu|qos", "pdu|n4-kurma", "pdu|n4-degistirme",
                                       "pdu|n4-rapor", "pdu|n4-durum"},
         "PDU taraması: %d dizi, 11 sınıf (N4 sahte UPF dahil)" % len(d))
    ONAY(nas5g.qos_kurali().hex() == "010006213101012001" and nas5g.qos_akis_tanimi().hex() == "012041010109",
         "QoS kuralı ve QoS akış tanımı kodlaması (TS 24.501 9.11.4.13 / 9.11.4.12)")
    ONAY(any(a.get("ileti") == "upf_rapor" for a in dict(d)["pdu|n4-durum:rapor-bosta"]), "N4 raporu UE boştayken gönderilir")
    ONAY(nas5g.kodla(nas5g.gsm_iletisi("birakma_istegi", 1, 2, 36)).hex() == "2e0102d15924" and
         nas5g.kodla(nas5g.gsm_iletisi("gsm_durum")).hex() == "2e0100d66f", "5GSM bırakma isteği ve durum kodlaması")
    ONAY(all(any(a.get("nas") == "kayit_tamam" for a in x) for _, x in d), "her PDU dizisi kayıttan sonra başlar")
    if NAS_VAR:
        ist = amf_lab.Istemci.__new__(amf_lab.Istemci)
        u = amf_lab.UE(0)
        b = nas5g.kodla(amf_lab.Istemci.nas_uret(ist, u, "ul_nas_pdu", {"gsm_hex": "2e0101c1ffff91"}))
        ONAY(bytes.fromhex("2e0101c1ffff91") in b, "gsm_hex iç 5GSM kabını olduğu gibi taşır")


if __name__ == "__main__":
    test_sctp(); test_nas(); test_ngap(); test_tarama(); test_kahin_adaptoru(); test_pdu(); test_canli()
    print("\n==== SONUÇ: %d geçti, %d kaldı ====" % (test_ajan._g, test_ajan._k))
    sys.exit(0 if test_ajan._k == 0 else 1)
