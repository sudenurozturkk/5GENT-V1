"""PFCP (3GPP TS 29.244) en küçük kodlayıcı/çözücü: canlı laboratuvarda SMF rolünü oynamak için.

Ajanlar ham bayt yazmaz: bir ŞABLON seçer (heartbeat, assoc_setup, sess_est, sess_mod, sess_del) ve üzerine
yapılandırılmış MUTASYONLAR uygular (IE sil/değiştir/ekle, uzunluk boz, çoğalt, kes). Böylece her dizi
tekrar üretilebilir ve kayda okunur biçimde geçer.
"""
import json
import os
import struct

# Mesaj türleri
HEARTBEAT_REQ, HEARTBEAT_RESP = 1, 2
ASSOC_SETUP_REQ, ASSOC_SETUP_RESP = 5, 6
SESS_EST_REQ, SESS_EST_RESP = 50, 51
SESS_MOD_REQ, SESS_MOD_RESP = 52, 53
SESS_DEL_REQ, SESS_DEL_RESP = 54, 55
MESAJ_ADI = {1: "Heartbeat Request", 2: "Heartbeat Response", 5: "Association Setup Request", 6: "Association Setup Response",
             50: "Session Establishment Request", 51: "Session Establishment Response", 52: "Session Modification Request",
             53: "Session Modification Response", 54: "Session Deletion Request", 55: "Session Deletion Response"}

# IE türleri (seçme)
IE = {"create_pdr": 1, "pdi": 2, "create_far": 3, "forwarding_parameters": 4, "create_urr": 6, "create_qer": 7,
      "update_pdr": 9, "update_far": 10, "remove_pdr": 15, "remove_far": 16, "cause": 19, "source_interface": 20,
      "f_teid": 21, "network_instance": 22, "precedence": 29, "destination_interface": 42, "apply_action": 44,
      "pdr_id": 56, "f_seid": 57, "node_id": 60, "cp_function_features": 89, "ue_ip_address": 93,
      "outer_header_removal": 95, "recovery_time_stamp": 96, "far_id": 108, "outer_header_creation": 84,
      "pdn_type": 113}
# Tam IE tablosu: Open5GS'in kendi tanımlarından (lib/pfcp/message.c) üretildi — 398 IE, tür ve sabit uzunluk.
# Ajan IE'yi numara ya da ad ile verebilir (ör. "qer_id"). 27 Kasım: tabloda QER/URR yoktu, ajan yanlış numara yazdı.
TABLO = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pfcp_ie_tablo.json")))
for _ad, _d in TABLO.items():
    IE.setdefault(_ad, _d["tip"])
GRUPLU = {1, 2, 3, 4, 6, 7, 9, 10, 11, 15, 16, 17} | {d["tip"] for d in TABLO.values() if d["tur"] == "compound"}


def tip_coz(x):
    """IE türü: tamsayı, sayısal metin ya da tablo adı ("qer_id")."""
    if isinstance(x, int):
        return x
    x = str(x).strip()
    if x.isdigit():
        return int(x)
    if x in IE:
        return IE[x]
    raise ValueError("bilinmeyen IE adı: %s (pfcp_rehberi ara=... ile bak)" % x)


def tablo_ara(sozcuk, en_cok=40):
    s = sozcuk.lower().replace("-", "_").replace(" ", "_")
    return [(k, d) for k, d in sorted(TABLO.items(), key=lambda x: x[1]["tip"])
            if s in k or s in d["ad"].lower().replace("-", "_").replace(" ", "_") or s == str(d["tip"])][:en_cok]
CAUSE = {1: "Request accepted", 64: "Request rejected", 65: "Session context not found", 66: "Mandatory IE missing",
         67: "Conditional IE missing", 68: "Invalid length", 69: "Mandatory IE incorrect", 70: "Invalid Forwarding Policy",
         71: "Invalid F-TEID allocation option", 72: "No established PFCP Association", 73: "Rule creation/modification Failure",
         74: "PFCP entity in congestion", 75: "No resources available", 76: "Service not supported", 77: "System failure"}


def _ip(s):
    return bytes(int(x) for x in s.split("."))


def ie(tip, deger=b"", alt=None):
    """IE ağacı düğümü: {"tip", "deger" (bytes) | "alt" (liste)}"""
    return {"tip": tip, "alt": alt} if alt is not None else {"tip": tip, "deger": deger}


def ie_kodla(d):
    if d.get("alt") is not None:
        icerik = b"".join(ie_kodla(x) for x in d["alt"])
    else:
        icerik = d.get("deger", b"")
    uzunluk = d.get("uzunluk_zorla", len(icerik))
    return struct.pack("!HH", d["tip"], uzunluk & 0xffff) + icerik


def mesaj_kodla(tip, ies, seq, seid=None):
    govde = b"".join(ie_kodla(x) for x in ies)
    if seid is None:
        bas = struct.pack("!BB", 0x20, tip)
        kalan = struct.pack("!I", seq << 8)[:3] + b"\x00"
    else:
        bas = struct.pack("!BB", 0x21, tip)
        kalan = struct.pack("!Q", seid) + struct.pack("!I", seq << 8)[:3] + b"\x00"
    return bas + struct.pack("!H", len(kalan) + len(govde)) + kalan + govde


def ie_coz(veri):
    out, i = [], 0
    while i + 4 <= len(veri):
        t, n = struct.unpack("!HH", veri[i:i + 4])
        v = veri[i + 4:i + 4 + n]
        out.append({"tip": t, "deger": v, "alt": ie_coz(v) if t in GRUPLU else None})
        i += 4 + n
    return out


def baslik_seq(veri):
    """(tip, seq) — yanıt eşlemesi için."""
    if len(veri) < 8:
        return None, None
    ofset = 4 + (8 if veri[0] & 0x01 else 0)
    return veri[1], int.from_bytes(veri[ofset:ofset + 3], "big") if len(veri) >= ofset + 3 else None


def mesaj_coz(veri):
    if len(veri) < 8:
        return {"hata": "kısa yanıt", "ham": veri.hex()}
    s = veri[0] & 0x01
    tip = veri[1]
    ofset = 4 + (8 if s else 0) + 4
    seid = struct.unpack("!Q", veri[4:12])[0] if s else None
    ies = ie_coz(veri[ofset:])
    cause = next((x["deger"][0] for x in ies if x["tip"] == IE["cause"] and x["deger"]), None)
    up_seid = None
    for x in ies:
        if x["tip"] == IE["f_seid"] and len(x["deger"]) >= 9:
            up_seid = struct.unpack("!Q", x["deger"][1:9])[0]
    # Created PDR (UPF'in CH ile seçtiği F-TEID): GTP-U adımlarının hedef TEID'i
    teidler = []
    for x in ies:
        if x["tip"] == IE["created_pdr"] and x.get("alt"):
            pid = next((struct.unpack("!H", y["deger"][:2])[0] for y in x["alt"] if y["tip"] == IE["pdr_id"] and len(y["deger"]) >= 2), None)
            for y in x["alt"]:
                if y["tip"] == IE["f_teid"] and len(y["deger"]) >= 5:
                    teidler.append({"pdr_id": pid, "teid": struct.unpack("!I", y["deger"][1:5])[0]})
    return {"tip": tip, "ad": MESAJ_ADI.get(tip, str(tip)), "seid": seid, "cause": cause,
            "cause_ad": CAUSE.get(cause) if cause is not None else None, "up_seid": up_seid, "ie_turleri": [x["tip"] for x in ies],
            **({"teidler": teidler} if teidler else {})}


# ----------------------------------------------------------------------------- şablonlar
def sablon(ad, p, cp_ip="127.0.0.8", zaman=3900000000):
    """Standart, geçerli mesajın IE ağacı. p: parametreler (pdr_id, far_id, teid, ue_ip, cp_seid, ...)"""
    node_id = ie(IE["node_id"], b"\x00" + _ip(cp_ip))
    zaman = int(p.get("zaman", zaman))        # Recovery Time Stamp (NTP saniyesi; gerçek değerler 2^31 üstüdür)
    if ad == "heartbeat":
        return HEARTBEAT_REQ, [ie(IE["recovery_time_stamp"], struct.pack("!I", zaman))]
    if ad == "assoc_setup":
        return ASSOC_SETUP_REQ, [node_id, ie(IE["recovery_time_stamp"], struct.pack("!I", zaman)),
                                 ie(IE["cp_function_features"], b"\x00")]
    pdr_id, far_id = int(p.get("pdr_id", 1)), int(p.get("far_id", 1))

    def _pdr(tur, pid, fid, ue_ip=None, ni=None):
        pdi = ie(IE["pdi"], alt=[ie(IE["source_interface"], b"\x00"),
                                 ie(IE["f_teid"], b"\x05"),          # V4 + CH (UPF seçsin)
                                 ie(IE["network_instance"], ni if ni is not None else b"\x08internet"),
                                 ie(IE["ue_ip_address"], b"\x06" + _ip(ue_ip or p.get("ue_ip", "10.45.0.2")))])
        if p.get("sdf"):            # SDF Filter (FD bayrağı + akış tanımı): PDR'a kural listesi kurar -> G-PDU kural eşlemeden geçer
            fd = str(p["sdf"]).encode()[:2000]
            pdi["alt"].append(ie(IE["sdf_filter"], b"\x01\x00" + struct.pack("!H", len(fd)) + fd))
        return ie(IE[tur], alt=[ie(IE["pdr_id"], struct.pack("!H", pid & 0xffff)),
                                ie(IE["precedence"], struct.pack("!I", 255)), pdi,
                                ie(IE["outer_header_removal"], b"\x00"),
                                ie(IE["far_id"], struct.pack("!I", fid))])

    def _ohc(ip, teid):
        # Outer Header Creation: açıklama (GTP-U/UDP/IPv4 = 0x0100 ya da IPv6 = 0x0200), TEID, adres. Bu IE FAR'ı bir GTP-U
        # eşine bağlar (ogs_pfcp_setup_far_gtpu_node -> ogs_gtp_connect -> far_f_teid_hash_set); 27 Kasım ilk şablonda yoktu.
        if ":" in ip:
            import socket as _s
            return ie(IE["outer_header_creation"], b"\x02\x00" + struct.pack("!I", teid) + _s.inet_pton(_s.AF_INET6, ip))
        return ie(IE["outer_header_creation"], b"\x01\x00" + struct.pack("!I", teid) + _ip(ip))

    def _far(tur, fid, eylem=b"\x02\x00", ohc=None):
        ileri = [ie(IE["destination_interface"], b"\x01" if not ohc else b"\x00")]
        if ohc:
            ileri.append(_ohc(ohc, int(p.get("ohc_teid", 0x100)) + fid))
        return ie(IE[tur], alt=[ie(IE["far_id"], struct.pack("!I", fid)), ie(IE["apply_action"], eylem),
                                ie(IE["forwarding_parameters"] if tur == "create_far" else IE["update_forwarding_parameters"],
                                   alt=ileri)])
    ni = p.get("network_instance")
    if isinstance(ni, str):
        ni = bytes.fromhex(ni)
    if ad == "sess_est":
        f_seid = ie(IE["f_seid"], b"\x02" + struct.pack("!Q", int(p.get("cp_seid", 1))) + _ip(cp_ip))
        n = max(1, min(int(p.get("kural_sayisi", 1)), 400))     # sayı sınırı denemeleri için N PDR + N FAR
        # pdr_idler: PDR kimliklerini açıkça verir (ör. [1, 1] yinelenen kimlik sondajı, K-PFCP-08); FAR kimlikleri benzersiz kalır
        idler = [int(x) for x in (p.get("pdr_idler") or [])][:400] or [pdr_id + k for k in range(n)]
        kurallar = [_pdr("create_pdr", pid, far_id + k, ni=ni) for k, pid in enumerate(idler)] + \
                   [_far("create_far", far_id + k, ohc=p.get("ohc_ip")) for k in range(len(idler))]
        nq = max(0, min(int(p.get("qer_sayisi", 0)), 400))
        nu = max(0, min(int(p.get("urr_sayisi", 0)), 400))
        for k in range(nq):          # Create QER: QER ID, Gate Status (açık), MBR (UL/DL 5'er bayt)
            kurallar.append(ie(IE["create_qer"], alt=[ie(IE["qer_id"], struct.pack("!I", int(p.get("qer_id", 1)) + k)),
                                                      ie(IE["gate_status"], b"\x00"),
                                                      ie(IE["mbr"], b"\x00\x00\x00\x10\x00" * 2)]))
        for k in range(nu):          # Create URR: URR ID, Measurement Method (hacim), Reporting Triggers, Volume Threshold
            kurallar.append(ie(IE["create_urr"], alt=[ie(IE["urr_id"], struct.pack("!I", int(p.get("urr_id", 1)) + k)),
                                                      ie(IE["measurement_method"], b"\x02"),
                                                      ie(IE["reporting_triggers"], b"\x01\x00\x00"),
                                                      ie(IE["volume_threshold"], b"\x01" + struct.pack("!Q", 1 << 20))]))
        # ilk PDR'a QER/URR başvurusu (PDR -> QER/URR bağlantısı durum yollarını açar)
        if nq or nu:
            ilk = kurallar[0]["alt"]
            if nq and p.get("qer_ref") != "yok":
                ilk.append(ie(IE["qer_id"], struct.pack("!I", int(p.get("qer_ref", p.get("qer_id", 1))))))
            if nu and p.get("urr_ref") != "yok":             # "yok": URR PDR'a bağlanmaz (bağımsız Create URR)
                ilk.append(ie(IE["urr_id"], struct.pack("!I", int(p.get("urr_ref", p.get("urr_id", 1))))))
        # PDN Type olmadan UPF UE IP kurulumunu (upf_sess_set_ue_ip) atlar: "No PDN Type" (n4-handler.c:225).
        # 27 Kasım ilk taramada eksikti; o yol hiç denenmemişti.
        pdn = [] if p.get("pdn_type") == "yok" else [ie(IE["pdn_type"], bytes([int(p.get("pdn_type", 1))]))]
        return SESS_EST_REQ, [node_id, f_seid] + kurallar + pdn
    if ad == "sess_mod":
        if p.get("ohc_ip"):          # Update FAR -> yeni GTP-U eşi (eş değiştirme yolu)
            ies = [_far("update_far", far_id, ohc=p["ohc_ip"])]
        else:
            ies = [ie(IE["update_far"], alt=[ie(IE["far_id"], struct.pack("!I", far_id)), ie(IE["apply_action"], b"\x01\x00")])]
        for x in p.get("kaldir_pdr") or []:
            ies.append(ie(IE["remove_pdr"], alt=[ie(IE["pdr_id"], struct.pack("!H", int(x) & 0xffff))]))
        for x in p.get("kaldir_far") or []:
            ies.append(ie(IE["remove_far"], alt=[ie(IE["far_id"], struct.pack("!I", int(x)))]))
        for x in p.get("yeni_pdr") or []:                       # Create PDR; FAR kimliği = far_id parametresi
            ies.append(_pdr("create_pdr", int(x), far_id, ni=ni))
        for x in p.get("yeni_far") or []:
            ies.append(_far("create_far", int(x), ohc=p.get("yeni_far_ohc_ip")))
        for x in p.get("guncelle_pdr") or []:
            ies.append(ie(IE["update_pdr"], alt=[ie(IE["pdr_id"], struct.pack("!H", int(x) & 0xffff)),
                                                 ie(IE["far_id"], struct.pack("!I", far_id))]))
        return SESS_MOD_REQ, ies
    if ad == "sess_del":
        return SESS_DEL_REQ, []
    raise ValueError("bilinmeyen şablon: %s" % ad)


# ----------------------------------------------------------------------------- mutasyonlar
_AD = {}


def ad_bul(tip):
    if not _AD:
        for k, v in IE.items():
            _AD.setdefault(v, k)
    return _AD.get(tip, str(tip))


def yollari_listele(ies, onek=()):
    """Mesajdaki tüm IE yolları, adlarıyla (hata iletisi ve rehber için)."""
    out = []
    for x in ies:
        y = list(onek) + [ad_bul(x["tip"])]
        out.append("/".join(y))
        if x.get("alt") is not None:
            out += yollari_listele(x["alt"], y)
    return list(dict.fromkeys(out))


def _bul(ies, yol):
    """yol: IE tür listesi (her düzeyde ilk eşleşen). Döndürür (ebeveyn_liste, indeks)."""
    liste = ies
    for k, t in enumerate(yol):
        i = next((j for j, x in enumerate(liste) if x["tip"] == tip_coz(t)), None)
        if i is None:
            # 27 Kasım kör deneme: ajan 7 diziyi yanlış yolla (ör. update_far/forwarding_parameters; doğrusu
            # update_forwarding_parameters) gönderemedi ve hata geçerli yolları göstermiyordu.
            raise ValueError("yol bulunamadı: %s (düzey %d'de '%s' yok). Bu mesajdaki geçerli yollar: %s" % (
                yol, k, t, "; ".join(yollari_listele(ies))[:1500]))
        if k == len(yol) - 1:
            return liste, i
        if liste[i].get("alt") is None:
            raise ValueError("gruplu olmayan IE'ye inilemez: %s" % yol)
        liste = liste[i]["alt"]
    raise ValueError("boş yol")


def _dugum(m):
    """{"tip", "hex"} ya da {"tip", "alt": [...]} -> IE düğümü (iç içe gruplu IE yazımı için)."""
    if m.get("alt") is not None:
        return {"tip": tip_coz(m["tip"]), "alt": [_dugum(x) for x in m["alt"]]}
    return {"tip": tip_coz(m["tip"]), "deger": bytes.fromhex(m.get("hex", ""))}


def mutasyon_uygula(ies, m):
    import copy
    islem = m.get("islem")
    yol = m.get("yol") or []
    if islem == "ie_sil":
        l, i = _bul(ies, yol); del l[i]
    elif islem == "ie_deger":
        l, i = _bul(ies, yol)
        l[i] = _dugum(dict(m, tip=l[i]["tip"]))
    elif islem == "uzunluk_boz":
        l, i = _bul(ies, yol); l[i]["uzunluk_zorla"] = int(m.get("uzunluk", 0))
    elif islem == "cogalt":
        l, i = _bul(ies, yol)
        for _ in range(max(1, min(int(m.get("tekrar", 1)), 300))):
            l.insert(i + 1, copy.deepcopy(l[i]))
    elif islem == "ie_ekle":
        hedef = ies if not yol else (lambda li: li[0][li[1]]["alt"])(_bul(ies, yol))
        if hedef is None:
            raise ValueError("ie_ekle: hedef gruplu değil")
        for _ in range(max(1, min(int(m.get("tekrar", 1)), 300))):
            hedef.append(_dugum(m))
    else:
        raise ValueError("bilinmeyen mutasyon: %s" % islem)
    return ies


def adim_kodla(adim, seq, durum, cp_ip="127.0.0.8"):
    """Bir dizi adımını bayta çevirir. durum: {"up_seid": ...} (oturumlu mesajlarda hedef SEID)."""
    ad = adim.get("sablon", "ham")
    if ad == "ham":
        return bytes.fromhex(adim["ham_hex"])
    tip, ies = sablon(ad, adim.get("parametre") or {}, cp_ip=cp_ip)
    for m in adim.get("mutasyon") or []:
        ies = mutasyon_uygula(ies, m)
    seid = None
    if tip >= 50:
        seid = 0 if tip == SESS_EST_REQ else int(adim.get("seid", durum.get("up_seid") or 0))
    veri = mesaj_kodla(tip, ies, seq, seid)
    kes = adim.get("kes")
    return veri[:int(kes)] if kes is not None else veri
