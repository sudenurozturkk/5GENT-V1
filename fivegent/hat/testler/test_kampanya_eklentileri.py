#!/usr/bin/env python3
"""25 Kasım 2026 kampanyasında hatta eklenen bileşenlerin testleri:
  - siniflandirici: assert sarmalayıcısı atlanır, kesin assert konumu okunur
  - varyant_tara (v3): gerçek desen yakalanır; else-dalı, yorum ve
    serbest bırakmayan "remove" fonksiyonu yanlış alarm üretmez
  - hata enjeksiyonu triyajı: aynı kök nedene giden çökmeler tekilleşir
"""
import json, os, subprocess, sys, tempfile

HAT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, HAT)
import siniflandirici  # noqa: E402

GECEN = KALAN = 0


def kontrol(ad, kosul):
    global GECEN, KALAN
    if kosul:
        GECEN += 1; print(f"  ok  {ad}")
    else:
        KALAN += 1; print(f"  XX  {ad}")


# 1) assert-abort: suçlu çerçeve sarmalayıcı değil, gerçek yer
ASSERT_LOG = """11/25 15:27:50.683: [sbi] FATAL: build_json: Assertion `item' failed. (../lib/sbi/message.c:1524)
==19557== ERROR: libFuzzer: deadly signal
    #7 0x7f9f7e04527d in raise signal/../sysdeps/posix/raise.c:26:13
    #8 0x7f9f7e0288fe in abort stdlib/abort.c:79:7
    #9 0x7f9f8021d5cc in ogs_abort /x/open5gs/lib/core/ogs-abort.c:47:5
    #10 0x7f342cb28a72 in build_json /x/open5gs/lib/sbi/message.c
SUMMARY: libFuzzer: deadly signal
"""
s = siniflandirici.siniflandir(ASSERT_LOG)
kontrol("assert kategorisi", s["kategori"] == "iddia-abort")
kontrol("suclu_cerceve = build_json (ogs_abort atlandı)", s["suclu_cerceve"] == "build_json")
kontrol("kesin konum message.c:1524", (s["kaynak_konum"] or "").endswith("lib/sbi/message.c:1524"))
kontrol("iddia_kosulu okundu", s.get("iddia_kosulu") == "item")

# 2) varyant tarayıcı
KOD = r"""
static void gercek(struct sk *sock) {
    if (sock->fd < 0) {
        ogs_sock_destroy(sock);
        ogs_error("failed %d", sock->family);
        return;
    }
}
static void dal(struct sk *sock) {
    if (a) {
        ogs_sock_destroy(sock);
    } else {
        use(sock->family);
    }
}
static void yorum(struct sk *sock) {
    ogs_sock_destroy(sock);
    /* sock is invalid now */
}
void kayit_remove(struct kt *k)
{
    ogs_list_remove(&liste, &k->lnode);
}
static void bosaltmayan(struct kt *k) {
    kayit_remove(k);
    k->sayac++;
}
void ogs_sock_destroy(struct sk *sock)
{
    ogs_free(sock);
}
"""
with tempfile.TemporaryDirectory() as d:
    os.makedirs(os.path.join(d, "lib"))
    open(os.path.join(d, "lib", "ornek.c"), "w").write(KOD)
    cikti = subprocess.run([sys.executable,
        os.path.join(HAT, "hedefler", "open5gs_varyant", "varyant_tara.py"), d, "8"],
        capture_output=True, text=True).stdout
    adaylar = json.loads(cikti)
    fonks = {a["kullanim"] for a in adaylar}
    kontrol("gerçek destroy->kullanım yakalandı", any("sock->family" in f and "ogs_error" in f for f in fonks))
    kontrol("else dalı yanlış alarm değil", not any(f.startswith("use(") for f in fonks))
    kontrol("serbest bırakmayan remove elendi", not any("k->sayac" in f for f in fonks))
    kontrol("toplam 1 aday", len(adaylar) == 1)

# 3) triyaj tekilleştirme
UAF = """==1==ERROR: AddressSanitizer: heap-use-after-free on address 0x1 at pc 0x2
READ of size 4 at 0x1 thread T0
    #0 0x5 in ogs_sock_socket /x/open5gs/lib/core/ogs-socket.c:92:9
    #1 0x6 in ogs_sock_bind /x/open5gs/lib/core/ogs-socket.c:120:5
SUMMARY: AddressSanitizer: heap-use-after-free /x/open5gs/lib/core/ogs-socket.c:92:9 in ogs_sock_socket
"""
with tempfile.TemporaryDirectory() as d:
    ozet = []
    for i, nf in enumerate(("amf", "udm", "pcf")):
        p = os.path.join(d, f"{nf}.log"); open(p, "w").write(UAF)
        ozet.append({"nf": nf, "fonksiyon": "socket", "n": i + 1, "sinif": "ASAN:heap-use-after-free", "kod": 1, "log": p})
    ozet.append({"nf": "nssf", "fonksiyon": "bind", "n": 1, "sinif": "CALISIYOR", "kod": 124, "log": ""})
    json.dump(ozet, open(os.path.join(d, "ozet.json"), "w"))
    subprocess.run([sys.executable, os.path.join(HAT, "hedefler", "open5gs_hata_enjeksiyonu", "triyaj.py"), d],
                   capture_output=True, text=True)
    t = json.load(open(os.path.join(d, "triyaj.json")))
    kontrol("3 ham çökme", t["ham_cokme_sayisi"] == 3)
    kontrol("1 tekil bulgu", t["tekil_bulgu_sayisi"] == 1)
    kontrol("tekil bulgunun 3 tetikleyicisi", len(t["bulgular"][0]["tetikleyiciler"]) == 3)

print(f"==> GECEN: {GECEN}  KALAN: {KALAN}")
sys.exit(1 if KALAN else 0)
