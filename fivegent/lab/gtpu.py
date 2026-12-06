"""GTP-U (N3) gönderimi (v0.1): canlı UPF'in kullanıcı düzlemi yollarını (hızlı yol, kural eşleme, Error Indication)
dizilerle denemek için. Yalnız kendi başlattığımız yerel (127.x) UPF'in GTP-U adresine gönderilir.

Adım biçimi (dizi içinde):
  {"sablon": "gtpu", "parametre": {
      "tur": "gpdu" | "echo" | "hata_gostergesi" | "ham",
      "teid": <int> | "oturum"        (varsayılan "oturum": bu eşin son kurulumunda UPF'in verdiği ilk TEID; Created PDR)
      "teid_pdr": <int>                belirli PDR kimliğinin Created PDR TEID'i
      "ic": "ipv4" | "ipv6" | "yok"    G-PDU iç paketi (varsayılan ipv4: UE adresinden UDP)
      "ic_kaynak", "ic_hedef"          iç paket adresleri (varsayılan UE IP 10.45.0.2 -> 8.8.8.8 / 2001:db8::1)
      "ic_alan": {"ttl", "proto", "plen", "nxt", "uzunluk"}   iç başlık alanlarını zorla (ör. IPv6 plen=0)
      "ic_ek_hex": "<hex>"             iç IP başlığından hemen sonra eklenecek baytlar (uzantı başlığı vb.)
      "ic_hex": "<hex>"                iç paketi tamamen ver (ic/ic_alan yok sayılır)
      "yuk_hex": "<hex>"               UDP yükü
      "teid_verisi", "es_adresi"       hata_gostergesi IE'leri (varsayılan: oturum TEID'i, UPF'in GTP-U adresi)
      "ham_hex": "<hex>"               tur=ham: GTP-U başlığından sonraki tüm baytlar
      "uzunluk_zorla": <int>           GTP-U başlığındaki uzunluk alanını zorla
  }, "kes": <int>}
"""
import ipaddress
import socket
import struct

GTPU_PORT = 2152
TUR = {"echo": 1, "echo_yanit": 2, "hata_gostergesi": 26, "gpdu": 255, "son_isaret": 254}
TUR_ADI = {v: k for k, v in TUR.items()}


def _sum(b):
    if len(b) % 2:
        b += b"\x00"
    s = sum(struct.unpack("!%dH" % (len(b) // 2), b))
    while s >> 16:
        s = (s & 0xffff) + (s >> 16)
    return (~s) & 0xffff


def ipv4_paket(kaynak, hedef, yuk=b"", alan=None, ek=b""):
    alan = alan or {}
    udp = struct.pack("!HHHH", 40000, 53, 8 + len(yuk), 0) + yuk
    proto = int(alan.get("proto", 17))
    toplam = int(alan.get("uzunluk", 20 + len(ek) + len(udp)))
    bas = struct.pack("!BBHHHBBH4s4s", 0x45, 0, toplam & 0xffff, 1, 0, int(alan.get("ttl", 64)), proto, 0,
                      socket.inet_aton(kaynak), socket.inet_aton(hedef))
    bas = bas[:10] + struct.pack("!H", _sum(bas)) + bas[12:]
    return bas + ek + udp


def ipv6_paket(kaynak, hedef, yuk=b"", alan=None, ek=b""):
    alan = alan or {}
    udp = struct.pack("!HHHH", 40000, 53, 8 + len(yuk), 0) + yuk
    plen = int(alan.get("plen", len(ek) + len(udp)))
    nxt = int(alan.get("nxt", 17))
    bas = struct.pack("!IHBB16s16s", 6 << 28, plen & 0xffff, nxt & 0xff, int(alan.get("ttl", 64)) & 0xff,
                      socket.inet_pton(socket.AF_INET6, kaynak), socket.inet_pton(socket.AF_INET6, hedef))
    return bas + ek + udp


def baslik(tur, teid, govde, seq=None, uzunluk=None):
    if seq is None:
        bayrak, ek = 0x30, b""
    else:
        bayrak, ek = 0x32, struct.pack("!HBB", seq & 0xffff, 0, 0)    # S bayrağı: sıra no + N-PDU + sonraki uzantı
    n = len(ek) + len(govde) if uzunluk is None else int(uzunluk)
    return struct.pack("!BBHI", bayrak, tur, n & 0xffff, teid & 0xffffffff) + ek + govde


def kodla(p, oturum_teid=None, upf_adres="127.0.0.7", ue_ip="10.45.0.2", seq=1):
    """parametre sözlüğü -> GTP-U datagramı (bayt). Hata: ValueError."""
    p = p or {}
    tur = p.get("tur", "gpdu")
    teid = p.get("teid", "oturum")
    if teid == "oturum":
        if oturum_teid is None and tur in ("gpdu", "hata_gostergesi"):
            raise ValueError("teid='oturum' ama bu eşin kurulumunda UPF TEID vermedi (Created PDR/F-TEID yok); "
                             "önce F-TEID'i CH bayraklı bir sess_est gönder ya da teid'i sayı olarak ver")
        teid = oturum_teid or 0
    teid = int(teid)
    if tur == "echo":
        return baslik(TUR["echo"], 0, b"", seq=seq, uzunluk=p.get("uzunluk_zorla"))
    if tur == "ham":
        return baslik(int(p.get("gtp_tur", 255)), teid, bytes.fromhex(p.get("ham_hex", "")), uzunluk=p.get("uzunluk_zorla"))
    if tur == "hata_gostergesi":
        tv = int(p.get("teid_verisi", teid))
        es = p.get("es_adresi", upf_adres)
        a = ipaddress.ip_address(es).packed
        govde = struct.pack("!BI", 16, tv) + struct.pack("!BH", 133, len(a)) + a
        return baslik(TUR["hata_gostergesi"], 0, govde, seq=seq, uzunluk=p.get("uzunluk_zorla"))
    if tur != "gpdu":
        raise ValueError("bilinmeyen gtpu türü: %s (gpdu|echo|hata_gostergesi|ham)" % tur)
    if p.get("ic_hex") is not None:
        ic = bytes.fromhex(p["ic_hex"])
    else:
        yuk = bytes.fromhex(p.get("yuk_hex", "00" * 8))
        ek = bytes.fromhex(p.get("ic_ek_hex", ""))
        tur_ic = p.get("ic", "ipv4")
        if tur_ic == "ipv4":
            ic = ipv4_paket(p.get("ic_kaynak", ue_ip), p.get("ic_hedef", "8.8.8.8"), yuk, p.get("ic_alan"), ek)
        elif tur_ic == "ipv6":
            ic = ipv6_paket(p.get("ic_kaynak", "2001:db8:cafe::2"), p.get("ic_hedef", "2001:db8::1"), yuk, p.get("ic_alan"), ek)
        elif tur_ic == "yok":
            ic = yuk
        else:
            raise ValueError("ic: ipv4 | ipv6 | yok")
    return baslik(TUR["gpdu"], teid, ic, uzunluk=p.get("uzunluk_zorla"))


def coz(veri):
    if not veri or len(veri) < 8:
        return {"ad": "yok"}
    return {"ad": "GTP-U " + TUR_ADI.get(veri[1], str(veri[1])), "gtp_tur": veri[1],
            "teid": struct.unpack("!I", veri[4:8])[0]}
