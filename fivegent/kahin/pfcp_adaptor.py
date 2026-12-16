"""PFCP adaptörü: canlı lab dizi kaydını (fivegent/lab/nf.py CanliNF.dizi_calistir sonucu) kâhin olaylarına çevirir.

Her gönderilen PFCP adımı TEK bir "hedefe" olayıdır; UPF'in yanıtı aynı olayın `sonuc` ve `ie.yanit_*` alanlarına yazılır:
  mesaj   : istek adı (ör. "Session Modification Request")
  es      : isteği gönderen CP eşinin adresi (UPF eşi kaynak adresle tanır; şablonlarda Node ID = bu adres)
  sonuc   : yanıt Cause = 1 -> "kabul"; başka Cause -> "red"; yanıt yok -> "yanitsiz"; Cause'suz yanıt -> "kabul"
  ie.seid : istek başlığındaki SEID (S bayrağı yoksa yok)
  ie.cp_seid, ie.f_seid_ip : Session Establishment'taki CP F-SEID
  ie.ue_ip : istekteki ilk UE IP Address (IPv4); Modification/Deletion'da, o SEID'i döndüren kabul edilmiş kurulumun UE IP'si
  ie.node_id, ie.yanit_cause, ie.yanit_up_seid (yanıttaki UP F-SEID)
  ie.olusturulan_pdr, ie.kaldirilan_pdr : istekteki Create PDR / Remove PDR kimlikleri (liste, mesajdaki sırayla)
GTP-U adımları ve kodlanamayan (gönderilmeyen) adımlar olay üretmez; sayıları `atlanan` ile döner.

İstek ayrıntısı önce adım kaydındaki `istek` alanından (nf.py bunu yazar) okunur; eski kayıtlarda yoksa adım, nf.py'nin
yaptığı gibi yeniden kodlanır (aynı durum izleme: eş başına son UP SEID).
"""
from __future__ import annotations

import hashlib
import ipaddress
import struct
from typing import Any

from fivegent.lab import pfcp

from .olay import Olay

ISTEK_ADI = {1: "Heartbeat Request", 5: "Association Setup Request", 7: "Association Update Request",
             9: "Association Release Request", 12: "Node Report Request", 50: "Session Establishment Request",
             52: "Session Modification Request", 54: "Session Deletion Request", 56: "Session Report Request"}
YANIT_TURLERI = {2, 6, 8, 10, 13, 51, 53, 55, 57}


def _ipv4(b: bytes) -> str | None:
    return str(ipaddress.IPv4Address(b)) if len(b) == 4 else None


def _ilk(ies: list[dict], tip: int) -> dict | None:
    """Ağaçta (derinlik öncelikli) ilk eşleşen IE."""
    for x in ies:
        if x["tip"] == tip:
            return x
        if x.get("alt"):
            y = _ilk(x["alt"], tip)
            if y is not None:
                return y
    return None


def istek_ozet(veri: bytes) -> dict[str, Any]:
    """Gönderilen PFCP isteğinin kâhinin baktığı alanları. Kesik/bozuk mesajda okunabilen kadarı döner."""
    if len(veri) < 8:
        return {"hata": "kısa mesaj"}
    s = veri[0] & 0x01
    out: dict[str, Any] = {"tip": veri[1]}
    if s:
        if len(veri) < 16:
            return dict(out, hata="kısa başlık")
        out["seid"] = struct.unpack("!Q", veri[4:12])[0]
    try:
        ies = pfcp.ie_coz(veri[4 + (8 if s else 0) + 4:])
    except (struct.error, IndexError):
        return dict(out, hata="IE çözülemedi")
    # gövde özeti: aynı içerikli oturum isteğini (sıra numarası ve SEID dışında) tanımak için (K-PFCP-07). Yalnız oturum
    # mesajlarında: Association/Heartbeat gövdesi canlı NF'in Recovery Time Stamp ayarına göre değişir.
    if veri[1] >= 50:
        out["govde_ozeti"] = hashlib.sha1(veri[4 + (8 if s else 0) + 4:]).hexdigest()[:12]
    n = _ilk(ies, pfcp.IE["node_id"])
    if n and len(n["deger"]) >= 5 and n["deger"][0] & 0x0f == 0:
        out["node_id"] = _ipv4(n["deger"][1:5])
    f = next((x for x in ies if x["tip"] == pfcp.IE["f_seid"]), None)
    if f and len(f["deger"]) >= 9:
        out["cp_seid"] = struct.unpack("!Q", f["deger"][1:9])[0]
        if f["deger"][0] & 0x02 and len(f["deger"]) >= 13:
            out["f_seid_ip"] = _ipv4(f["deger"][9:13])
    # oturumun PDR kimlikleri (K-PFCP-08): üst düzey Create PDR / Remove PDR IE'lerinin içindeki PDR ID'ler, mesajdaki sırayla
    for alan, tur in (("olusturulan_pdr", "create_pdr"), ("kaldirilan_pdr", "remove_pdr")):
        idler = []
        for x in ies:
            if x["tip"] == pfcp.IE[tur]:
                p_ = next((y for y in x.get("alt") or [] if y["tip"] == pfcp.IE["pdr_id"] and len(y["deger"]) >= 2), None)
                if p_ is not None:
                    idler.append(struct.unpack("!H", p_["deger"][:2])[0])
        if idler:
            out[alan] = idler
    u = _ilk(ies, pfcp.IE["ue_ip_address"])
    if u and len(u["deger"]) >= 5 and u["deger"][0] & 0x02:
        out["ue_ip"] = _ipv4(u["deger"][1:5])
    return out


def _yeniden_kodla(dizi: list[dict], adimlar: list[dict], varsayilan_cp: str) -> dict[int, dict]:
    """Eski kayıtlar için: nf.py'nin durum izlemesini (eş başına UP SEID) taklit ederek istekleri yeniden kodlar."""
    durum: dict[str, dict] = {}
    out: dict[int, dict] = {}
    yanit = {a["adim"]: a for a in adimlar if "adim" in a}
    for i, adim in enumerate(dizi[:40]):
        if adim.get("sablon") == "gtpu" or i not in yanit or yanit[i].get("hata"):
            continue
        cp = adim.get("cp") or varsayilan_cp
        d = durum.setdefault(cp, {})
        adim = cozumle_seid(adim, durum)
        try:
            out[i] = istek_ozet(pfcp.adim_kodla(adim, 1, d, cp))
        except (ValueError, KeyError):
            continue
        y = yanit[i].get("yanit") or {}
        if y.get("up_seid"):
            d["up_seid"] = y["up_seid"]
    return out


def cozumle_seid(adim: dict, durum: dict[str, dict]) -> dict:
    """Adımdaki "seid": "es:<adres>" başvurusunu o eşin son UP SEID'ine çevirir (eşler arası senaryolar).
    Eşin henüz SEID'i yoksa 0 kullanılır. Başka biçimler olduğu gibi kalır."""
    s = adim.get("seid")
    if isinstance(s, str) and s.startswith("es:"):
        return dict(adim, seid=int((durum.get(s[3:]) or {}).get("up_seid") or 0))
    return adim


def olaylar(dizi: list[dict], sonuc: dict, dizi_id: str = "d", varsayilan_cp: str = "127.0.0.8") -> tuple[list[Olay], dict]:
    """(olaylar, bilgi). bilgi: {"atlanan": {...}, "durum": süreç durumu}."""
    adimlar = sonuc.get("adimlar") or []
    yedek = None
    atlanan = {"gtpu": 0, "gonderilmedi": 0, "cozulemedi": 0}
    ue_ip_seid: dict[int, str] = {}
    seid_baglam: dict[int, str] = {}
    out: list[Olay] = []
    for a in adimlar:
        if a.get("hata"):
            atlanan["gonderilmedi"] += 1
            continue
        if a.get("sablon") == "gtpu":
            atlanan["gtpu"] += 1
            continue
        ist = a.get("istek")
        if ist is None:
            if yedek is None:
                yedek = _yeniden_kodla(dizi, adimlar, varsayilan_cp)
            ist = yedek.get(a["adim"])
        if not ist or "tip" not in ist:
            atlanan["cozulemedi"] += 1
            continue
        y = a.get("yanit") or {}
        if not y or y.get("yanit") == "yok" or "tip" not in y:
            durum = "yanitsiz"
        elif y.get("tip") not in YANIT_TURLERI:
            durum = "yanitsiz"            # araya giren istek (ör. UPF'in Heartbeat'i) yanıt sayılmaz
        elif y.get("cause") is None:
            durum = "kabul"
        else:
            durum = "kabul" if y.get("cause") == 1 else "red"
        ie: dict[str, Any] = {k: ist[k] for k in ("seid", "cp_seid", "f_seid_ip", "ue_ip", "node_id", "govde_ozeti",
                                                    "olusturulan_pdr", "kaldirilan_pdr")
                              if ist.get(k) is not None}
        if y.get("cause") is not None:
            ie["yanit_cause"] = y["cause"]
        if y.get("up_seid"):
            ie["yanit_up_seid"] = y["up_seid"]
        tip = ist["tip"]
        if tip == pfcp.SESS_EST_REQ and durum == "kabul" and ie.get("ue_ip") and ie.get("yanit_up_seid"):
            ue_ip_seid[ie["yanit_up_seid"]] = ie["ue_ip"]
        if tip in (pfcp.SESS_MOD_REQ, pfcp.SESS_DEL_REQ) and "ue_ip" not in ie and ie.get("seid") in ue_ip_seid:
            ie["ue_ip"] = ue_ip_seid[ie["seid"]]
        # cp_baglam: oturumun CP tarafı kimliği (F-SEID adresi/SEID). Establishment'ta istekten; Modification/Deletion'da
        # o SEID'i döndüren kabul edilmiş kurulumdan. Reddedilen tekrar kurulumu var olan oturuma bağlamak için.
        if tip == pfcp.SESS_EST_REQ and ie.get("cp_seid") is not None:
            ie["cp_baglam"] = "%s/%d" % (ie.get("f_seid_ip") or a.get("cp") or varsayilan_cp, ie["cp_seid"])
            if durum == "kabul" and ie.get("yanit_up_seid"):
                seid_baglam[ie["yanit_up_seid"]] = ie["cp_baglam"]
        elif tip in (pfcp.SESS_MOD_REQ, pfcp.SESS_DEL_REQ) and ie.get("seid") in seid_baglam:
            ie["cp_baglam"] = seid_baglam[ie["seid"]]
        out.append(Olay(protokol="PFCP", mesaj=ISTEK_ADI.get(tip, "PFCP mesaj %d" % tip), yon="hedefe",
                        es=a.get("cp") or varsayilan_cp, zaman=None, ie=ie, sonuc=durum,
                        kaynak="%s/adim%d" % (dizi_id, a["adim"])))
    return out, {"atlanan": atlanan, "durum": sonuc.get("durum")}
