#!/usr/bin/env python3
"""
siniflandir_dogrula.py — bir libFuzzer/ASan çıktısını (dosya ya da stdin) alıp
5GENT hattının [4] sınıflandırıcı ve [5] doğrulayıcı bileşenlerinden geçirir.

Open5GS'in gerçek in-tree koşum takımları (tests/fuzzing/) için işaretler:
  - HEDEF  = gerçek Open5GS ayrıştırıcı kodu (ogs_pfcp_/ogs_nas_/ogs_gtp_/
             ogs_tlv_, lib/pfcp, lib/nas, lib/gtp, lib/core/ogs-tlv...).
  - HARNESS= koşum takımı dosyası (…-fuzz.c, LLVMFuzzerTestOneInput).
Böylece [5], suçlu çerçevenin gerçek ayrıştırıcıda mı yoksa harness'te mi
olduğuna göre "gerçek-aday" / "olası-yanlış-alarm" ayrımını yapar.

Çıktı temizse (ASan imzası yok) "cokme-yok" döner — "bulamadık ≠ yok":
belirli bir sürüm/bütçede çökme görülmemesi, açık YOKTUR demek değildir.
"""
import sys, os, json

# 5GENT hat bileşenlerini bul (bu dosya hedefler/open5gs_fuzz/ içinde).
_HAT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, _HAT)
import siniflandirici          # noqa: E402
import dogrulayici             # noqa: E402

# Gerçek Open5GS ayrıştırıcı kodunu tanıyan parçalar (suçlu çerçeve burada ise
# gerçek-aday lehine). Hem fonksiyon adı hem kaynak yolu desenleri.
HEDEF_ISARETLERI = [
    "ogs_pfcp_", "ogs_nas_", "ogs_gtp", "ogs_tlv_", "tlv_get_element",
    "lib/pfcp", "lib/nas", "lib/gtp", "lib/core/ogs-tlv", "message.c",
    # 26 Kasım: model-harness taramasında fqdn/pco/uuid/ip ayrıştırıcıları "hedefte değil"
    # görünüyordu; kütüphane kaynak yolu ve ayrıştırıcı ad önekleri eklendi.
    "ogs_fqdn_", "ogs_pco_", "ogs_uuid_", "ogs_ipv4_", "ogs_ipv6", "ogs_plmn_",
    "ogs_amf_id_", "ogs_base64", "ogs_uint64_", "ogs_pdu_session_id_", "ogs_extract_",
    "lib/proto/", "lib/core/", "lib/crypt/", "lib/app/",
]
HARNESS_ISARETLERI = ["-fuzz.c", "_fuzz.c", "LLVMFuzzerTestOneInput"]


def calistir(text: str, minimize_edildi: bool = False) -> dict:
    bulgu = siniflandirici.siniflandir(text)
    karar = dogrulayici.dogrula(
        bulgu,
        hedef_isaretleri=HEDEF_ISARETLERI,
        harness_isaretleri=HARNESS_ISARETLERI,
        minimize_edildi=minimize_edildi,
    )
    return {"bulgu": bulgu, "dogrulama": karar}


def _main():
    text = open(sys.argv[1]).read() if len(sys.argv) > 1 else sys.stdin.read()
    r = calistir(text)
    print(json.dumps(r, ensure_ascii=False, indent=2))
    b, d = r["bulgu"], r["dogrulama"]
    if not b["cokme_var"]:
        print("\n[4] ASan imzası yok → temiz çıktı. "
              "[5] etiket: %s. (bulamadık ≠ yok)" % d["etiket"])
        sys.exit(2)
    print("\n[4] %s (%s, %s bayt) @ %s  dedup=%s  triaj=%s" % (
        b["hata_sinifi"], b["erisim"], b["eri_boyut_bayt"],
        b["kaynak_konum"], b["stack_hash"], b["somurulebilirlik_sezgisi"]))
    print("[5] etiket=%s guven=%s" % (d["etiket"], d["guven"]))
    for g in d["gerekceler"]:
        print("    - " + g)
    sys.exit(0)


if __name__ == "__main__":
    _main()
