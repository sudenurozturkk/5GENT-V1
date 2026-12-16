"""NAS-5GS (TS 24.501) kodlayıcı/çözücü ve UE tarafı güvenlik (5G-AKA, NIA2/NEA2) — canlı AMF labı için.

Tasarım: düz (plain) NAS iletisi = başlık (EPD, güvenlik başlık türü, ileti türü) + IE LİSTESİ. Her IE biçimiyle
(V, LV, LV-E, TV, TV1, TLV, TLV-E) tutulur; böylece durumlu tarama IE'yi silebilir, çoğaltabilir, değerini ya da
uzunluk alanını bozabilir (PFCP desenlerinin NAS karşılığı). Güvenlik korumalı ileti `koru()` ile sarılır.

Güvenlik: Milenage (TS 35.206) -> RES, CK, IK, AK; TS 33.501 Ek A KDF ile RES*, KAUSF, KSEAF, KAMF, KNASint/KNASenc.
NIA2 = AES-CMAC, NEA2 = AES-CTR (TS 33.401 Ek B). Open5GS, BEARER girdisi olarak erişim türünü (3GPP = 1) kullanır
(src/amf/nas-security.c); burada da öyle. AES için `cryptography` gerekir (isteğe bağlı bağımlılık: `amf-lab`).

Kapsam: kendi başlattığımız Open5GS AMF'ine karşı, test abonesinin (kendi yazdığımız K/OPc) anahtarlarıyla.
"""
import hashlib
import hmac
import struct

try:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.primitives import cmac as _cmac
    KRIPTO = True
except ImportError:                      # pragma: no cover - ortam bağımlı
    KRIPTO = False

EPD_5GMM, EPD_5GSM = 0x7E, 0x2E

# 5GMM ileti türleri (TS 24.501 Tablo 9.7.1)
TUR = {
    "registration_request": 0x41, "registration_accept": 0x42, "registration_complete": 0x43, "registration_reject": 0x44,
    "dereg_request_ue_orig": 0x45, "dereg_accept_ue_orig": 0x46, "dereg_request_ue_term": 0x47, "dereg_accept_ue_term": 0x48,
    "service_request": 0x4C, "service_reject": 0x4D, "service_accept": 0x4E, "configuration_update_command": 0x54,
    "configuration_update_complete": 0x55, "authentication_request": 0x56, "authentication_response": 0x57,
    "authentication_reject": 0x58, "authentication_failure": 0x59, "authentication_result": 0x5A,
    "identity_request": 0x5B, "identity_response": 0x5C, "security_mode_command": 0x5D, "security_mode_complete": 0x5E,
    "security_mode_reject": 0x5F, "gmm_status": 0x64, "notification": 0x65, "notification_response": 0x66,
    "ul_nas_transport": 0x67, "dl_nas_transport": 0x68,
}
TUR_AD = {v: k for k, v in TUR.items()}


# ====================================================================== kodlama
def ie(ad, bicim, deger, iei=None):
    return {"ad": ad, "bicim": bicim, "iei": iei, "deger": bytes(deger)}


def ie_kodla(x, uzunluk=None):
    """Tek IE. uzunluk verilirse uzunluk alanına gerçek uzunluk yerine o yazılır (bozma)."""
    b, d, iei = x["bicim"], x["deger"], x.get("iei")
    u = len(d) if uzunluk is None else uzunluk
    if b == "V":
        return d
    if b == "TV1":                          # yarım baytlık IEI + yarım baytlık değer
        return bytes([((iei & 0xF) << 4) | (d[0] & 0xF if d else 0)])
    if b == "LV":
        return bytes([u & 0xFF]) + d
    if b == "LV-E":
        return struct.pack("!H", u & 0xFFFF) + d
    if b == "TV":
        return bytes([iei]) + d
    if b == "TLV":
        return bytes([iei, u & 0xFF]) + d
    if b == "TLV-E":
        return bytes([iei]) + struct.pack("!H", u & 0xFFFF) + d
    raise ValueError("bilinmeyen IE biçimi: %s" % b)


def kodla(ileti):
    """ileti: {"epd", "tur" (ad ya da sayı), "ies": [...], "sm_baslik"?: bytes (5GSM: PSI+PTI)}"""
    tur = ileti["tur"]
    tur = TUR[tur] if isinstance(tur, str) else tur
    if ileti.get("epd", EPD_5GMM) == EPD_5GSM:
        bas = bytes([EPD_5GSM]) + ileti.get("sm_baslik", b"\x01\x01") + bytes([tur])
    else:
        bas = bytes([EPD_5GMM, 0, tur])
    return bas + b"".join(ie_kodla(x, x.get("uzunluk")) for x in ileti["ies"])


def bcd(rakamlar):
    r = [int(c, 16) if c != "f" else 0xF for c in rakamlar]
    if len(r) % 2:
        r.append(0xF)
    return bytes((r[i + 1] << 4) | r[i] for i in range(0, len(r), 2))


def plmn(mcc="001", mnc="01"):
    m3 = int(mnc[2]) if len(mnc) == 3 else 0xF
    return bytes([(int(mcc[1]) << 4) | int(mcc[0]), (m3 << 4) | int(mcc[2]), (int(mnc[1]) << 4) | int(mnc[0])])


def suci(mcc="001", mnc="01", msin="0000000001", yonlendirme="0000"):
    """SUCI, null koruma şeması (TS 24.501 9.11.3.4)."""
    ri = yonlendirme.ljust(4, "f")
    return bytes([0x01]) + plmn(mcc, mnc) + bcd(ri) + bytes([0x00, 0x00]) + bcd(msin)


def imeisv(rakamlar="4370816125816151"):
    r = [int(c) for c in rakamlar]
    ilk = (r[0] << 4) | (1 << 3 if len(r) % 2 else 0) | 0x05
    kalan = r[1:]
    if len(kalan) % 2:
        kalan.append(0xF)
    return bytes([ilk]) + bytes((kalan[i + 1] << 4) | kalan[i] for i in range(0, len(kalan), 2))


def ue_guv_yetenek(ea=0xE0, ia=0x60):
    """EA0-2, IA1-2 (Open5GS varsayılan sırası NIA2 + NEA0 seçer)."""
    return bytes([ea, ia])


# ---------------------------------------------------------------- UL iletileri
def registration_request(kimlik, ngksi=7, kayit_turu=1, ea=0xE0, ia=0x60, ek=()):
    return {"tur": "registration_request", "ies": [
        ie("ngksi_kayit_turu", "V", [((ngksi & 0xF) << 4) | 0x08 | (kayit_turu & 0x7)]),
        ie("mobil_kimlik", "LV-E", kimlik),
        ie("ue_guvenlik_yetenegi", "TLV", ue_guv_yetenek(ea, ia), 0x2E),
        *ek]}


def authentication_response(res_star):
    return {"tur": "authentication_response", "ies": [ie("res_star", "TLV", res_star, 0x2D)]}


def authentication_failure(neden=21, auts=None):
    ies = [ie("neden", "V", [neden])]
    if auts is not None:
        ies.append(ie("auts", "TLV", auts, 0x30))
    return {"tur": "authentication_failure", "ies": ies}


def security_mode_complete(imeisv_b=None, kap=None):
    ies = [ie("imeisv", "TLV-E", imeisv_b if imeisv_b is not None else imeisv(), 0x77)]
    if kap is not None:
        ies.append(ie("nas_kabi", "TLV-E", kap, 0x71))
    return {"tur": "security_mode_complete", "ies": ies}


def security_mode_reject(neden=23):
    return {"tur": "security_mode_reject", "ies": [ie("neden", "V", [neden])]}


def registration_complete():
    return {"tur": "registration_complete", "ies": []}


def identity_response(kimlik):
    return {"tur": "identity_response", "ies": [ie("mobil_kimlik", "LV-E", kimlik)]}


def deregistration_request(kimlik, ngksi=0, kapanis=False):
    return {"tur": "dereg_request_ue_orig", "ies": [
        ie("ngksi_kayitsil_turu", "V", [((ngksi & 0xF) << 4) | (0x08 if kapanis else 0) | 0x01]),
        ie("mobil_kimlik", "LV-E", kimlik)]}


def deregistration_accept_ue_term():
    return {"tur": "dereg_accept_ue_term", "ies": []}


def service_request(s_tmsi, ngksi=0, hizmet=1):
    return {"tur": "service_request", "ies": [
        ie("ngksi_hizmet_turu", "V", [((ngksi & 0xF) << 4) | (hizmet & 0xF)]),
        ie("s_tmsi", "LV-E", s_tmsi)]}


def configuration_update_complete():
    return {"tur": "configuration_update_complete", "ies": []}


def gmm_status(neden=111):
    return {"tur": "gmm_status", "ies": [ie("neden", "V", [neden])]}


def pdu_session_establishment_request(psi=1, pti=1):
    return {"epd": EPD_5GSM, "tur": 0xC1, "sm_baslik": bytes([psi, pti]), "ies": [
        ie("butunluk_azami_hiz", "V", b"\xff\xff"),
        ie("pdu_oturum_turu", "TV1", [1], 0x9)]}


# Kurulmuş oturum üzerindeki 5GSM iletileri (TS 24.501 8.3). Yalnız zorunlu alanlar; isteğe bağlı 5GSM nedeni IEI 0x59.
GSM_TUR = {"degistirme_istegi": 0xC9, "degistirme_tamam": 0xCC, "birakma_istegi": 0xD1, "birakma_tamam": 0xD4,
           "gsm_durum": 0xD6}


def qos_kurali(qri=1, islem=1, filtreler=((3, 1, b"\x01"),), oncelik=0x20, qfi=1, dqr=0, filtre_sayisi=None, uzunluk=None):
    """TS 24.501 9.11.4.13 QoS kuralı. filtreler: (yön, kimlik, içerik) — içerik bileşen türü+değer (0x01: hepsi eşleşir)."""
    fl = b"".join(bytes([((y & 3) << 4) | (k & 0xF), len(c)]) + c for y, k, c in filtreler)
    n = len(filtreler) if filtre_sayisi is None else filtre_sayisi
    govde = bytes([((islem & 7) << 5) | ((dqr & 1) << 4) | (n & 0xF)]) + fl + bytes([oncelik & 0xFF, qfi & 0x3F])
    return bytes([qri & 0xFF]) + struct.pack("!H", (len(govde) if uzunluk is None else uzunluk) & 0xFFFF) + govde


def qos_akis_tanimi(qfi=1, islem=1, parametreler=((1, b"\x09"),), e=1, sayi=None):
    """TS 24.501 9.11.4.12 QoS akış tanımı. parametreler: (kimlik, içerik); 1 = 5QI."""
    n = len(parametreler) if sayi is None else sayi
    return (bytes([qfi & 0x3F, (islem & 7) << 5, ((e & 1) << 6) | (n & 0x3F)]) +
            b"".join(bytes([k & 0xFF, len(c)]) + c for k, c in parametreler))


def gsm_iletisi(ad, psi=1, pti=0, neden=None, qos_kurallari=None, qos_akislari=None):
    ies = []
    if ad == "degistirme_istegi":
        if qos_kurallari is not None:
            ies.append(ie("istenen_qos_kurallari", "TLV-E", qos_kurallari, 0x7A))
        if qos_akislari is not None:
            ies.append(ie("istenen_qos_akislari", "TLV-E", qos_akislari, 0x79))
    if ad == "gsm_durum":
        ies.append(ie("gsm_neden", "V", [neden if neden is not None else 111]))
    elif neden is not None:
        ies.append(ie("gsm_neden", "TV", [neden], 0x59))
    return {"epd": EPD_5GSM, "tur": GSM_TUR[ad], "sm_baslik": bytes([psi, pti]), "ies": ies}


def ul_nas_transport(yuk, psi=1, istek_turu=1, dnn="internet", sst=1, kap_turu=1):
    ies = [ie("yuk_kabi_turu", "V", [kap_turu & 0xF]), ie("yuk_kabi", "LV-E", yuk),
           ie("pdu_oturum_kimligi", "TV", [psi], 0x12)]
    if istek_turu is not None:
        ies.append(ie("istek_turu", "TV1", [istek_turu], 0x8))
    if sst is not None:
        ies.append(ie("s_nssai", "TLV", [sst], 0x22))
    if dnn is not None:
        d = dnn.encode()
        ies.append(ie("dnn", "TLV", bytes([len(d)]) + d, 0x25))
    return {"tur": "ul_nas_transport", "ies": ies}


# ====================================================================== çözme (DL)
def _tlv_tara(veri, i, tv1=(), tv=None, tlv_e=()):
    """İsteğe bağlı IE'leri tara: {iei: değer}. tv: {iei: sabit_uzunluk}."""
    out = {}
    tv = tv or {}
    while i < len(veri):
        iei = veri[i]
        if (iei >> 4) in tv1 and iei >> 4 >= 0x8:
            out[iei >> 4] = iei & 0xF
            i += 1
        elif iei in tv:
            out[iei] = veri[i + 1:i + 1 + tv[iei]]
            i += 1 + tv[iei]
        elif iei in tlv_e or (0x70 <= iei <= 0x7F):
            if i + 3 > len(veri):
                break
            u = struct.unpack("!H", veri[i + 1:i + 3])[0]
            out[iei] = veri[i + 3:i + 3 + u]
            i += 3 + u
        else:
            if i + 2 > len(veri):
                break
            u = veri[i + 1]
            out[iei] = veri[i + 2:i + 2 + u]
            i += 2 + u
    return out


def coz(veri):
    """Düz ya da korumalı NAS -> sözlük. Korumalı iletide iç ileti `ic` altında (şifresiz kabul; şifreli ise `sifreli`)."""
    if not veri or len(veri) < 3:
        return {"hata": "kısa", "uzunluk": len(veri or b"")}
    epd, sht = veri[0], veri[1] & 0x0F
    if epd == EPD_5GMM and sht != 0:
        if len(veri) < 7:
            return {"hata": "kısa korumalı"}
        return {"epd": epd, "sht": sht, "mac": veri[2:6].hex(), "sqn": veri[6], "ic_ham": veri[7:], "ic": coz(veri[7:])}
    if epd == EPD_5GSM:
        return {"epd": epd, "psi": veri[1], "pti": veri[2], "tur": veri[3] if len(veri) > 3 else None,
                "ad": "5gsm_%02x" % (veri[3] if len(veri) > 3 else 0)}
    tur = veri[2]
    o = {"epd": epd, "sht": 0, "tur": tur, "ad": TUR_AD.get(tur, "bilinmeyen_%02x" % tur)}
    g = veri[3:]
    try:
        if tur == TUR["authentication_request"]:
            o["ngksi"] = g[0] & 0x7
            abba_u = g[1]
            o["abba"] = g[2:2 + abba_u]
            ops = _tlv_tara(g, 2 + abba_u, tv={0x21: 16})
            o["rand"], o["autn"] = ops.get(0x21), ops.get(0x20)
        elif tur == TUR["security_mode_command"]:
            o["sifreleme"], o["butunluk"] = g[0] >> 4, g[0] & 0x0F
            o["ngksi"] = g[1] & 0x7
            u = g[2]
            o["tekrar_yetenek"] = g[3:3 + u]
            ops = _tlv_tara(g, 3 + u, tv1=(0xE, 0xD))
            o["imeisv_iste"] = 0xE in ops
        elif tur == TUR["registration_accept"]:
            u = g[0]
            o["sonuc"] = g[1:1 + u]
            ops = _tlv_tara(g, 1 + u, tv1=(0x9, 0xA, 0xB, 0xF), tlv_e=(0x77, 0x72, 0x74, 0x7A, 0x7B, 0x7C, 0x70))
            if 0x77 in ops:
                o["guti"] = ops[0x77]
        elif tur in (TUR["registration_reject"], TUR["service_reject"], TUR["gmm_status"], TUR["security_mode_reject"]):
            o["neden"] = g[0] if g else None
        elif tur == TUR["dl_nas_transport"]:
            o["yuk_turu"] = g[0] & 0xF
            u = struct.unpack("!H", g[1:3])[0]
            o["yuk"] = g[3:3 + u]
            ops = _tlv_tara(g, 3 + u, tv={0x12: 1, 0x37: 1})
            if 0x58 in ops:
                o["neden"] = ops[0x58][0] if len(ops[0x58]) else None
        elif tur == TUR["identity_request"]:
            o["kimlik_turu"] = g[0] & 0x7
        elif tur == TUR["dereg_request_ue_term"]:
            o["tur_bayt"] = g[0]
    except (IndexError, struct.error) as e:
        o["cozme_hatasi"] = str(e)
    return o


# ====================================================================== güvenlik
def _aes(k, blok):
    e = Cipher(algorithms.AES(k), modes.ECB()).encryptor()
    return e.update(blok) + e.finalize()


def _xor(a, b):
    return bytes(x ^ y for x, y in zip(a, b))


def _rot(x, bayt):
    return x[bayt:] + x[:bayt]


def opc_hesapla(k, op):
    return _xor(_aes(k, op), op)


def milenage(k, opc, rand):
    """-> (RES, CK, IK, AK). TS 35.206 f2-f5 (r2=0, r3=32, r4=64 bit; c2..c4 = 1, 2, 4)."""
    temp = _aes(k, _xor(rand, opc))
    def cik(r, c):
        return _xor(_aes(k, _xor(_rot(_xor(temp, opc), r), b"\x00" * 15 + bytes([c]))), opc)
    o2 = cik(0, 1)
    return o2[8:16], cik(4, 2), cik(8, 4), o2[0:6]


def kdf(anahtar, fc, *parametreler):
    s = bytes([fc])
    for p in parametreler:
        s += p + struct.pack("!H", len(p))
    return hmac.new(anahtar, s, hashlib.sha256).digest()


def sn_adi(mcc="001", mnc="01"):
    return ("5G:mnc%03d.mcc%03d.3gppnetwork.org" % (int(mnc), int(mcc))).encode()


def aka(k, opc, rand, autn, supi, sn):
    """5G-AKA UE tarafı: RES* ve KAMF. supi: '001010000000001' (IMSI rakamları), sn: sn_adi()."""
    res, ck, ik, ak = milenage(k, opc, rand)
    sqn_ak = autn[:6]
    res_star = kdf(ck + ik, 0x6B, sn, rand, res)[16:]
    kausf = kdf(ck + ik, 0x6A, sn, sqn_ak)
    kseaf = kdf(kausf, 0x6C, sn)
    return {"res": res, "res_star": res_star, "kausf": kausf, "kseaf": kseaf, "ck": ck, "ik": ik, "ak": ak,
            "sqn": _xor(sqn_ak, ak)}


def kamf(kseaf, supi, abba=b"\x00\x00"):
    return kdf(kseaf, 0x6D, supi.encode(), abba)


def nas_anahtarlari(kamf_, sifreleme, butunluk):
    """-> (KNASenc, KNASint), her biri 128 bit (KDF çıktısının alt yarısı)."""
    kenc = kdf(kamf_, 0x69, b"\x01", bytes([sifreleme]))[16:]
    kint = kdf(kamf_, 0x69, b"\x02", bytes([butunluk]))[16:]
    return kenc, kint


def nia2(anahtar, sayac, tasiyici, yon, ileti):
    c = _cmac.CMAC(algorithms.AES(anahtar))
    c.update(struct.pack("!I", sayac) + bytes([(tasiyici << 3) | (yon << 2), 0, 0, 0]) + ileti)
    return c.finalize()[:4]


def nea2(anahtar, sayac, tasiyici, yon, ileti):
    iv = struct.pack("!I", sayac) + bytes([(tasiyici << 3) | (yon << 2)]) + b"\x00" * 11
    e = Cipher(algorithms.AES(anahtar), modes.CTR(iv)).encryptor()
    return e.update(ileti) + e.finalize()


class Guvenlik:
    """UE NAS güvenlik bağlamı (tek UE). Yalnız NIA0/NIA2 ve NEA0/NEA2."""
    YON_UL, YON_DL = 0, 1

    def __init__(self, kenc, kint, sifreleme, butunluk, tasiyici=1):
        self.kenc, self.kint, self.sifreleme, self.butunluk, self.tasiyici = kenc, kint, sifreleme, butunluk, tasiyici
        self.ul_sayac = 0
        self.dl_sayac = 0

    def koru(self, duz, sht=2, sayac=None, mac_boz=False):
        """Düz NAS -> korumalı NAS. sht: 2 bütünlük+şifreli, 4 yeni bağlamla (Security Mode Complete), 1 yalnız bütünlük."""
        n = self.ul_sayac if sayac is None else sayac
        govde = duz
        if sht in (2, 4) and self.sifreleme == 2:
            govde = nea2(self.kenc, n, self.tasiyici, self.YON_UL, duz)
        sqn_govde = bytes([n & 0xFF]) + govde
        mac = nia2(self.kint, n, self.tasiyici, self.YON_UL, sqn_govde) if self.butunluk == 2 else b"\x00" * 4
        if mac_boz:
            mac = bytes([mac[0] ^ 0xFF]) + mac[1:]
        if sayac is None:
            self.ul_sayac = (self.ul_sayac + 1) & 0xFFFFFF
        return bytes([EPD_5GMM, sht]) + mac + sqn_govde

    def ac(self, korunmus):
        """DL korumalı NAS -> düz NAS (şifre çözülür; MAC denetlenmez, yalnız raporlanır)."""
        sht, sqn, govde = korunmus[1] & 0xF, korunmus[6], korunmus[7:]
        n = (self.dl_sayac & 0xFFFF00) | sqn
        if sqn < (self.dl_sayac & 0xFF):
            n += 0x100
        self.dl_sayac = n + 1
        if sht in (2, 4) and self.sifreleme == 2:
            govde = nea2(self.kenc, n, self.tasiyici, self.YON_DL, govde)
        return govde
