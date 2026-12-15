"""NGAP (TS 38.413) kodlayıcı/çözücü — canlı AMF labı için.

İki katman:
  1) Şablonlar (pycrate ASN.1 APER ile): NG Setup, Initial UE Message, Uplink NAS Transport, Initial Context Setup
     Response/Failure, UE Context Release Request/Complete, NG Reset, Error Indication, UE Radio Capability Info
     Indication, PDU Session Resource Setup Response, NAS Non Delivery Indication, RAN Configuration Update.
  2) KAP (kapsayıcı) düzeyi: her NGAP iletisi APER'de bayt hizalı bir kaptır:
        [seçim baytı][procedureCode][kritiklik baytı][açık tür uzunluğu][00][IE sayısı 2B]
        her IE: [id 2B][kritiklik baytı][uzunluk belirleyici][değer baytları]
     Bu katmanda IE'ler ham bayt olarak tutulur; durumlu tarama IE'yi silebilir, çoğaltabilir, sırasını, kritikliğini,
     değerini ya da uzunluk belirleyicisini bozabilir (PFCP TLV desenlerinin NGAP karşılığı). Kodlama yeniden yapılır.

pycrate (LGPL-2.1) isteğe bağlı bağımlılıktır (`pip install -e .[amf-lab]`); yoksa yalnız KAP katmanı çalışır.
"""
import struct

try:
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from pycrate_asn1dir import NGAP as _NGAP
    PYCRATE = True
except ImportError:                      # pragma: no cover - ortam bağımlı
    _NGAP = None
    PYCRATE = False

SECIM = {0: "initiatingMessage", 1: "successfulOutcome", 2: "unsuccessfulOutcome"}
KRITIK = {"reject": 0, "ignore": 1, "notify": 2}

# İşlem kodları (procedureCode)
KOD = {"AMFConfigurationUpdate": 0, "DownlinkNASTransport": 4, "ErrorIndication": 9, "HandoverCancel": 10,
       "HandoverNotification": 11, "HandoverPreparation": 12, "InitialContextSetup": 14, "InitialUEMessage": 15,
       "LocationReport": 18, "NASNonDeliveryIndication": 19, "NGReset": 20, "NGSetup": 21, "Paging": 24,
       "PathSwitchRequest": 25, "PDUSessionResourceModifyIndication": 27, "PDUSessionResourceRelease": 28,
       "PDUSessionResourceSetup": 29, "PDUSessionResourceNotify": 30, "RANConfigurationUpdate": 35,
       "RRCInactiveTransitionReport": 37, "UEContextModification": 40, "UEContextRelease": 41,
       "UEContextReleaseRequest": 42, "UERadioCapabilityInfoIndication": 44, "UplinkNASTransport": 46,
       "UplinkNonUEAssociatedNRPPaTransport": 47, "UplinkRANConfigurationTransfer": 48, "UplinkRANStatusTransfer": 49,
       "UplinkUEAssociatedNRPPaTransport": 50}
KOD_AD = {v: k for k, v in KOD.items()}

# IE kimlikleri (id-...)
ID = {"AMF-UE-NGAP-ID": 10, "RAN-UE-NGAP-ID": 85, "NAS-PDU": 38, "UserLocationInformation": 121,
      "RRCEstablishmentCause": 90, "UEContextRequest": 112, "GlobalRANNodeID": 27, "RANNodeName": 82,
      "SupportedTAList": 102, "DefaultPagingDRX": 21, "Cause": 15, "UE-NGAP-IDs": 114, "FiveG-S-TMSI": 26,
      "ResetType": 88, "UERadioCapability": 117, "PDUSessionResourceSetupListCxtRes": 72,
      "PDUSessionResourceFailedToSetupListCxtRes": 55, "PDUSessionResourceListCxtRelCpl": 60,
      "PDUSessionResourceSetupListSURes": 75, "AMFName": 1, "ServedGUAMIList": 96, "RelativeAMFCapacity": 86,
      "PLMNSupportList": 80, "UESecurityCapabilities": 119, "SecurityKey": 94, "GUAMI": 28, "AllowedNSSAI": 0,
      "TimeToWait": 107, "CriticalityDiagnostics": 19, "PDUSessionResourceReleasedListRelRes": 70,
      "LocationReportingRequestType": 33, "SourceToTarget-TransparentContainer": 101, "HandoverType": 29, "TargetID": 105,
      "PDUSessionResourceListHORqd": 61, "PDUSessionResourceToBeSwitchedDLList": 76, "SourceAMF-UE-NGAP-ID": 100,
      "PDUSessionResourceModifyListModRes": 65}
ID_AD = {v: k for k, v in ID.items()}

PLMN = b"\x00\xf1\x10"          # MCC 001 / MNC 01
TAC = b"\x00\x00\x01"


# ====================================================================== APER kap katmanı
def uzunluk_kodla(n):
    if n < 0x80:
        return bytes([n])
    if n < 0x4000:
        return struct.pack("!H", 0x8000 | n)
    raise ValueError("uzunluk %d: parçalı APER uzunluğu desteklenmiyor" % n)


def uzunluk_coz(veri, i):
    b = veri[i]
    if b & 0x80 == 0:
        return b, i + 1
    if b & 0xC0 == 0x80:
        return ((b & 0x3F) << 8) | veri[i + 1], i + 2
    raise ValueError("parçalı APER uzunluğu")


def kap_coz(veri):
    """Ham NGAP -> {"secim", "kod", "kritiklik", "ies": [{"id","kritiklik","deger"}], "ek_bit"}"""
    secim = veri[0] >> 5 & 0x3
    kod = veri[1]
    kritiklik = veri[2] >> 6
    u, i = uzunluk_coz(veri, 3)
    govde = veri[i:i + u]
    if len(govde) < 3:
        raise ValueError("kısa gövde")
    ek_bit = govde[0] >> 7
    n = struct.unpack("!H", govde[1:3])[0]
    j, ies = 3, []
    for _ in range(n):
        iid = struct.unpack("!H", govde[j:j + 2])[0]
        kr = govde[j + 2] >> 6
        du, j = uzunluk_coz(govde, j + 3)
        ies.append({"id": iid, "kritiklik": kr, "deger": govde[j:j + du]})
        j += du
    return {"secim": secim, "kod": kod, "kritiklik": kritiklik, "ies": ies, "ek_bit": ek_bit}


def kap_kodla(k):
    """kap -> bayt. IE alanları: "uzunluk" (belirleyiciye gerçek yerine yazılır), "sayi" (kaptaki IE sayısı)."""
    ies = b""
    for x in k["ies"]:
        d = bytes(x["deger"])
        u = x.get("uzunluk", len(d))
        ies += struct.pack("!H", x["id"] & 0xFFFF) + bytes([(x.get("kritiklik", 0) & 3) << 6]) + uzunluk_kodla(u) + d
    sayi = k.get("sayi", len(k["ies"]))
    govde = bytes([(k.get("ek_bit", 0) & 1) << 7]) + struct.pack("!H", sayi & 0xFFFF) + ies
    gu = k.get("govde_uzunluk", len(govde))
    return bytes([(k["secim"] & 3) << 5, k["kod"] & 0xFF, (k.get("kritiklik", 0) & 3) << 6]) + uzunluk_kodla(gu) + govde


def ie_bul(k, ad_ya_da_id):
    iid = ID.get(ad_ya_da_id, ad_ya_da_id)
    for x in k["ies"]:
        if x["id"] == iid:
            return x
    return None


# ====================================================================== pycrate şablonları
def _pdu():
    if not PYCRATE:
        raise RuntimeError("pycrate yok: pip install -e .[amf-lab]")
    return _NGAP.NGAP_PDU_Descriptions.NGAP_PDU


LISTE_KOPYA = 0      # >0: "pDUSessionID" taşıyan liste öğeleri bu kadar kez yinelenir (yinelenen öğe mutasyonu)


def _ileti(secim, ad, kod, kritiklik, ies):
    if LISTE_KOPYA:
        ies = [(t, kr, tip, (v + v[:1] * LISTE_KOPYA if isinstance(v, list) and v and isinstance(v[0], dict)
                              and "pDUSessionID" in v[0] else v)) for t, kr, tip, v in ies]
    p = _pdu()
    p.set_val((secim, {"procedureCode": kod, "criticality": kritiklik, "value": (ad, {"protocolIEs": [
        {"id": ID[t] if isinstance(t, str) and t in ID else t, "criticality": kr, "value": (tip, v)}
        for t, kr, tip, v in ies]})}))
    return p.to_aper()


def _konum(plmn=PLMN, tac=TAC, hucre=0x10):
    return ("userLocationInformationNR", {"nR-CGI": {"pLMNIdentity": plmn, "nRCellIdentity": (hucre, 36)},
                                          "tAI": {"pLMNIdentity": plmn, "tAC": tac}})


def ng_setup_request(gnb_id=1, ad="5gent-gnb", plmn=PLMN, tac=TAC, sst=1):
    return _ileti("initiatingMessage", "NGSetupRequest", 21, "reject", [
        ("GlobalRANNodeID", "reject", "GlobalRANNodeID",
         ("globalGNB-ID", {"pLMNIdentity": plmn, "gNB-ID": ("gNB-ID", (gnb_id, 32))})),
        ("RANNodeName", "ignore", "RANNodeName", ad),
        ("SupportedTAList", "reject", "SupportedTAList", [{"tAC": tac, "broadcastPLMNList": [
            {"pLMNIdentity": plmn, "tAISliceSupportList": [{"s-NSSAI": {"sST": bytes([sst])}}]}]}]),
        ("DefaultPagingDRX", "ignore", "PagingDRX", "v128")])


def initial_ue_message(ran_ue_id, nas, s_tmsi=None, neden="mo-Signalling"):
    ies = [("RAN-UE-NGAP-ID", "reject", "RAN-UE-NGAP-ID", ran_ue_id),
           ("NAS-PDU", "reject", "NAS-PDU", bytes(nas)),
           ("UserLocationInformation", "reject", "UserLocationInformation", _konum()),
           ("RRCEstablishmentCause", "ignore", "RRCEstablishmentCause", neden)]
    if s_tmsi is not None:
        ies.append(("FiveG-S-TMSI", "reject", "FiveG-S-TMSI", s_tmsi))
    ies.append(("UEContextRequest", "ignore", "UEContextRequest", "requested"))
    return _ileti("initiatingMessage", "InitialUEMessage", 15, "ignore", ies)


def uplink_nas_transport(amf_ue_id, ran_ue_id, nas):
    return _ileti("initiatingMessage", "UplinkNASTransport", 46, "ignore", [
        ("AMF-UE-NGAP-ID", "reject", "AMF-UE-NGAP-ID", amf_ue_id),
        ("RAN-UE-NGAP-ID", "reject", "RAN-UE-NGAP-ID", ran_ue_id),
        ("NAS-PDU", "reject", "NAS-PDU", bytes(nas)),
        ("UserLocationInformation", "ignore", "UserLocationInformation", _konum())])


def initial_context_setup_response(amf_ue_id, ran_ue_id):
    return _ileti("successfulOutcome", "InitialContextSetupResponse", 14, "reject", [
        ("AMF-UE-NGAP-ID", "ignore", "AMF-UE-NGAP-ID", amf_ue_id),
        ("RAN-UE-NGAP-ID", "ignore", "RAN-UE-NGAP-ID", ran_ue_id)])


def initial_context_setup_failure(amf_ue_id, ran_ue_id, neden=("radioNetwork", "unspecified")):
    return _ileti("unsuccessfulOutcome", "InitialContextSetupFailure", 14, "reject", [
        ("AMF-UE-NGAP-ID", "ignore", "AMF-UE-NGAP-ID", amf_ue_id),
        ("RAN-UE-NGAP-ID", "ignore", "RAN-UE-NGAP-ID", ran_ue_id),
        ("Cause", "ignore", "Cause", neden)])


def ue_context_release_request(amf_ue_id, ran_ue_id, neden=("radioNetwork", "user-inactivity")):
    return _ileti("initiatingMessage", "UEContextReleaseRequest", 42, "ignore", [
        ("AMF-UE-NGAP-ID", "reject", "AMF-UE-NGAP-ID", amf_ue_id),
        ("RAN-UE-NGAP-ID", "reject", "RAN-UE-NGAP-ID", ran_ue_id),
        ("Cause", "ignore", "Cause", neden)])


def ue_context_release_complete(amf_ue_id, ran_ue_id):
    return _ileti("successfulOutcome", "UEContextReleaseComplete", 41, "reject", [
        ("AMF-UE-NGAP-ID", "ignore", "AMF-UE-NGAP-ID", amf_ue_id),
        ("RAN-UE-NGAP-ID", "ignore", "RAN-UE-NGAP-ID", ran_ue_id),
        ("UserLocationInformation", "ignore", "UserLocationInformation", _konum())])


def ng_reset(tumu=True, amf_ue_id=None, ran_ue_id=None, neden=("misc", "unspecified")):
    if tumu:
        rt = ("nG-Interface", "reset-all")
    else:
        oge = {}
        if amf_ue_id is not None:
            oge["aMF-UE-NGAP-ID"] = amf_ue_id
        if ran_ue_id is not None:
            oge["rAN-UE-NGAP-ID"] = ran_ue_id
        rt = ("partOfNG-Interface", [oge])
    return _ileti("initiatingMessage", "NGReset", 20, "reject", [
        ("Cause", "ignore", "Cause", neden), ("ResetType", "reject", "ResetType", rt)])


def error_indication(amf_ue_id=None, ran_ue_id=None, neden=("protocol", "unspecified")):
    ies = []
    if amf_ue_id is not None:
        ies.append(("AMF-UE-NGAP-ID", "ignore", "AMF-UE-NGAP-ID", amf_ue_id))
    if ran_ue_id is not None:
        ies.append(("RAN-UE-NGAP-ID", "ignore", "RAN-UE-NGAP-ID", ran_ue_id))
    ies.append(("Cause", "ignore", "Cause", neden))
    return _ileti("initiatingMessage", "ErrorIndication", 9, "ignore", ies)


def ue_radio_capability_info_indication(amf_ue_id, ran_ue_id, yetenek=b"\x01\x02\x03\x04"):
    return _ileti("initiatingMessage", "UERadioCapabilityInfoIndication", 44, "ignore", [
        ("AMF-UE-NGAP-ID", "reject", "AMF-UE-NGAP-ID", amf_ue_id),
        ("RAN-UE-NGAP-ID", "reject", "RAN-UE-NGAP-ID", ran_ue_id),
        ("UERadioCapability", "ignore", "UERadioCapability", yetenek)])


def nas_non_delivery_indication(amf_ue_id, ran_ue_id, nas, neden=("radioNetwork", "unspecified")):
    return _ileti("initiatingMessage", "NASNonDeliveryIndication", 19, "ignore", [
        ("AMF-UE-NGAP-ID", "reject", "AMF-UE-NGAP-ID", amf_ue_id),
        ("RAN-UE-NGAP-ID", "reject", "RAN-UE-NGAP-ID", ran_ue_id),
        ("NAS-PDU", "ignore", "NAS-PDU", bytes(nas)),
        ("Cause", "ignore", "Cause", neden)])


def ran_configuration_update(ad="5gent-gnb-g"):
    return _ileti("initiatingMessage", "RANConfigurationUpdate", 35, "reject", [
        ("RANNodeName", "ignore", "RANNodeName", ad),
        ("SupportedTAList", "reject", "SupportedTAList", [{"tAC": TAC, "broadcastPLMNList": [
            {"pLMNIdentity": PLMN, "tAISliceSupportList": [{"s-NSSAI": {"sST": b"\x01"}}]}]}])])


def kurulum_yanit_aktarimi(gnb_ip="127.0.0.50", teid=1, qfi=1):
    """Geçerli PDUSessionResourceSetupResponseTransfer: gNB'nin indirme yönü GTP-U tüneli ve kabul edilen QoS akışı."""
    if not PYCRATE:
        raise RuntimeError("pycrate yok: pip install -e .[amf-lab]")
    t = _NGAP.NGAP_IEs.PDUSessionResourceSetupResponseTransfer
    ip = int.from_bytes(bytes(int(x) for x in gnb_ip.split(".")), "big")
    t.set_val({"dLQosFlowPerTNLInformation": {
        "uPTransportLayerInformation": ("gTPTunnel", {"transportLayerAddress": (ip, 32), "gTP-TEID": struct.pack("!I", teid)}),
        "associatedQosFlowList": [{"qosFlowIdentifier": qfi}]}})
    return t.to_aper()


def pdu_session_resource_setup_response(amf_ue_id, ran_ue_id, psi=1, aktarim=b"\x00"):
    return _ileti("successfulOutcome", "PDUSessionResourceSetupResponse", 29, "reject", [
        ("AMF-UE-NGAP-ID", "ignore", "AMF-UE-NGAP-ID", amf_ue_id),
        ("RAN-UE-NGAP-ID", "ignore", "RAN-UE-NGAP-ID", ran_ue_id),
        ("PDUSessionResourceSetupListSURes", "ignore", "PDUSessionResourceSetupListSURes",
         [{"pDUSessionID": psi, "pDUSessionResourceSetupResponseTransfer": aktarim}])])


def _ids(amf_ue_id, ran_ue_id, kr="reject"):
    return [("AMF-UE-NGAP-ID", kr, "AMF-UE-NGAP-ID", amf_ue_id), ("RAN-UE-NGAP-ID", kr, "RAN-UE-NGAP-ID", ran_ue_id)]


def ue_context_modification_response(amf_ue_id, ran_ue_id):
    return _ileti("successfulOutcome", "UEContextModificationResponse", 40, "reject", _ids(amf_ue_id, ran_ue_id, "ignore"))


def ue_context_modification_failure(amf_ue_id, ran_ue_id, neden=("radioNetwork", "unspecified")):
    return _ileti("unsuccessfulOutcome", "UEContextModificationFailure", 40, "reject",
                  _ids(amf_ue_id, ran_ue_id, "ignore") + [("Cause", "ignore", "Cause", neden)])


def handover_cancel(amf_ue_id, ran_ue_id, neden=("radioNetwork", "unspecified")):
    return _ileti("initiatingMessage", "HandoverCancel", 10, "reject",
                  _ids(amf_ue_id, ran_ue_id) + [("Cause", "ignore", "Cause", neden)])


def handover_notify(amf_ue_id, ran_ue_id):
    return _ileti("initiatingMessage", "HandoverNotify", 11, "ignore",
                  _ids(amf_ue_id, ran_ue_id) + [("UserLocationInformation", "ignore", "UserLocationInformation", _konum())])


def handover_required(amf_ue_id, ran_ue_id, hedef_gnb=2, psi=1, kap=b"\x00\x01"):
    hedef = ("targetRANNodeID", {"globalRANNodeID": ("globalGNB-ID", {"pLMNIdentity": PLMN, "gNB-ID": ("gNB-ID", (hedef_gnb, 32))}),
                                 "selectedTAI": {"pLMNIdentity": PLMN, "tAC": TAC}})
    return _ileti("initiatingMessage", "HandoverRequired", 12, "reject", _ids(amf_ue_id, ran_ue_id) + [
        ("HandoverType", "reject", "HandoverType", "intra5gs"),
        ("Cause", "ignore", "Cause", ("radioNetwork", "handover-desirable-for-radio-reason")),
        ("TargetID", "reject", "TargetID", hedef),
        ("PDUSessionResourceListHORqd", "reject", "PDUSessionResourceListHORqd",
         [{"pDUSessionID": psi, "handoverRequiredTransfer": b"\x00"}]),
        ("SourceToTarget-TransparentContainer", "reject", "SourceToTarget-TransparentContainer", kap)])


def path_switch_request(kaynak_amf_ue_id, ran_ue_id, psi=1):
    return _ileti("initiatingMessage", "PathSwitchRequest", 25, "reject", [
        ("RAN-UE-NGAP-ID", "reject", "RAN-UE-NGAP-ID", ran_ue_id),
        ("SourceAMF-UE-NGAP-ID", "reject", "AMF-UE-NGAP-ID", kaynak_amf_ue_id),
        ("UserLocationInformation", "ignore", "UserLocationInformation", _konum()),
        ("UESecurityCapabilities", "ignore", "UESecurityCapabilities",
         {"nRencryptionAlgorithms": (0xE000, 16), "nRintegrityProtectionAlgorithms": (0xE000, 16),
          "eUTRAencryptionAlgorithms": (0xE000, 16), "eUTRAintegrityProtectionAlgorithms": (0xE000, 16)}),
        ("PDUSessionResourceToBeSwitchedDLList", "reject", "PDUSessionResourceToBeSwitchedDLList",
         [{"pDUSessionID": psi, "pathSwitchRequestTransfer": b"\x00"}])])


def pdu_session_resource_release_response(amf_ue_id, ran_ue_id, psi=1):
    return _ileti("successfulOutcome", "PDUSessionResourceReleaseResponse", 28, "reject", _ids(amf_ue_id, ran_ue_id, "ignore") + [
        ("PDUSessionResourceReleasedListRelRes", "ignore", "PDUSessionResourceReleasedListRelRes",
         [{"pDUSessionID": psi, "pDUSessionResourceReleaseResponseTransfer": b"\x00"}])])


def pdu_session_resource_modify_response(amf_ue_id, ran_ue_id, psi=1):
    return _ileti("successfulOutcome", "PDUSessionResourceModifyResponse", 26, "reject", _ids(amf_ue_id, ran_ue_id, "ignore") + [
        ("PDUSessionResourceModifyListModRes", "ignore", "PDUSessionResourceModifyListModRes",
         [{"pDUSessionID": psi, "pDUSessionResourceModifyResponseTransfer": b"\x00"}])])


def location_report(amf_ue_id, ran_ue_id):
    return _ileti("initiatingMessage", "LocationReport", 18, "ignore", _ids(amf_ue_id, ran_ue_id) + [
        ("UserLocationInformation", "ignore", "UserLocationInformation", _konum()),
        ("LocationReportingRequestType", "ignore", "LocationReportingRequestType",
         {"eventType": "direct", "reportArea": "cell"})])


def amf_configuration_update_ack():
    return _ileti("successfulOutcome", "AMFConfigurationUpdateAcknowledge", 0, "reject", [])


def uplink_ran_configuration_transfer():
    return _ileti("initiatingMessage", "UplinkRANConfigurationTransfer", 48, "ignore", [])


SABLONLAR = {
    "ng_setup": ng_setup_request, "initial_ue": initial_ue_message, "ul_nas": uplink_nas_transport,
    "ics_yanit": initial_context_setup_response, "ics_hata": initial_context_setup_failure,
    "baglam_birak_iste": ue_context_release_request, "baglam_birak_tamam": ue_context_release_complete,
    "ng_reset": ng_reset, "hata_bildir": error_indication, "radyo_yetenek": ue_radio_capability_info_indication,
    "nas_iletilemedi": nas_non_delivery_indication, "ran_yapilandirma": ran_configuration_update,
    "pdu_kurulum_yanit": pdu_session_resource_setup_response,
    "baglam_degistir_yanit": ue_context_modification_response, "baglam_degistir_hata": ue_context_modification_failure,
    "ho_iptal": handover_cancel, "ho_bildir": handover_notify, "ho_gerekli": handover_required,
    "yol_degistir": path_switch_request, "pdu_birak_yanit": pdu_session_resource_release_response,
    "pdu_degistir_yanit": pdu_session_resource_modify_response, "konum_raporu": location_report,
    "amf_yapilandirma_onay": amf_configuration_update_ack, "ran_yapilandirma_aktar": uplink_ran_configuration_transfer,
}
UE_SABLONLARI = ("ics_yanit", "ics_hata", "baglam_birak_tamam", "radyo_yetenek", "baglam_degistir_yanit", "baglam_degistir_hata",
                 "ho_iptal", "ho_bildir", "ho_gerekli", "yol_degistir", "pdu_birak_yanit", "pdu_degistir_yanit", "konum_raporu")


# ====================================================================== çözme
def coz(veri):
    """Ham NGAP -> özet sözlük. pycrate varsa tam çözüm (işlem adı, IE değerleri), yoksa kap düzeyi."""
    o = {"uzunluk": len(veri)}
    try:
        k = kap_coz(veri)
    except (ValueError, IndexError, struct.error) as e:
        return dict(o, hata="kap çözülemedi: %s" % e)
    o.update(secim=SECIM.get(k["secim"]), kod=k["kod"], islem=KOD_AD.get(k["kod"], "kod_%d" % k["kod"]),
             ie_idler=[x["id"] for x in k["ies"]])
    if PYCRATE:
        p = _pdu()
        try:
            p.from_aper(bytes(veri))
            secim, govde = p.get_val()
            o["ad"] = govde["value"][0]
            for x in govde["value"][1]["protocolIEs"]:
                tip, v = x["value"]
                if tip in ("AMF-UE-NGAP-ID", "RAN-UE-NGAP-ID", "NAS-PDU", "Cause", "TimeToWait", "AMFName",
                           "RelativeAMFCapacity"):
                    o[tip] = v
                elif tip == "UE-NGAP-IDs":
                    o[tip] = v
        except Exception as e:                      # pycrate çok çeşitli istisna atar
            o["pycrate_hata"] = "%s: %s" % (type(e).__name__, str(e)[:120])
    else:
        for x in k["ies"]:
            if x["id"] == ID["NAS-PDU"]:
                try:
                    u, i = uzunluk_coz(x["deger"], 0)
                    o["NAS-PDU"] = x["deger"][i:i + u]
                except (ValueError, IndexError):
                    pass
    return o
