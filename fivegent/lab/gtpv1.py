"""GTPv1-C (TS 29.060) en küçük kodlayıcısı: Gn/Gp üzerinden SGSN rolünde SMF'ye (GGSN/PGW-C) istek göndermek için.

IE biçimi: tür < 128 TV (sabit uzunluk, TV_UZUNLUK), tür >= 128 TLV (2 bayt uzunluk). Mutasyonlar üst düzey IE listesinde
çalışır; TV bir IE'ye farklı uzunlukta değer koymak bilerek çerçeveyi bozar (bozuk-alan sınıfı).
"""
import socket
import struct

MESAJ = {"echo_request": 1, "echo_response": 2, "create_pdp_context_request": 16, "create_pdp_context_response": 17,
         "update_pdp_context_request": 18, "update_pdp_context_response": 19, "delete_pdp_context_request": 20,
         "delete_pdp_context_response": 21, "error_indication": 26}
IE = {"cause": 1, "imsi": 2, "rai": 3, "recovery": 14, "selection_mode": 15, "teid_data_i": 16, "teid_c": 17,
      "teardown_ind": 19, "nsapi": 20, "charging_characteristics": 26, "charging_id": 127, "end_user_address": 128,
      "apn": 131, "pco": 132, "gsn_address": 133, "msisdn": 134, "qos_profile": 135, "common_flags": 148, "rat_type": 151,
      "uli": 152, "ms_time_zone": 153, "imei": 154, "apn_ambr": 198}
TV_UZUNLUK = {1: 1, 2: 8, 3: 6, 4: 4, 5: 4, 8: 1, 11: 1, 12: 3, 13: 1, 14: 1, 15: 1, 16: 4, 17: 4, 18: 5, 19: 1, 20: 1,
              21: 1, 26: 2, 27: 2, 28: 2, 29: 1, 127: 4}
VARSAYILAN = {"imsi": "001010000000002", "msisdn": "821012345679", "apn": "internet", "sgsn_ip": "127.0.0.63",
              "teid_c": 0x8001, "teid_u": 0x9001, "nsapi": 5}
PORT = 2123


def _ad(tip):
    for k, v in IE.items():
        if v == tip:
            return k
    return "ie%d" % tip


def tbcd(rakam):
    rakam = rakam + "f" * (len(rakam) % 2)
    return bytes(int(rakam[i + 1], 16) << 4 | int(rakam[i], 16) for i in range(0, len(rakam), 2))


def ie(ad, deger):
    return {"tip": IE[ad] if isinstance(ad, str) else ad, "deger": deger}


def ie_kodla(x):
    t, v = x["tip"], x["deger"]
    if t < 128:
        return bytes([t]) + v
    return bytes([t]) + struct.pack("!H", x.get("uzunluk", len(v))) + v


def mesaj_kodla(tip, ies, seq, teid=0):
    govde = struct.pack("!HBB", seq & 0xFFFF, 0, 0) + b"".join(ie_kodla(x) for x in ies)
    return bytes([0x32, tip]) + struct.pack("!HI", len(govde), teid) + govde


def sablon(ad, p=None):
    p = dict(VARSAYILAN, **(p or {}))
    sgsn = socket.inet_aton(p["sgsn_ip"])
    if ad == "echo_request":
        return MESAJ[ad], [ie("recovery", b"\x01")]
    if ad == "create_pdp_context_request":
        return MESAJ[ad], [
            ie("imsi", tbcd(p["imsi"])), ie("rai", b"\x00\xf1\x10\x00\x01\x01"), ie("recovery", b"\x01"),
            ie("selection_mode", b"\xfc"), ie("teid_data_i", struct.pack("!I", p["teid_u"])),
            ie("teid_c", struct.pack("!I", p["teid_c"])), ie("nsapi", bytes([p["nsapi"]])),
            ie("charging_characteristics", b"\x08\x00"), ie("end_user_address", b"\xf1\x21"),
            ie("apn", bytes([len(p["apn"])]) + p["apn"].encode()),
            ie("pco", bytes.fromhex("8080211001000010810600000000830600000000000d00000a00")),
            ie("gsn_address", sgsn), ie("gsn_address", sgsn), ie("msisdn", b"\x91" + tbcd(p["msisdn"])),
            ie("qos_profile", bytes.fromhex("081b921f7396fefe742b1040")), ie("rat_type", b"\x01"),
            ie("uli", b"\x00\x00\xf1\x10\x00\x01\x00\x01"), ie("ms_time_zone", b"\x00\x00"),
            ie("imei", tbcd("3584311111111112"))]
    if ad == "update_pdp_context_request":
        return MESAJ[ad], [
            ie("rai", b"\x00\xf1\x10\x00\x01\x01"), ie("recovery", b"\x01"),
            ie("teid_data_i", struct.pack("!I", p["teid_u"] + 1)), ie("teid_c", struct.pack("!I", p["teid_c"] + 1)),
            ie("nsapi", bytes([p["nsapi"]])), ie("gsn_address", sgsn), ie("gsn_address", sgsn),
            ie("qos_profile", bytes.fromhex("081b921f7396fefe742b1040")), ie("rat_type", b"\x01"),
            ie("uli", b"\x00\x00\xf1\x10\x00\x01\x00\x01")]
    if ad == "delete_pdp_context_request":
        return MESAJ[ad], [ie("teardown_ind", b"\x01"), ie("nsapi", bytes([p["nsapi"]]))]
    raise ValueError("bilinmeyen GTPv1 şablonu: " + ad)


def mutasyon_uygula(ies, m):
    """m: {"islem": "sil"|"deger"|"cogalt"|"uzunluk_boz"|"ekle", "ie": ad, "sira": n (aynı türün kaçıncısı), ...}"""
    out = [dict(x) for x in ies]
    islem = m["islem"]
    if islem == "ekle":
        out.append({"tip": int(m["tip"]), "deger": bytes.fromhex(m.get("hex", ""))})
        return out
    tip = IE[m["ie"]]
    adaylar = [i for i, x in enumerate(out) if x["tip"] == tip]
    if not adaylar:
        raise ValueError("mesajda IE yok: " + m["ie"])
    i = adaylar[min(m.get("sira", 0), len(adaylar) - 1)]
    if islem == "sil":
        del out[i]
    elif islem == "deger":
        out[i]["deger"] = bytes.fromhex(m["hex"])
    elif islem == "uzunluk_boz":
        if tip < 128:
            raise ValueError("TV IE'nin uzunluk alanı yok")
        out[i]["uzunluk"] = int(m["uzunluk"])
    elif islem == "cogalt":
        out[i + 1:i + 1] = [dict(out[i]) for _ in range(int(m.get("tekrar", 2)) - 1)]
    else:
        raise ValueError("bilinmeyen GTPv1 mutasyonu: " + islem)
    return out


def mesaj_uret(ad, p=None, mutasyon=(), seq=1, teid=0):
    tip, ies = sablon(ad, p)
    for m in mutasyon or ():
        ies = mutasyon_uygula(ies, m)
    return mesaj_kodla(tip, ies, seq, teid)


def ie_coz(veri):
    out, i = [], 0
    while i < len(veri):
        t = veri[i]
        if t < 128:
            n = TV_UZUNLUK.get(t)
            if n is None:
                break
            out.append({"tip": t, "deger": veri[i + 1:i + 1 + n]})
            i += 1 + n
        else:
            if i + 3 > len(veri):
                break
            n = struct.unpack("!H", veri[i + 1:i + 3])[0]
            out.append({"tip": t, "deger": veri[i + 3:i + 3 + n]})
            i += 3 + n
    return out


def mesaj_coz(veri):
    """Başlık ve üst düzey IE'ler. Sürüm 1 değilse ya da kısaysa {"ad": None}."""
    if len(veri) < 8 or veri[0] >> 5 != 1:
        return {"ad": None}
    tip = veri[1]
    teid = struct.unpack("!I", veri[4:8])[0]
    bas, seq = 8, None
    if veri[0] & 0x07 and len(veri) >= 12:
        seq = struct.unpack("!H", veri[8:10])[0]
        bas = 12
    ies = ie_coz(veri[bas:])
    ad = next((k for k, v in MESAJ.items() if v == tip), None)
    c = {"ad": ad, "tip": tip, "teid": teid, "seq": seq, "ies": ies}
    cause = [x["deger"][0] for x in ies if x["tip"] == 1 and x["deger"]]
    c["cause"] = cause[0] if cause else None
    c["cause_ad"] = {128: "Request accepted"}.get(c["cause"], None if c["cause"] is None else "Cause %d" % c["cause"])
    teidc = [struct.unpack("!I", x["deger"])[0] for x in ies if x["tip"] == 17 and len(x["deger"]) == 4]
    c["teid_c"] = teidc[0] if teidc else None
    return c


def ie_adlari(ad):
    """Şablondaki IE'ler: [(ad, sıra)] — aynı türden ikinci IE (ör. GSN adresi) sıra 1."""
    _, ies = sablon(ad)
    sayac, out = {}, []
    for x in ies:
        a = _ad(x["tip"])
        out.append((a, sayac.get(a, 0)))
        sayac[a] = sayac.get(a, 0) + 1
    return out
