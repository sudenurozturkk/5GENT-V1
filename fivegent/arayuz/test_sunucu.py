#!/usr/bin/env python3
"""5GENT arayüz sunucusu testleri: oturum, dosya beyaz listesi, CSRF başlığı, girdi doğrulama, koşum keşfi."""
import http.server
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sunucu  # noqa: E402

_g = _k = 0


def ONAY(k, ad):
    global _g, _k
    if k:
        _g += 1; print("  [GECTI]", ad)
    else:
        _k += 1; print("  [KALDI]", ad)


def istek(yol, govde=None, cerez=None, baslik=None):
    r = urllib.request.Request("http://127.0.0.1:%d%s" % (PORT, yol), data=json.dumps(govde).encode() if govde is not None else None,
                               method="POST" if govde is not None else "GET")
    r.add_header("Content-Type", "application/json")
    if cerez:
        r.add_header("Cookie", cerez)
    for k, v in (baslik or {}).items():
        r.add_header(k, v)

    class Yonlendirme(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    try:
        y = urllib.request.build_opener(Yonlendirme).open(r, timeout=10)
        return y.status, y.read().decode(), y.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(), e.headers


with tempfile.TemporaryDirectory() as kok:
    kos = os.path.join(kok, "op_deneme"); os.makedirs(os.path.join(kos, "harness")); os.makedirs(os.path.join(kos, "cokme"))
    open(os.path.join(kos, "pano.jsonl"), "w").write(json.dumps({"id": "P1", "tur": "senaryo", "yazar": "lider", "hedef": None, "icerik": {"baslik": "S"}}) + "\n")
    open(os.path.join(kos, "kayit.jsonl"), "w").write(json.dumps({"olay": "kosum_basla", "tur": "operasyon", "profil": "open5gs", "zaman": 1}) + "\n")
    open(os.path.join(kos, "operasyon.json"), "w").write(json.dumps({"bulgular": [{"islev": "f", "hipotez": {"aciklama": "x"}, "sonuc": "dogrulandi-yamalandi", "asamalar": []}]}))
    open(os.path.join(kos, "harness", "h01_abc.c"), "w").write("int LLVMFuzzerTestOneInput(){return 0;}")
    open(os.path.join(kos, "cokme", "crash-1"), "w").write("gizli")
    vk = os.path.join(kok, "varyant_deneme"); os.makedirs(vk)
    open(os.path.join(vk, "kayit.jsonl"), "w").write(json.dumps({"olay": "kosum_basla", "tur": "varyant", "profil": "open5gs-ubsan", "zaman": 0.2}) + "\n")
    open(os.path.join(vk, "varyant.json"), "w").write(json.dumps([{"yama": {"hash": "abc", "konu": "fix"}, "desen": "d", "elenen": [["g", "kendisi"]],
        "adaylar": [{"islev": "f2", "benzerlik": "b", "kanit": {"sonuc": "kanitlanamadi", "kapilar": []}}, {"islev": "f3"}]}]))
    ck = os.path.join(kok, "canli_deneme"); os.makedirs(ck)
    open(os.path.join(ck, "kayit.jsonl"), "w").write(json.dumps({"olay": "kosum_basla", "tur": "canli-lab", "zaman": 0.3}) + "\n")
    open(os.path.join(ck, "canli.json"), "w").write(json.dumps({"odaklar": {"sira": {"dizi": 2, "sure_sn": 5, "denemeler": [], "ozet": "x"}}, "denenen_dizi": 2,
        "bulgular": [{"dizi_id": "d1", "durum": "cokme", "sonuc": "dogrulandi-yamasiz", "odak": "sira", "sinif": "uzaktan-dos",
                      "siniflandirma": {"suclu_cerceve": "g", "kaynak_konum": "../lib/x.c:1", "cerceveler": ["g"]}, "asamalar": [], "dizi": []}]}))
    sunucu.DURUM = sunucu.Durum([kok], os.path.join(kok, "veri"))
    sunucu.DURUM.anahtar = "dogru-anahtar"
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), sunucu.Isleyici)
    PORT = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print("\n[A] oturum ve erişim")
    ONAY(istek("/api/kosumlar")[0] == 401, "oturumsuz API 401")
    ONAY(istek("/")[0] == 302, "oturumsuz sayfa girişe yönlenir")
    ONAY(istek("/api/giris", {"anahtar": "yanlis"})[0] == 403, "yanlış anahtar 403")
    k, _, h = istek("/api/giris", {"anahtar": "dogru-anahtar"})
    cerez = h.get("Set-Cookie", "").split(";")[0]
    ONAY(k == 200 and "HttpOnly" in h.get("Set-Cookie", "") and "SameSite=Strict" in h.get("Set-Cookie", ""), "doğru anahtar: HttpOnly+SameSite çerez")
    k, g, h = istek("/api/kosumlar", cerez=cerez)
    ks = json.loads(g)
    ONAY(k == 200 and ks and ks[0]["tur"] == "operasyon" and ks[0]["profil"] == "open5gs", "koşum keşfedildi, tür/profil kayıttan")
    ONAY(ks[0]["bulgu"].get("yamalandi") == 1, "bulgu sonucu sınıflandı")
    ONAY("default-src 'self'" in h.get("Content-Security-Policy", ""), "CSP başlığı var")
    kid = ks[0]["id"]
    print("\n[B] dosya beyaz listesi")
    ONAY(istek("/api/kosum/%s/dosya?yol=harness/h01_abc.c" % kid, cerez=cerez)[0] == 200, "harness okunur")
    for y in ("cokme/crash-1", "../../etc/passwd", "harness/../cokme/crash-1", "pano.jsonl"):
        ONAY(istek("/api/kosum/%s/dosya?yol=%s" % (kid, urllib.request.quote(y)), cerez=cerez)[0] == 403, "reddedildi: %s" % y)
    ONAY(istek("/api/kosum/0000000000", cerez=cerez)[0] == 404, "bilinmeyen koşum 404")
    print("\n[C] değişiklik istekleri")
    ONAY(istek("/api/kosum", {"tur": "ajan"}, cerez=cerez)[0] == 401, "X-5gent-Istek başlığı olmadan POST reddedildi")
    hb = {"X-5gent-Istek": "1"}
    k, g, _ = istek("/api/kosum", {"tur": "ajan", "profil": "../../etc/passwd", "islevler": "f"}, cerez=cerez, baslik=hb)
    ONAY(k == 400 and "profil" in g, "profil yol kaçışı reddedildi")
    k, g, _ = istek("/api/kosum", {"tur": "ajan", "profil": "open5gs.json", "islevler": "f; rm -rf /"}, cerez=cerez, baslik=hb)
    ONAY(k == 400, "geçersiz işlev listesi reddedildi")
    k, g, _ = istek("/api/kosum", {"tur": "operasyon", "profil": "open5gs.json", "kapsam": "x", "model_lider": "a b;c"}, cerez=cerez, baslik=hb)
    ONAY(k == 400 and "model" in g, "geçersiz model adı reddedildi")
    ONAY(istek("/api/kosum/%s/durdur" % kid, {}, cerez=cerez, baslik=hb)[0] == 400, "arayüz dışı koşum durdurulamaz")
    print("\n[C] varyant ve canlı lab koşumları")
    ks = {x["ad"]: x for x in json.loads(istek("/api/kosumlar", cerez=cerez)[1])}
    ONAY(ks["varyant_deneme"]["tur"] == "varyant" and ks["canli_deneme"]["tur"] == "canli-lab", "yeni koşum türleri tanındı")
    ONAY(ks["varyant_deneme"]["bulgu"] == {"kanitlanamadi": 1}, "varyant: yalnız kanıta giren aday bulgu sayılır")
    ONAY(ks["canli_deneme"]["bulgu"] == {"dogrulandi": 1}, "canlı lab bulgusu sınıflandı")
    k, g, _ = istek("/api/kosum/%s/varyant" % ks["varyant_deneme"]["id"], cerez=cerez)
    ONAY(k == 200 and json.loads(g)[0]["desen"] == "d", "varyant defteri uç noktası")
    k, g, _ = istek("/api/kosum/%s/canli" % ks["canli_deneme"]["id"], cerez=cerez)
    ONAY(k == 200 and json.loads(g)["denenen_dizi"] == 2, "canlı lab defteri uç noktası")
    k, g, _ = istek("/api/kosum", {"tur": "varyant", "since": "2025;rm", "profil": "open5gs.json"}, cerez=cerez, baslik=hb)
    ONAY(k == 400 and "since" in g, "varyant: geçersiz tarih reddedildi")
    k, g, _ = istek("/api/kosum", {"tur": "canli", "odak": "x;y", "profil": "open5gs.json"}, cerez=cerez, baslik=hb)
    ONAY(k == 400 and "odak" in g, "canlı lab: geçersiz odak reddedildi")
    ONAY(istek("/api/kiyas")[0] == 401, "kıyas tablosu oturumsuz okunamaz")
    k, g, _ = istek("/api/kiyas", cerez=cerez)
    t = json.loads(g)
    ONAY(k == 200 and (t.get("yok") or ("hucreler" in t and "ozet" in t)), "kıyas tablosu uç noktası")
    ONAY(all(x not in g for x in ('"sablon":', '"islem":', '"ham_hex"', '"dizi": [')), "kıyas tablosunda çökme dizisi (PoC) yok")
    srv.shutdown()
# ---- örnek operasyon verisi (Ekip akışı ekranı için): tutarlılık
import tempfile as _tf  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ornek_operasyon  # noqa: E402
with _tf.TemporaryDirectory() as _d:
    _o = ornek_operasyon.uret(_d)
    _pano = [json.loads(x) for x in open(os.path.join(_o, "pano.jsonl"))]
    _ids = {i["id"] for i in _pano}
    ONAY(all(i["hedef"] in _ids for i in _pano if i["hedef"]), "örnek pano: her tepki var olan bir mesaja işaret ediyor")
    _sec = [i for i in _pano if i["tur"] == "secim"][0]["icerik"]["secilenler"]
    _kan = {i["hedef"] for i in _pano if i["tur"] == "kanit"}
    ONAY(set(_sec) == _kan and all(next(i for i in _pano if i["id"] == p)["tur"] == "hipotez" for p in _sec),
         "örnek pano: lider yalnız hipotez seçti, her seçilene bir kanıt sonucu var")
    _op = json.load(open(os.path.join(_o, "operasyon.json")))
    ONAY({b["pano_id"] for b in _op["bulgular"]} == set(_sec), "örnek bulgular seçilen hipotezlerle eşleşiyor")
    ONAY("ornek" in json.load(open(os.path.join(_o, "arayuz_meta.json"))), "örnek veri arayüzde örnek diye işaretli")
print("\n==== SONUÇ: %d geçti, %d kaldı ====" % (_g, _k))
sys.exit(0 if _k == 0 else 1)
