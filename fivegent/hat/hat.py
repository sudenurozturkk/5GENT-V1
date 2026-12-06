#!/usr/bin/env python3
"""
hat.py — 5GENT 5 bileşenli hattının orkestratörü (iskelet).

Plan §3'teki hattı uçtan uca koşar:
  [1] Hedef Hazırlayıcı (STUB) : hedefi seçer (sentetik sbi_parca_hedef; gerçek
      Open5GS derlemesi ayrı/gözetimli adım — bkz. hedefler/open5gs_*_harness.c).
  [2] Harness Üreten Ajan      : harness_ajani — üret + derle (+tamir döngüsü).
  [3] Fuzzing Motoru           : libFuzzer'ı kısa bütçeyle koşar; çökme + artefakt.
  [4] Çökme Sınıflandırıcı     : siniflandirici — ASan -> yapılandırılmış bulgu;
      ayrıca -minimize_crash ile küçültür.
  [5] Doğrulama/Rapor Ajanı    : dogrulayici — gerçek aday mı / yanlış alarm mı.

DÜRÜST SINIR: [2] üretici ŞABLON tabanlı, [5] SEZGİSEL (LLM yuvaları işaretli);
[1] gerçek Open5GS yerine sentetik hedef kullanır. Bu, hat MEKANİĞİNİN uçtan
uca çalıştığını tekrar üretilebilir biçimde gösterir — "yeni açık" iddiası yok.

Kullanım:
  python3 hat.py                 # zafiyetli hedef (çökme beklenir)
  python3 hat.py --yamali        # yamalı hedef (çökme beklenmez; regresyon ayracı)
"""
import os, sys, json, subprocess, tempfile, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness_ajani
import siniflandirici
import dogrulayici
import os as _os_y, sys as _sys_y
_sys_y.path.insert(0, _os_y.path.join(_os_y.path.dirname(_os_y.path.abspath(__file__)), "..", "guvenlik"))
import yalitim as _yalitim  # noqa: E402  (modelin ürettiği kod: temiz ortam + ağsız ad alanı)

BURASI = os.path.dirname(os.path.abspath(__file__))
HEDEF_C = os.path.join(BURASI, "hedefler", "sbi_parca_hedef.c")
HEDEF_H = os.path.join(BURASI, "hedefler", "sbi_parca_hedef.h")
FUZZ_BUTCE_RUNS = 2_000_000   # çökme saniyeler içinde düşmezse dur
FUZZ_MAKS_SURE_SN = 120       # duvar-saati güvenlik sınırı (bkz. inceleme C2)

# libFuzzer çökme işaretleri — ASan'a BAĞLI DEĞİL. ogs_assert()/abort, OOM ve
# timeout ASan hata satırı üretmez; bunları da çökme saymak, [4]/[5] yanlış-alarm
# triajının bu vakaları görebilmesi için şarttır (inceleme A1).
_LF_COKME_ISARETLERI = (
    "ERROR: AddressSanitizer",
    "ERROR: libFuzzer",
    "libFuzzer: deadly signal",
    "libFuzzer: out-of-memory",
    "libFuzzer: timeout",
    "UndefinedBehaviorSanitizer",
    "ERROR: LeakSanitizer",
)


def _cokme_tespit(metin: str, art) -> bool:
    """Çökme oldu mu? ASan'a bağlı DEĞİL: artefakt yazıldıysa YA DA libFuzzer bir
    çökme işareti bastıysa çökme sayılır. Saf/test edilebilir (inceleme A1/D1)."""
    return (art is not None) or any(s in (metin or "") for s in _LF_COKME_ISARETLERI)


def _fuzz_calistir(binary, calisma_dizin):
    """[3] libFuzzer'ı koşar. (cokme_var, cokme_metni, artefakt_yolu) döndürür."""
    art_prefix = os.path.join(calisma_dizin, "crash-")
    cmd = [binary, "-runs=%d" % FUZZ_BUTCE_RUNS,
           "-max_total_time=%d" % FUZZ_MAKS_SURE_SN,
           "-artifact_prefix=" + art_prefix, "-print_final_stats=0"]
    p = _yalitim.kismi_run(cmd, capture_output=True, text=True, cwd=calisma_dizin)
    metin = p.stdout + "\n" + p.stderr
    arts = glob.glob(art_prefix + "*")
    art = arts[0] if arts else None
    return _cokme_tespit(metin, art), metin, art


def _minimize(binary, artefakt, calisma_dizin):
    """[4] -minimize_crash ile girdiyi küçültür. (boyut, mini_asan_metni) döndürür."""
    mini = os.path.join(calisma_dizin, "min-crash")
    cmd = [binary, "-minimize_crash=1", "-runs=20000",
           "-exact_artifact_path=" + mini, artefakt]
    p = _yalitim.kismi_run(cmd, capture_output=True, text=True, cwd=calisma_dizin)
    boyut = os.path.getsize(mini) if os.path.exists(mini) else os.path.getsize(artefakt)
    # Küçültülmüş girdiyi bir kez daha koşup temiz ASan metni al.
    rr = _yalitim.kismi_run([binary, mini], capture_output=True, text=True, cwd=calisma_dizin)
    return boyut, (rr.stdout + "\n" + rr.stderr)


def kos(yamali=False):
    sonuc = {"hedef": "sbi_parca_hedef" + (" (YAMALI)" if yamali else " (zafiyetli)"),
             "adimlar": [], "bulgu": None, "dogrulama": None}
    log = sonuc["adimlar"]

    with tempfile.TemporaryDirectory() as d:
        # --- [2] harness üret + derle ---
        extra = ["-DFIVEGENT_YAMALI"] if yamali else []
        # Yamalı sürümü derlemek için hedef .c'yi derleme bayrağıyla ön-derleyip
        # harness_ajani'ya nesne olarak vermek yerine, basitlik için hedef .c'yi
        # doğrudan derleyen akışta -D bayrağını enjekte ediyoruz:
        r2 = _harness_uret_derle_bayrakli(d, extra, log)
        if not r2["ok"]:
            log.append("[2] HARNESS DERLENEMEDI: %s" % r2["son_hata"])
            return sonuc
        binary = r2["binary"]

        # --- [3] fuzz ---
        cokme, metin, art = _fuzz_calistir(binary, d)
        log.append("[3] fuzzing: %s" % ("COKME DUSTU" if cokme else "cokme yok (butce doldu)"))
        if not cokme:
            # Yamalı hedef için beklenen yol: temiz çıkış.
            sonuc["dogrulama"] = dogrulayici.dogrula(
                siniflandirici.siniflandir(metin))
            return sonuc

        # --- [4] sınıflandır + (artefakt varsa) minimize ---
        if art is not None:
            boyut, mini_metin = _minimize(binary, art, d)
            log.append("[4] minimize: cokme girdisi %d bayta indi" % boyut)
            cokme_metin = mini_metin or metin
        else:
            # Artefakt yok ama çökme işareti var (ör. erken deadly-signal): ham
            # koşum metnini sınıflandır — çökme yine [4]/[5]'e ulaşır (inceleme A1).
            log.append("[4] minimize atlandi (artefakt yok); ham cokme metni kullanilir")
            cokme_metin = metin
        bulgu = siniflandirici.siniflandir(cokme_metin)
        sonuc["bulgu"] = bulgu
        log.append("[4] siniflandi: %s (%s, %s bayt) @ %s  dedup=%s" % (
            bulgu["hata_sinifi"], bulgu["erisim"], bulgu["eri_boyut_bayt"],
            bulgu["kaynak_konum"], bulgu["stack_hash"]))

        # --- [5] doğrula ---
        dog = dogrulayici.dogrula(
            bulgu,
            hedef_isaretleri=["sbi_parca_hedef"],
            minimize_edildi=True)
        sonuc["dogrulama"] = dog
        log.append("[5] dogrulama: %s (guven=%s)" % (dog["etiket"], dog["guven"]))

    return sonuc


def _harness_uret_derle_bayrakli(calisma_dizin, extra_bayraklar, log):
    """harness_ajani akışının -D bayraklı sürümü (yamalı/zafiyetli seçimi için).
    [2A] çözümleme + [2B] üretim harness_ajani'dan; derleme burada bayraklı."""
    cozum = harness_ajani.fonksiyon_cozumle(HEDEF_H)
    log.append("[2A] cozumleyici: ad=%s imza=%s fuzz_uygun=%s" % (
        cozum["ad"], cozum["imza"], cozum["fuzz_uygun"]))
    kaynak = harness_ajani.uret(cozum, HEDEF_H)
    hpath = os.path.join(calisma_dizin, "harness.c")
    open(hpath, "w").write(kaynak)
    cikti = os.path.join(calisma_dizin, "fuzz_binary")
    hedef_dizin = os.path.dirname(HEDEF_C)
    cmd = (["clang", "-g", "-O1", "-fsanitize=address,fuzzer", "-I", hedef_dizin]
           + extra_bayraklar + [hpath, HEDEF_C, "-o", cikti])
    p = _yalitim.kismi_run(cmd, capture_output=True, text=True)
    if p.returncode == 0:
        log.append("[2C] derleme: BASARILI (bayraklar: %s)" % (" ".join(extra_bayraklar) or "yok"))
        return {"ok": True, "binary": cikti, "son_hata": ""}
    return {"ok": False, "binary": None,
            "son_hata": (p.stderr.strip().splitlines() or ["?"])[-1]}


if __name__ == "__main__":
    yamali = "--yamali" in sys.argv
    out = kos(yamali=yamali)
    print("\n".join(out["adimlar"]))
    print("\n=== HAT SONUCU (JSON) ===")
    print(json.dumps(out, ensure_ascii=False, indent=2))
