#!/usr/bin/env python3
"""AMF lab izi -> mantık kâhini olayları (fivegent/kahin/olay.py JSON satırı sözleşmesi, kahin/nas_ngap.py NAS alanları).

Lab izi (`amf_lab.Istemci` kayıt satırları; amf_tarama `iz.jsonl`) her gönderilen/alınan NGAP ve NAS iletisini yazar.
Bu modül onları kâhin olayına çevirir:
  protokol  "NAS-5GS" | "NGAP"
  mesaj     TS 24.501 / TS 38.413 adı (ör. "Registration Request", "InitialUEMessage")
  yon       "hedefe" (UL, UE/gNB -> AMF) | "hedeften" (DL)
  ue        "imsi-<SUPI>" (koşum boyunca sabit)       es  "gnb-<n>"
  ie        guvenlik_basligi, nas_count (yalnız korumalı UL), ngksi, nia/nea (Security Mode Command), neden
  sonuc     yalnız "hedefe" NAS iletilerinde, ADAPTÖR ÇIKARIMI: aynı UE için bir sonraki UL NAS iletisine kadar gelen DL NAS
            iletileri arasında ret (Registration/Authentication/Service/Security Mode Reject, 5GMM Status,
            Deregistration Request (ağ başlatımlı)) varsa "red"; başka bir DL NAS varsa "kabul"; hiç yoksa "yanitsiz".
            Kesme/bozma mutasyonlu adımlarda AMF yanıtı ileti çözülemediği için gelmeyebilir; o da "yanitsiz" yazılır.
Kâhin tarafı (`kahin/nas_ngap.py`) bu modülü bilmez; birleştirmede `senaryo_kos` buradaki `olaylar()` ile bağlanabilir.
"""
import json
import sys

NAS_AD = {
    # UL (lab istemcisi adları)
    "kayit_istegi": "Registration Request", "kayit_istegi_guti": "Registration Request", "kd_yaniti": "Authentication Response",
    "kd_hatasi": "Authentication Failure", "gm_tamam": "Security Mode Complete", "gm_red": "Security Mode Reject",
    "kayit_tamam": "Registration Complete", "kimlik_yaniti": "Identity Response", "kayit_silme": "Deregistration Request",
    "ue_kayitsil_kabul": "Deregistration Accept", "hizmet_istegi": "Service Request",
    "yap_tamam": "Configuration Update Complete", "gmm_durum": "5GMM Status", "ul_nas_pdu": "UL NAS Transport",
    # DL (nas5g.TUR adları)
    "registration_accept": "Registration Accept", "registration_reject": "Registration Reject",
    "authentication_request": "Authentication Request", "authentication_reject": "Authentication Reject",
    "authentication_result": "Authentication Result", "identity_request": "Identity Request",
    "security_mode_command": "Security Mode Command", "service_accept": "Service Accept", "service_reject": "Service Reject",
    "configuration_update_command": "Configuration Update Command", "dl_nas_transport": "DL NAS Transport",
    "dereg_accept_ue_orig": "Deregistration Accept", "dereg_request_ue_term": "Deregistration Request",
    "gmm_status": "5GMM Status", "notification": "Notification",
}
RET = {"Registration Reject", "Authentication Reject", "Service Reject", "Security Mode Reject", "5GMM Status"}


def _ue(r):
    u = r.get("ue") or {}
    return ("imsi-%s" % u["supi"]) if u.get("supi") else None


def olaylar(kayitlar):
    """Lab iz satırları (tek dizi) -> kâhin olay sözlükleri."""
    out = []
    for i, r in enumerate(kayitlar):
        yon = "hedefe" if r.get("yon") == "ul" else "hedeften"
        if r.get("protokol") == "NAS-5GS":
            mesaj = NAS_AD.get(r.get("mesaj"), str(r.get("mesaj")))
            ie = {k: v for k, v in (r.get("nas_ie") or {}).items() if v is not None}
        else:
            mesaj = str(r.get("mesaj"))
            ie = dict(r.get("ieler") or {})
        out.append({"protokol": r.get("protokol"), "mesaj": mesaj, "yon": yon, "ue": _ue(r), "es": "gnb-%s" % r.get("gnb", 0),
                    "zaman": r.get("zaman"), "ie": ie, "sonuc": None,
                    "kaynak": "%s#%d" % (r.get("dizi", ""), i)})
    # sonuc çıkarımı (UL NAS)
    for i, o in enumerate(out):
        if o["protokol"] != "NAS-5GS" or o["yon"] != "hedefe":
            continue
        dl = []
        for p in out[i + 1:]:
            if p["protokol"] != "NAS-5GS" or p["ue"] != o["ue"]:
                continue
            if p["yon"] == "hedefe":
                break
            dl.append(p["mesaj"])
        ag_kayitsil = "Deregistration Request" in dl
        o["sonuc"] = "red" if (RET & set(dl) or ag_kayitsil) else ("kabul" if dl else "yanitsiz")
    return out


def dizilere_bol(yol):
    """amf_tarama iz.jsonl -> {dizi_adi: [satır, ...]}"""
    out = {}
    for satir in open(yol, encoding="utf-8"):
        r = json.loads(satir)
        out.setdefault(r.get("dizi", ""), []).append(r)
    return out


def main():
    if len(sys.argv) < 3:
        sys.exit("kullanım: amf_kahin.py <iz.jsonl> <cikti.jsonl> [dizi-alt-dizgesi]")
    suz = sys.argv[3] if len(sys.argv) > 3 else None
    n = 0
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        for ad, kay in dizilere_bol(sys.argv[1]).items():
            if suz and suz not in ad:
                continue
            for o in olaylar(kay):
                f.write(json.dumps(o, ensure_ascii=False) + "\n")
                n += 1
    print("%d olay yazıldı" % n)


if __name__ == "__main__":
    main()
