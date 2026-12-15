"""GTPv2-C (3GPP TS 29.274) kodlayıcı/çözücü, şablonlar ve mutasyon motoru — canlı SGW-C labı için.

Biçim pfcp.py ile aynıdır: mesaj = IE ağacı (liste); düğüm {"tip", "ins", "deger" | "alt"}. Yol öğesi IE adı ya da
"ad#instance" (ör. "f_teid#1"). Kapsam: yalnız kum havuzunda bizim başlattığımız yerel süreçler (127.0.0.x).
"""
import copy
import struct

PORT = 2123

IE = {"imsi": 1, "cause": 2, "recovery": 3, "apn": 71, "ambr": 72, "ebi": 73, "ip_address": 74, "mei": 75, "msisdn": 76,
      "indication": 77, "pco": 78, "paa": 79, "bearer_qos": 80, "flow_qos": 81, "rat_type": 82, "serving_network": 83,
      "bearer_tft": 84, "tad": 85, "uli": 86, "f_teid": 87, "tmsi": 88, "global_cn_id": 89, "s103pdf": 90, "s1udf": 91,
      "delay_value": 92, "bearer_context": 93, "charging_id": 94, "charging_characteristics": 95, "trace_information": 96,
      "bearer_flags": 97, "pdn_type": 99, "pti": 100, "ue_time_zone": 114, "port_number": 126, "apn_restriction": 127,
      "selection_mode": 128, "fq_csid": 132, "node_type": 135, "fqdn": 136, "ti": 137, "throttling": 154, "arp": 155,
      "epc_timer": 156, "node_identifier": 176, "load_control": 181, "overload_control": 180, "metric": 182,
      "sequence_number": 183, "apn_and_relative_capacity": 184, "secondary_rat_usage": 201, "up_function_selection": 202,
      "private_extension": 255}
GRUPLU = {93, 180, 181, 179, 191, 195, 201}

MESAJ = {"echo_request": 1, "echo_response": 2, "version_not_supported": 3,
         "create_session_request": 32, "create_session_response": 33, "modify_bearer_request": 34, "modify_bearer_response": 35,
         "delete_session_request": 36, "delete_session_response": 37, "change_notification_request": 38,
         "modify_bearer_command": 64, "modify_bearer_failure_indication": 65, "delete_bearer_command": 66,
         "delete_bearer_failure_indication": 67, "bearer_resource_command": 68, "bearer_resource_failure_indication": 69,
         "create_bearer_request": 95, "create_bearer_response": 96, "update_bearer_request": 97, "update_bearer_response": 98,
         "delete_bearer_request": 99, "delete_bearer_response": 100, "create_indirect_forwarding_request": 166,
         "create_indirect_forwarding_response": 167, "delete_indirect_forwarding_request": 168,
         "delete_indirect_forwarding_response": 169, "release_access_bearers_request": 170,
         "release_access_bearers_response": 171, "downlink_data_notification": 176, "downlink_data_notification_ack": 177,
         "modify_access_bearers_request": 211, "modify_access_bearers_response": 212}
MESAJ_ADI = {v: k for k, v in MESAJ.items()}
CAUSE = {16: "Request accepted", 17: "Request accepted partially", 64: "Context Not Found", 65: "Invalid Message Format",
         66: "Version not supported by next peer", 67: "Invalid length", 68: "Service not supported",
         69: "Mandatory IE incorrect", 70: "Mandatory IE missing", 72: "System failure", 73: "No resources available",
         78: "Missing or unknown APN", 94: "Request rejected", 100: "Remote peer not responding", 110: "Temporarily rejected"}
# F-TEID arayüz türleri (TS 29.274 §8.22)
ARAYUZ = {"s1u_enb": 0, "s1u_sgw": 1, "s12_rnc": 2, "s12_sgw": 3, "s5u_sgw": 4, "s5u_pgw": 5, "s5c_sgw": 6, "s5c_pgw": 7,
          "s11_mme": 10, "s11_sgw": 11}


def _ip(s):
    return bytes(int(x) for x in s.split("."))


def tbcd(rakam):
    r = [int(c) for c in rakam] + ([0xF] if len(rakam) % 2 else [])
    return bytes((r[i + 1] << 4) | r[i] for i in range(0, len(r), 2))


def plmn(mcc="001", mnc="01"):
    """TS 24.008 §10.5.1.13 düzeni: MCC2|MCC1, MNC3|MCC3, MNC2|MNC1 (iki haneli MNC'de MNC3 = F)."""
    m = mnc if len(mnc) == 3 else mnc + "F"
    c1, c2, c3 = int(mcc[0]), int(mcc[1]), int(mcc[2])
    n1, n2, n3 = int(m[0], 16), int(m[1], 16), int(m[2], 16)
    return bytes([(c2 << 4) | c1, (n3 << 4) | c3, (n2 << 4) | n1])


def apn(ad):
    return b"".join(bytes([len(x)]) + x.encode() for x in ad.split("."))


def ie(ad, deger=b"", alt=None, ins=0):
    tip = IE[ad] if isinstance(ad, str) else ad
    return {"tip": tip, "ins": ins, "alt": alt} if alt is not None else {"tip": tip, "ins": ins, "deger": deger}


def f_teid(arayuz, teid, ip, ins=0):
    return ie("f_teid", bytes([0x80 | ARAYUZ.get(arayuz, arayuz) if isinstance(arayuz, str) else 0x80 | arayuz])
              + struct.pack("!I", teid) + _ip(ip), ins=ins)


def bearer_qos(qci=9, pl=1, mbr=0, gbr=0):
    hiz = mbr.to_bytes(5, "big")
    g = gbr.to_bytes(5, "big")
    return ie("bearer_qos", bytes([(pl & 0x0f) << 2, qci]) + hiz + hiz + g + g)


# ----------------------------------------------------------------------------- kodlama
def ie_kodla(d):
    icerik = b"".join(ie_kodla(x) for x in d["alt"]) if d.get("alt") is not None else d.get("deger", b"")
    n = d.get("uzunluk_zorla", len(icerik))
    return struct.pack("!BHB", d["tip"], n & 0xffff, d.get("ins", 0) & 0x0f) + icerik


def mesaj_kodla(tip, ies, seq, teid=None, piggyback=False):
    govde = b"".join(ie_kodla(x) for x in ies)
    bayrak = 0x40 | (0x10 if piggyback else 0) | (0x08 if teid is not None else 0)
    kalan = (struct.pack("!I", teid) if teid is not None else b"") + struct.pack("!I", (seq & 0xffffff) << 8)
    return struct.pack("!BBH", bayrak, tip, len(kalan) + len(govde)) + kalan + govde


def ie_coz(veri):
    out, i = [], 0
    while i + 4 <= len(veri):
        t, n, ins = struct.unpack("!BHB", veri[i:i + 4])
        v = veri[i + 4:i + 4 + n]
        out.append({"tip": t, "ins": ins & 0x0f, "deger": v, "alt": ie_coz(v) if t in GRUPLU else None})
        i += 4 + n
    return out


def baslik(veri):
    """(tip, teid|None, seq) ya da (None, None, None)."""
    if len(veri) < 8:
        return None, None, None
    t = bool(veri[0] & 0x08)
    if t and len(veri) < 12:
        return None, None, None
    teid = struct.unpack("!I", veri[4:8])[0] if t else None
    o = 8 if t else 4
    return veri[1], teid, int.from_bytes(veri[o:o + 3], "big")


def _ftelid_coz(v):
    if len(v) < 5:
        return None
    d = {"arayuz": v[0] & 0x3f, "teid": struct.unpack("!I", v[1:5])[0]}
    if v[0] & 0x80 and len(v) >= 9:
        d["ip"] = ".".join(str(x) for x in v[5:9])
    return d


def mesaj_coz(veri):
    tip, teid, seq = baslik(veri)
    if tip is None:
        return {"hata": "kısa", "ham": veri[:64].hex()}
    o = 12 if veri[0] & 0x08 else 8
    ies = ie_coz(veri[o:4 + struct.unpack("!H", veri[2:4])[0]])
    cause = next((x["deger"][0] for x in ies if x["tip"] == IE["cause"] and x["deger"]), None)
    ftler = [dict(_ftelid_coz(x["deger"]) or {}, ins=x["ins"]) for x in ies if x["tip"] == IE["f_teid"]]
    for x in ies:
        if x["tip"] == IE["bearer_context"] and x.get("alt"):
            ftler += [dict(_ftelid_coz(y["deger"]) or {}, ins=y["ins"], grup=True) for y in x["alt"] if y["tip"] == IE["f_teid"]]
    ebi = [y["deger"][0] & 0x0f for x in ies if x["tip"] == IE["bearer_context"] and x.get("alt")
           for y in x["alt"] if y["tip"] == IE["ebi"] and y["deger"]]
    return {"tip": tip, "ad": MESAJ_ADI.get(tip, str(tip)), "teid": teid, "seq": seq, "cause": cause,
            "cause_ad": CAUSE.get(cause) if cause is not None else None, "f_teid": ftler, "ebi": ebi,
            "ie_turleri": [x["tip"] for x in ies]}


# ----------------------------------------------------------------------------- şablonlar
VARSAYILAN = {"imsi": "001010000000001", "msisdn": "821012345678", "mei": "3584311111111111", "apn": "internet",
              "mme_ip": "127.0.0.10", "pgw_ip": "127.0.0.11", "enb_ip": "127.0.0.12", "mme_teid": 0x1001, "enb_teid": 0x2001,
              "pgw_teid": 0x3001, "pgw_u_teid": 0x4001, "ebi": 5, "ue_ip": "10.45.0.2", "sgw_teid": 0, "sgw_s5u_teid": 0,
              "pti": 1, "sgw_ip": "127.0.0.63", "sgw_c_teid": 0x5001, "sgw_u_teid": 0x6001, "pgwc_teid": 0}


def sablon(ad, p=None):
    """(mesaj_tipi, IE listesi). p: VARSAYILAN üzerine yazılan parametreler."""
    p = dict(VARSAYILAN, **(p or {}))
    ebi = ie("ebi", bytes([p["ebi"]]))
    if ad == "echo_request" or ad == "echo_response":
        return MESAJ[ad], [ie("recovery", b"\x01")]
    if ad == "create_session_request":
        return MESAJ[ad], [
            ie("imsi", tbcd(p["imsi"])), ie("msisdn", tbcd(p["msisdn"])), ie("mei", tbcd(p["mei"])),
            ie("uli", b"\x18" + plmn() + b"\x00\x01" + plmn() + b"\x00\x00\x01\x01"),
            ie("serving_network", plmn()), ie("rat_type", b"\x06"), ie("indication", b"\x00\x00\x00\x00\x00\x00"),
            f_teid("s11_mme", p["mme_teid"], p["mme_ip"]), f_teid("s5c_pgw", 0, p["pgw_ip"], ins=1),
            ie("apn", apn(p["apn"])), ie("selection_mode", b"\x00"), ie("pdn_type", b"\x01"),
            ie("paa", b"\x01" + _ip("0.0.0.0")), ie("apn_restriction", b"\x00"),
            ie("ambr", struct.pack("!II", 100000, 100000)),
            ie("pco", bytes.fromhex("8080211001000010810600000000830600000000000d00000a00")),
            ie("bearer_context", alt=[ebi, bearer_qos()]),
            ie("recovery", b"\x01"), ie("ue_time_zone", b"\x00\x00")]
    if ad == "modify_bearer_request":
        return MESAJ[ad], [ie("bearer_context", alt=[ebi, f_teid("s1u_enb", p["enb_teid"], p["enb_ip"])])]
    if ad == "delete_session_request":
        return MESAJ[ad], [ie("ebi", bytes([p["ebi"]])), ie("indication", b"\x08\x00\x00\x00\x00\x00")]
    if ad == "release_access_bearers_request":
        return MESAJ[ad], []
    if ad == "downlink_data_notification_ack":
        return MESAJ[ad], [ie("cause", b"\x10\x00")]
    if ad == "create_bearer_response":
        return MESAJ[ad], [ie("cause", b"\x10\x00"), ie("bearer_context", alt=[
            ie("ebi", bytes([p.get("yeni_ebi", 6)])), ie("cause", b"\x10\x00"),
            f_teid("s1u_enb", p["enb_teid"] + 1, p["enb_ip"], ins=0), f_teid("s1u_sgw", p.get("sgw_s1u_teid", 0), "127.0.0.6", ins=1)])]
    if ad == "update_bearer_response":
        return MESAJ[ad], [ie("cause", b"\x10\x00"), ie("bearer_context", alt=[ebi, ie("cause", b"\x10\x00")])]
    if ad == "delete_bearer_response":
        return MESAJ[ad], [ie("cause", b"\x10\x00"), ie("ebi", bytes([p["ebi"]]))]
    if ad == "modify_bearer_command":
        return MESAJ[ad], [ie("ambr", struct.pack("!II", 50000, 50000)), ie("bearer_context", alt=[ebi, bearer_qos()])]
    if ad == "delete_bearer_command":
        return MESAJ[ad], [ie("bearer_context", alt=[ebi])]
    if ad == "bearer_resource_command":
        # isteğe bağlı: "tad_hex" (TFT gövdesi), "hedef_ebi" (EPS Bearer ID, instance 1: adanmış taşıyıcı)
        return MESAJ[ad], [ie("ebi", bytes([p["ebi"]])), ie("pti", bytes([p["pti"]])),
                           ie("tad", bytes.fromhex(p.get("tad_hex") or "2110111012100a2d0001ff"))] + \
            ([ie("ebi", bytes([p["hedef_ebi"]]), ins=1)] if p.get("hedef_ebi") else [])
    if ad == "create_indirect_forwarding_request":
        return MESAJ[ad], [ie("bearer_context", alt=[ebi, f_teid("s1u_enb", p["enb_teid"] + 9, p["enb_ip"], ins=0)])]
    if ad == "delete_indirect_forwarding_request":
        return MESAJ[ad], []
    if ad == "modify_access_bearers_request":
        return MESAJ[ad], [ie("bearer_context", alt=[ebi, f_teid("s1u_enb", p["enb_teid"], p["enb_ip"])])]
    # ---- sahte PGW'nin S5 üzerinden SGW-C'ye gönderdikleri
    if ad == "create_session_response":
        return MESAJ[ad], [
            ie("cause", b"\x10\x00"), f_teid("s5c_pgw", p["pgw_teid"], p["pgw_ip"], ins=1),
            ie("paa", b"\x01" + _ip(p["ue_ip"])), ie("apn_restriction", b"\x00"), ie("ambr", struct.pack("!II", 100000, 100000)),
            ie("pco", bytes.fromhex("8080211001000010810600000000830600000000000d040a2d0001")),
            ie("bearer_context", alt=[ebi, ie("cause", b"\x10\x00"), f_teid("s5u_pgw", p["pgw_u_teid"], p["pgw_ip"], ins=2),
                                      bearer_qos(), ie("charging_id", b"\x00\x00\x00\x01")]),
            ie("recovery", b"\x01")]
    if ad == "modify_bearer_response":
        return MESAJ[ad], [ie("cause", b"\x10\x00"), ie("bearer_context", alt=[ebi, ie("cause", b"\x10\x00")])]
    if ad == "delete_session_response":
        return MESAJ[ad], [ie("cause", b"\x10\x00")]
    if ad == "create_bearer_request":
        return MESAJ[ad], [ie("pti", b"\x00"), ie("ebi", bytes([p["ebi"]])), ie("bearer_context", alt=[
            ie("ebi", b"\x00"), ie("bearer_tft", bytes.fromhex("2110111012100a2d0001ff")),
            f_teid("s5u_pgw", p["pgw_u_teid"] + 1, p["pgw_ip"], ins=1), bearer_qos(qci=1, gbr=1000, mbr=1000),
            ie("charging_id", b"\x00\x00\x00\x02")])]
    if ad == "update_bearer_request":
        return MESAJ[ad], [ie("pti", b"\x00"), ie("ambr", struct.pack("!II", 90000, 90000)),
                           ie("bearer_context", alt=[ebi, bearer_qos(qci=8)])]
    if ad == "delete_bearer_request":
        return MESAJ[ad], [ie("ebi", bytes([p["ebi"]]), ins=0), ie("cause", b"\x10\x00")]
    if ad == "downlink_data_notification":
        return MESAJ[ad], [ie("ebi", bytes([p["ebi"]]))]
    # ---- sahte SGW-C'nin S5/S8-C üzerinden PGW-C'ye (SMF) gönderdikleri
    if ad == "s5_create_session_request":
        return MESAJ["create_session_request"], [
            ie("imsi", tbcd(p["imsi"])), ie("msisdn", tbcd(p["msisdn"])), ie("mei", tbcd(p["mei"])),
            ie("uli", b"\x18" + plmn() + b"\x00\x01" + plmn() + b"\x00\x00\x01\x01"),
            ie("serving_network", plmn()), ie("rat_type", b"\x06"), ie("indication", b"\x00\x00\x00\x00\x00\x00"),
            f_teid("s5c_sgw", p["sgw_c_teid"], p["sgw_ip"]),
            ie("apn", apn(p["apn"])), ie("selection_mode", b"\x00"), ie("pdn_type", b"\x01"),
            ie("paa", b"\x01" + _ip("0.0.0.0")), ie("apn_restriction", b"\x00"),
            ie("ambr", struct.pack("!II", 100000, 100000)),
            ie("pco", bytes.fromhex("8080211001000010810600000000830600000000000d00000a00")),
            ie("bearer_context", alt=[ebi, f_teid("s5u_sgw", p["sgw_u_teid"], p["sgw_ip"], ins=2), bearer_qos()]),
            ie("recovery", b"\x01"), ie("ue_time_zone", b"\x00\x00")]
    if ad == "s5_modify_bearer_request":
        return MESAJ["modify_bearer_request"], [
            f_teid("s5c_sgw", p["sgw_c_teid"] + 1, p["sgw_ip"]),
            ie("bearer_context", alt=[ebi, f_teid("s5u_sgw", p["sgw_u_teid"] + 1, p["sgw_ip"], ins=1)])]
    if ad == "s5_delete_session_request":
        return MESAJ["delete_session_request"], [ie("ebi", bytes([p["ebi"]])), ie("indication", b"\x08\x00\x00\x00\x00\x00")]
    if ad == "s5_create_bearer_response":
        return MESAJ["create_bearer_response"], [ie("cause", b"\x10\x00"), ie("bearer_context", alt=[
            ie("ebi", bytes([p.get("yeni_ebi", 6)])), ie("cause", b"\x10\x00"),
            f_teid("s5u_sgw", p["sgw_u_teid"] + 2, p["sgw_ip"], ins=2), f_teid("s5u_pgw", p.get("pgw_s5u_teid", 0), p.get("pgw_s5u_ip", "127.0.0.64"), ins=3)])]
    if ad == "s5_update_bearer_response":
        return MESAJ["update_bearer_response"], [ie("cause", b"\x10\x00"), ie("bearer_context", alt=[ebi, ie("cause", b"\x10\x00")])]
    if ad == "s5_delete_bearer_response":
        return MESAJ["delete_bearer_response"], [ie("cause", b"\x10\x00"), ie("ebi", bytes([p["ebi"]]))]
    raise ValueError("bilinmeyen şablon: " + ad)


S11_ISTEK = ["create_session_request", "modify_bearer_request", "delete_session_request", "release_access_bearers_request",
             "modify_bearer_command", "delete_bearer_command", "bearer_resource_command", "create_indirect_forwarding_request",
             "delete_indirect_forwarding_request", "modify_access_bearers_request", "echo_request"]
S11_YANIT = ["create_bearer_response", "update_bearer_response", "delete_bearer_response", "downlink_data_notification_ack"]
S5_YANIT = ["create_session_response", "modify_bearer_response", "delete_session_response"]
S5_ISTEK = ["create_bearer_request", "update_bearer_request", "delete_bearer_request"]
# PGW-C (SMF) labı: sahte SGW-C'nin istekleri ve PGW-C'nin isteklerine yanıtları
S5C_ISTEK = ["s5_create_session_request", "s5_modify_bearer_request", "s5_delete_session_request", "echo_request"]
S5C_YANIT = ["s5_create_bearer_response", "s5_update_bearer_response", "s5_delete_bearer_response"]


# ----------------------------------------------------------------------------- yollar ve mutasyon
_AD = {}


def ad_bul(tip):
    if not _AD:
        for k, v in IE.items():
            _AD.setdefault(v, k)
    return _AD.get(tip, str(tip))


def _oge(t):
    ad, _, ins = str(t).partition("#")
    if ad not in IE and not ad.isdigit():
        raise ValueError("bilinmeyen IE adı: %r (geçerli: IE adı ya da sayısal tür)" % ad)
    tip = IE[ad] if ad in IE else int(ad)
    return tip, (int(ins) if ins else None)


def yollari_listele(ies, onek=()):
    out = []
    for x in ies:
        y = list(onek) + [ad_bul(x["tip"]) + ("#%d" % x["ins"] if x.get("ins") else "")]
        out.append("/".join(y))
        if x.get("alt") is not None:
            out += yollari_listele(x["alt"], y)
    return list(dict.fromkeys(out))


def _bul(ies, yol):
    liste = ies
    for k, t in enumerate(yol):
        tip, ins = _oge(t)
        i = next((j for j, x in enumerate(liste) if x["tip"] == tip and (ins is None or x.get("ins", 0) == ins)), None)
        if i is None:
            raise ValueError("yol bulunamadı: %s (düzey %d). Geçerli yollar: %s" % (yol, k, "; ".join(yollari_listele(ies))[:1500]))
        if k == len(yol) - 1:
            return liste, i
        if liste[i].get("alt") is None:
            raise ValueError("gruplu olmayan IE'ye inilemez: %s" % yol)
        liste = liste[i]["alt"]
    raise ValueError("boş yol")


def _dugum(m, tip=None):
    t = tip if tip is not None else _oge(m["tip"])[0]
    if m.get("alt") is not None:
        return {"tip": t, "ins": int(m.get("ins", 0)), "alt": [_dugum(x) for x in m["alt"]]}
    return {"tip": t, "ins": int(m.get("ins", 0)), "deger": bytes.fromhex(m.get("hex", ""))}


def mutasyon_uygula(ies, m):
    """islem: ie_sil | ie_deger (hex) | uzunluk_boz | kes (değeri n bayta kısalt) | instance (ins değiştir) |
    cogalt (tekrar) | ie_ekle (yol=ebeveyn grup, boşsa kök)."""
    islem, yol = m.get("islem"), m.get("yol") or []
    if islem == "ie_sil":
        l, i = _bul(ies, yol); del l[i]
    elif islem == "ie_deger":
        l, i = _bul(ies, yol); l[i] = dict(_dugum(m, tip=l[i]["tip"]), ins=l[i].get("ins", 0))
    elif islem == "uzunluk_boz":
        l, i = _bul(ies, yol); l[i]["uzunluk_zorla"] = int(m.get("uzunluk", 0))
    elif islem == "kes":
        l, i = _bul(ies, yol)
        if l[i].get("alt") is not None:
            l[i] = {"tip": l[i]["tip"], "ins": l[i].get("ins", 0), "deger": b"".join(ie_kodla(x) for x in l[i]["alt"])}
        l[i]["deger"] = l[i]["deger"][:int(m.get("n", 0))]
    elif islem == "instance":
        l, i = _bul(ies, yol); l[i]["ins"] = int(m.get("ins", 0)) & 0x0f
    elif islem == "cogalt":
        l, i = _bul(ies, yol)
        for _ in range(max(1, min(int(m.get("tekrar", 1)), 300))):
            l.insert(i + 1, copy.deepcopy(l[i]))
    elif islem == "ie_ekle":
        hedef = ies if not yol else (lambda li: li[0][li[1]].get("alt"))(_bul(ies, yol))
        if hedef is None:
            raise ValueError("ie_ekle: hedef gruplu değil")
        for _ in range(max(1, min(int(m.get("tekrar", 1)), 300))):
            hedef.append(_dugum(m))
    else:
        raise ValueError("bilinmeyen mutasyon: %s" % islem)
    return ies


def mesaj_uret(ad, p=None, mutasyon=(), seq=1, teid=None):
    tip, ies = sablon(ad, p)
    for m in mutasyon or ():
        ies = mutasyon_uygula(ies, m)
    return mesaj_kodla(tip, ies, seq, teid)
