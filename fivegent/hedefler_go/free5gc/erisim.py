"""free5GC: kütüphane düzeyindeki bir paniğin gerçek ağ fonksiyonunda (NF) ağdan erişilebilir olup olmadığının modelsiz ön denetimi.

Üç soru:
  1. Panik yığınındaki hedef kütüphane işlevlerinden hangilerini NF kaynağı çağırıyor? (ad düzeyinde; aday üretir)
  2. NF bu kütüphaneyi hangi goroutine'de çağırıyor ve orada recover var mı, varsa ne yapıyor? (RECOVER_TABLOSU:
     free5GC v4.3.0 kaynak okunarak çıkarıldı; her satırda dosya:satır kanıtı)
  3. Sonuç etiketi: "nf-cikisi" (recover Fatalf -> süreç çıkar), "isci-olumu" (recover yalnız günlükler, işçi goroutine'i
     biter), "hata-donusu" (kütüphane paniği hataya çevirir), "erisilmez-aday" (NF yığındaki işlevlerin hiçbirini çağırmıyor).

Bu denetim AD DÜZEYİNDEDİR (çağrı grafiği değil): "erisilmez-aday" kesin hüküm değildir, "erişilebilir" etiketi de elle
izlenmiş bir yol ya da NF düzeyinde yeniden üretim olmadan bulgu sayılmaz.
"""
import os
import re

# (nf, kütüphane giriş noktası) -> (goroutine/işleyici, recover davranışı, kanıt)
RECOVER_TABLOSU = [
    {"nf": "amf", "kutuphane": "ngap", "giris": "message.Parse", "yer": "ExtractUEID (SCTP okuma goroutine'i, handleConnection)",
     "davranis": "nf-cikisi", "kanit": ["internal/ngap/service/service.go:200 recover -> NgapLog.Fatalf",
                                        "internal/ngap/service/service.go:258 dispatchToWorkerPool",
                                        "internal/ngap/ue_id_extractor.go:15 ngapMessage.Parse(encoded)"]},
    {"nf": "amf", "kutuphane": "ngap", "giris": "message.Parse", "yer": "Dispatch (UE işçi goroutine'i)",
     "davranis": "isci-olumu", "kanit": ["internal/ngap/scheduler.go:47 recover -> Errorf; run() döner, işçi yeniden başlatılmaz",
                                         "internal/ngap/dispatcher.go:30 ngapMessage.Parse(msg)"]},
    {"nf": "amf", "kutuphane": "nas", "giris": "message.Parse/ParseGMM", "yer": "NAS çözümü (UE işçi goroutine'i)",
     "davranis": "hata-donusu", "kanit": ["nas message/message.go:348,495 recover -> error (\"Parse(): panic\")",
                                          "internal/nas/nas_security/security.go:111 message.Parse"]},
    {"nf": "smf", "kutuphane": "nas", "giris": "message.ParseGSM", "yer": "N1 SM konteyneri",
     "davranis": "hata-donusu", "kanit": ["nas message/message.go:590 recover -> error (\"ParseGSM(): panic\")"]},
    {"nf": "smf", "kutuphane": "pfcp", "giris": "message.Parse", "yer": "PFCP receiver goroutine'i",
     "davranis": "nf-cikisi", "kanit": ["internal/pfcp/server.go:259 recover -> Fatalf", "internal/pfcp/server.go:297 message.Parse(packet)"]},
    {"nf": "smf", "kutuphane": "pfcp", "giris": "IE erişimcileri", "yer": "PFCP dispatcher işçileri (işleyiciler)",
     "davranis": "hata-donusu", "kanit": ["internal/pfcp/dispatcher.go:90 dispatchIteration recover -> Errorf, işçi sürer",
                                          "internal/pfcp/dispatcher.go:148 recover"]},
    {"nf": "smf", "kutuphane": "ngap", "giris": "ie.UnmarshalBinary (transfer IE'leri)", "yer": "SBI (HTTP) işleyicileri",
     "davranis": "hata-donusu", "kanit": ["internal/sbi/server.go:149 recover (gin)", "internal/context/ngap_handler.go:51 ngapie.UnmarshalBinary"]},
    {"nf": "upf", "kutuphane": "pfcp", "giris": "message.Parse + IE erişimcileri", "yer": "PfcpServer.main döngüsü (işleyiciler aynı goroutine'de)",
     "davranis": "nf-cikisi", "kanit": ["internal/pfcp/pfcp.go:84 recover -> Fatalf", "internal/pfcp/pfcp.go:126 message.Parse(rcvPkt.Buf)"]},
]

_FUNC = re.compile(r"^func\s*(?:\(\s*\w*\s*\*?(\w+)\s*\)\s*)?(\w+)\s*\(", re.M)
_CERCEVE = re.compile(r"^\s*([\w./*()-]+?)\.(?:\(\*?(\w+)\)\.)?(\w+)\(", re.M)


def kapsayan_islev(dosya, satir):
    """dosya:satır'ı kapsayan Go işlevinin adı ('Tip.Yontem' ya da 'Islev')."""
    metin = open(dosya, errors="replace").read()
    sonuc = None
    for m in _FUNC.finditer(metin):
        if metin.count("\n", 0, m.start()) + 1 > int(satir):
            break
        sonuc = ("%s.%s" % (m.group(1), m.group(2))) if m.group(1) else m.group(2)
    return sonuc


def nf_cagrilari(nf_kok):
    """NF kaynağında (test dışı .go) çağrılan tüm yöntem/işlev adları."""
    adlar = set()
    for kok, dizinler, dosyalar in os.walk(nf_kok):
        dizinler[:] = [d for d in dizinler if d not in (".git", "vendor", "testdata")]
        for f in dosyalar:
            if f.endswith(".go") and not f.endswith("_test.go"):
                adlar.update(re.findall(r"\.(\w+)\(", open(os.path.join(kok, f), errors="replace").read()))
    return adlar


def yigin_islevleri(cikti, modul):
    """Panik çıktısındaki, verilen modüle ait çerçevelerin işlev adları (iç içe yığınlar dahil, sırayla, tekrarsız)."""
    out = []
    for satir in cikti.splitlines():
        s = satir.strip()
        if not s.startswith(modul):
            continue
        m = re.match(re.escape(modul) + r"/[\w/.-]*?\.(?:\(\*?(\w+)\)\.)?(\w+)(?:\.func\d+)?\(", s)
        if m:
            ad = ("%s.%s" % (m.group(1), m.group(2))) if m.group(1) else m.group(2)
            if "Fuzz" not in ad and ad not in out:
                out.append(ad)
    return out


def degerlendir(nf, kutuphane, yigin, nf_adlari):
    """yigin: yigin_islevleri() çıktısı (en içten dışa). Döndürür: {etiket, eslesen, recover}."""
    eslesen = [a for a in yigin if a.split(".")[-1] in nf_adlari]
    satirlar = [r for r in RECOVER_TABLOSU if r["nf"] == nf and r["kutuphane"] == kutuphane]
    if not eslesen:
        return {"etiket": "erisilmez-aday", "eslesen": [], "recover": satirlar}
    # en dış eşleşen işlev bir ayrıştırma giriş noktasıysa (Parse) giriş satırı, değilse erişimci/işleyici satırı uygundur
    giris_mi = any(a.split(".")[-1] in ("Parse", "ParseGMM", "ParseGSM", "UnmarshalBinary") for a in eslesen)
    uygun = [r for r in satirlar if giris_mi == ("Parse" in r["giris"] or "Unmarshal" in r["giris"])] or satirlar
    davranislar = [r["davranis"] for r in uygun]
    for d in ("nf-cikisi", "isci-olumu", "hata-donusu"):
        if d in davranislar:
            return {"etiket": d, "eslesen": eslesen, "recover": uygun}
    return {"etiket": "belirsiz", "eslesen": eslesen, "recover": uygun}
