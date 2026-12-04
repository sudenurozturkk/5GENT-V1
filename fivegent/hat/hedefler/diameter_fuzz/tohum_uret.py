#!/usr/bin/env python3
"""Diameter tohum korpusu üretici (RFC 6733 başlık + AVP kodlaması).

Gerçek 3GPP arayüzlerinden yapısal olarak geçerli istek örnekleri üretir:
S6a AIR/ULR, Gx CCR, Rx AAR, Cx MAR, SWx MAR, temel CER. Değerler sahte
(test PLMN 999/70, uydurma kimlikler); amaç fuzzer'a doğru yapıyı vermek.

Kullanım: tohum_uret.py <cikti_dizini>
"""
import os, struct, sys

V3GPP = 10415
F_M, F_V = 0x40, 0x80


def avp(kod, veri, vendor=None, zorunlu=True):
    bayrak = (F_M if zorunlu else 0) | (F_V if vendor else 0)
    bas = 12 if vendor else 8
    uz = bas + len(veri)
    b = struct.pack(">I", kod) + bytes([bayrak]) + uz.to_bytes(3, "big")
    if vendor:
        b += struct.pack(">I", vendor)
    b += veri
    return b + b"\0" * ((4 - len(b) % 4) % 4)


u32 = lambda v: struct.pack(">I", v)
s = lambda t: t.encode()
grup = lambda *a: b"".join(a)


def mesaj(kod, app, avplar, istek=True, proxy=True):
    govde = b"".join(avplar)
    bayrak = (0x80 if istek else 0) | (0x40 if proxy else 0)
    uz = 20 + len(govde)
    return (bytes([1]) + uz.to_bytes(3, "big") + bytes([bayrak]) + kod.to_bytes(3, "big")
            + u32(app) + u32(0x1234) + u32(0x5678) + govde)


ORTAK = [avp(264, s("mme.test.3gppnetwork.org")), avp(296, s("test.3gppnetwork.org")),
         avp(283, s("test.3gppnetwork.org"))]
OTURUM = lambda: avp(263, s("mme.test;1;2;fivegent"))
VSAI = lambda app: avp(260, grup(avp(266, u32(V3GPP)), avp(258, u32(app))))
PLMN = avp(1407, bytes([0x99, 0xf9, 0x07]), V3GPP)   # Visited-PLMN-Id (999/70)

TOHUMLAR = {
    "cer": mesaj(257, 0, ORTAK[:2] + [avp(257, b"\0\1\x7f\0\0\1"), avp(266, u32(0)),
                 avp(269, s("fivegent")), avp(258, u32(16777251))]),
    "s6a_air": mesaj(318, 16777251, [OTURUM(), VSAI(16777251), avp(277, u32(1))] + ORTAK + [
        avp(1, s("999700000000001")), PLMN,
        avp(1408, grup(avp(1410, u32(1), V3GPP), avp(1412, u32(1), V3GPP),
                       avp(1411, b"\x11" * 30, V3GPP)), V3GPP)]),
    "s6a_ulr": mesaj(316, 16777251, [OTURUM(), VSAI(16777251), avp(277, u32(1))] + ORTAK + [
        avp(1, s("999700000000001")), avp(1032, u32(1004), V3GPP), avp(1405, u32(34), V3GPP), PLMN]),
    "gx_ccr": mesaj(272, 16777238, [OTURUM(), avp(258, u32(16777238))] + ORTAK + [
        avp(416, u32(1)), avp(415, u32(0)), avp(8, b"\x0a\x2d\x00\x02"),
        avp(97, b"\x00\x40" + b"\x20\x01\x0d\xb8\x00\x00\x00\x01"),
        avp(443, grup(avp(450, u32(1)), avp(444, s("999700000000001")))),
        avp(1027, u32(1004), V3GPP)]),
    "rx_aar": mesaj(265, 16777236, [OTURUM(), avp(258, u32(16777236))] + ORTAK + [
        avp(8, b"\x0a\x2d\x00\x02"),
        avp(517, grup(avp(518, u32(1), V3GPP), avp(520, u32(0), V3GPP),
                      avp(519, grup(avp(518, u32(1), V3GPP), avp(507, b"permit out 17 from 10.45.0.2 to any", V3GPP)), V3GPP)), V3GPP)]),
    "cx_mar": mesaj(303, 16777216, [OTURUM(), VSAI(16777216), avp(277, u32(1))] + ORTAK + [
        avp(1, s("999700000000001@ims.test")), avp(601, s("sip:999700000000001@ims.test"), V3GPP),
        avp(607, u32(1), V3GPP),
        avp(612, grup(avp(608, s("Digest-AKAv1-MD5"), V3GPP), avp(610, b"\x22" * 32, V3GPP)), V3GPP),
        avp(602, s("sip:scscf.ims.test"), V3GPP)]),
    "swx_mar": mesaj(303, 16777265, [OTURUM(), VSAI(16777265), avp(277, u32(1))] + ORTAK + [
        avp(1, s("0999700000000001@nai.epc")), avp(607, u32(1), V3GPP),
        avp(612, grup(avp(608, s("EAP-AKA"), V3GPP), avp(610, b"\x33" * 30, V3GPP)), V3GPP)]),
}

if __name__ == "__main__":
    d = sys.argv[1]
    os.makedirs(d, exist_ok=True)
    for ad, veri in TOHUMLAR.items():
        open(os.path.join(d, ad), "wb").write(veri)
    print(f"{len(TOHUMLAR)} tohum yazildi -> {d}")
