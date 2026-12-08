"""Yalıtım politikası (fail-closed) testleri: makinenin seviyesi taklit edilir, gerçek süreç çalıştırılmaz."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yalitim  # noqa: E402

_g = _k = 0


def ONAY(kosul, ad):
    global _g, _k
    if kosul:
        _g += 1
        print("  [GECTI] " + ad)
    else:
        _k += 1
        print("  [KALDI] " + ad)


def kur(seviye, izin):
    yalitim._SEVIYE = seviye
    # kismi_run testleri için ağsız önek seviyeyle tutarlı taklit edilir
    yalitim._AGSIZ = None if seviye == "yok" else (False if seviye is None else ["unshare", "-n", "--"])
    yalitim._UYARILDI.clear()
    if izin is None:
        os.environ.pop("FIVEGENT_YALITIM", None)
    else:
        os.environ["FIVEGENT_YALITIM"] = izin


def yalitim_kurulur_mu(seviye, izin):
    kur(seviye, izin)
    try:
        yalitim.Yalitim(["/tmp/fivegent_politika_testi"])
        return True
    except yalitim.YalitimYok:
        return False


def kismi_run_calisir_mi(seviye, izin):
    kur(seviye, izin)
    try:
        yalitim.kismi_run(["true"], capture_output=True)
        return True
    except yalitim.YalitimYok:
        return False


if __name__ == "__main__":
    eski = os.environ.get("FIVEGENT_YALITIM")
    print("\n[P1] varsayılan politika: yalnız tam yalıtım")
    ONAY(yalitim_kurulur_mu("tam", None), "tam yalıtımda çalışılır")
    ONAY(not yalitim_kurulur_mu("kismi", None), "kısmi yalıtımda izinsiz çalışılmaz (fail-closed)")
    ONAY(not yalitim_kurulur_mu("yok", None), "yalıtım yokken izinsiz çalışılmaz")
    ONAY(yalitim_kurulur_mu("tam", "tam"), "FIVEGENT_YALITIM=tam varsayılanla aynı")

    print("\n[P2] açık izinle düşük seviye")
    ONAY(yalitim_kurulur_mu("kismi", "kismi"), "FIVEGENT_YALITIM=kismi ile kısmi yalıtım kabul")
    ONAY(not yalitim_kurulur_mu("yok", "kismi"), "kismi izni yalıtımsız çalışmaya izin vermez")
    ONAY(yalitim_kurulur_mu("yok", "kapali"), "FIVEGENT_YALITIM=kapali ile yalıtımsız çalışılır")

    print("\n[P3] izin, var olan güçlü yalıtımı düşürmez")
    kur("tam", "kapali")
    y = yalitim.Yalitim(["/tmp/fivegent_politika_testi"])
    ONAY(y.seviye == "tam" and y.sar(["true"])[0] == "bwrap", "kapali izni varken bwrap varsa yine bwrap kullanılır")

    print("\n[P4] hatalı değer ve hata iletisi")
    kur("tam", "acik")
    try:
        yalitim.gerekli_seviye()
        ONAY(False, "tanınmayan FIVEGENT_YALITIM değeri reddedildi")
    except ValueError:
        ONAY(True, "tanınmayan FIVEGENT_YALITIM değeri reddedildi")
    kur("kismi", None)
    try:
        yalitim.Yalitim(["/tmp/fivegent_politika_testi"])
        ileti = ""
    except yalitim.YalitimYok as x:
        ileti = str(x)
    ONAY("bubblewrap" in ileti and "FIVEGENT_YALITIM=kismi" in ileti, "hata iletisi kurulum yolunu ve izni anlatır")

    print("\n[P5] eski deney yolu (kismi_run)")
    ONAY(not kismi_run_calisir_mi("yok", None), "ağ ad alanı bile yokken izinsiz çalışmaz")
    ONAY(kismi_run_calisir_mi("yok", "kapali"), "FIVEGENT_YALITIM=kapali ile çalışır")

    print("\n[P6] gerçek makine")
    kur(None, None)
    ONAY(yalitim.kullanilabilir_seviye() in ("tam", "kismi", "yok"), "makine seviyesi: %s" % yalitim._SEVIYE)

    if eski is None:
        os.environ.pop("FIVEGENT_YALITIM", None)
    else:
        os.environ["FIVEGENT_YALITIM"] = eski
    print("\n==== SONUÇ: %d geçti, %d kaldı ====" % (_g, _k))
    sys.exit(0 if _k == 0 else 1)
