"""Model sağlayıcı kapısı (model_uc) testleri. Ağ: yalnız 127.0.0.1 üzerinde bu testin başlattığı sunucu."""
import http.server
import json
import os
import stat
import sys
import tempfile
import threading
import time

BURASI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BURASI)
sys.path.insert(0, os.path.join(BURASI, "..", ".."))
import model_uc  # noqa: E402

_g = _k = 0
GIZLI_ISTEM = "GIZLI-ISTEM-METNI-7f3a"
ANAHTAR = "test-anahtari-9c1d2e3f4a5b"
YONLENDIRME_HEDEFINE_GELEN = []


def ONAY(kosul, ad):
    global _g, _k
    if kosul:
        _g += 1
        print("  [GECTI] " + ad)
    else:
        _k += 1
        print("  [KALDI] " + ad)


def reddedilir(uc, env=None):
    try:
        model_uc.uc_dogrula(uc, env)
        return False
    except model_uc.UcReddedildi:
        return True


class Isleyici(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _yanit(self, kod, govde, baslik=None):
        self.send_response(kod)
        for k, v in (baslik or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(govde)))
        self.end_headers()
        self.wfile.write(govde)

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", "0")))
        if self.path == "/tamam":
            d = {"choices": [{"message": {"content": "merhaba"}}], "usage": {"prompt_tokens": 5, "completion_tokens": 2}}
            self._yanit(200, json.dumps(d).encode())
        elif self.path == "/kredili":
            d = {"choices": [{"message": {"content": "x"}}], "usage": {"prompt_tokens": 7, "completion_tokens": 3,
                 "evren": {"credits_charged_cr": "0.0012", "credits_remaining_cr": "99.5", "routed_model": "m-v2"}}}
            self._yanit(200, json.dumps(d).encode())
        elif self.path == "/arac":
            d = {"choices": [{"message": {"content": None, "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "oku", "arguments": "{}"}}]}}]}
            self._yanit(200, json.dumps(d).encode())
        elif self.path == "/yonlendir":
            self._yanit(302, b"", {"Location": "http://127.0.0.1:%d/hedef" % self.server.server_port})
        elif self.path == "/hedef":
            YONLENDIRME_HEDEFINE_GELEN.append(self.headers.get("Authorization"))
            self._yanit(200, b'{"choices":[{"message":{"content":"x"}}]}')
        elif self.path == "/buyuk":
            self._yanit(200, b"{" + b" " * 5000 + b"}")
        elif self.path == "/sema-disi":
            self._yanit(200, b'{"sonuc": "beklenmeyen"}')
        elif self.path == "/json-degil":
            self._yanit(200, b"<html>hata</html>")
        else:
            self._yanit(404, b"{}")


def main():
    print("\n[M1] uç nokta politikası")
    ONAY(model_uc.uc_dogrula("https://model-api.example/v1/chat/completions"), "https kabul")
    ONAY(model_uc.uc_dogrula("http://127.0.0.1:8080/v1/chat/completions"), "yerel http kabul (127.0.0.1)")
    ONAY(model_uc.uc_dogrula("http://localhost:8080/v1"), "yerel http kabul (localhost)")
    ONAY(reddedilir("http://model-api.example/v1"), "uzak şifresiz http reddedildi")
    for uc in ("file:///etc/passwd", "ftp://x/y", "/etc/passwd", "", "gopher://h/", "https://"):
        ONAY(reddedilir(uc), "reddedildi: %r" % uc)
    ONAY(reddedilir("https://kullanici:parola@model-api.example/v1"), "adreste kullanıcı/parola reddedildi")
    env = {"FIVEGENT_MODEL_IZINLI_UCLAR": "model-api.example, 127.0.0.1"}
    ONAY(not reddedilir("https://model-api.example/v1", env), "izinli listedeki ana makine kabul")
    ONAY(reddedilir("https://baska.example/v1", env), "izinli liste dışı ana makine reddedildi")
    ONAY(reddedilir("https://model-api.example.saldirgan.example/v1", env), "son ek benzerliği izin vermez")

    env = {"CATLAK_MODEL_UC": "https://a.example/v1", "FIVEGENT_MODEL_AD": "yeni"}
    env["CATLAK_MODEL_AD"] = "eski"
    model_uc.eski_adlari_esle(env)
    ONAY(env.get("FIVEGENT_MODEL_UC") == "https://a.example/v1", "eski ad (CATLAK_MODEL_*) yeni ada eşlendi")
    ONAY(env["FIVEGENT_MODEL_AD"] == "yeni", "yeni ad ayarlıysa eski ad onu ezmez")

    print("\n[M2] yanıt şeması")
    for veri, ad in ((["x"], "liste"), ({"choices": []}, "boş choices"), ({"choices": [{"message": "x"}]}, "message metin"),
                     ({"choices": [{"message": {"content": 5}}]}, "content sayı"),
                     ({"choices": [{"message": {"tool_calls": [{"function": {}}]}}]}, "araç çağrısı adsız"),
                     ({"choices": [{"message": {"tool_calls": [{"id": "a", "function": {"name": "f", "arguments": {}}}]}}]},
                      "arguments metin değil"),
                     ({"x": 1}, "tanınmayan şekil")):
        try:
            model_uc.yanit_semasi(veri)
            ONAY(False, "geçersiz yanıt reddedildi: " + ad)
        except model_uc.YanitGecersiz:
            ONAY(True, "geçersiz yanıt reddedildi: " + ad)
    ONAY(model_uc.yanit_semasi({"content": [{"type": "text", "text": "x"}]}), "content[] şekli kabul")

    with tempfile.TemporaryDirectory() as d:
        kayit = os.path.join(d, "denetim.jsonl")
        os.environ["FIVEGENT_DENETIM_KAYDI"] = kayit
        os.environ.pop("FIVEGENT_MODEL_IZINLI_UCLAR", None)
        sunucu = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Isleyici)
        threading.Thread(target=sunucu.serve_forever, daemon=True).start()
        taban = "http://127.0.0.1:%d" % sunucu.server_port
        govde = {"model": "m", "messages": [{"role": "user", "content": GIZLI_ISTEM}]}

        print("\n[M3] çağrılar (yerel sunucu)")
        r = model_uc.post_json(taban + "/tamam", govde, ANAHTAR, 5, "m", "test")
        ONAY(r["choices"][0]["message"]["content"] == "merhaba", "geçerli yanıt döndü")
        model_uc.post_json(taban + "/kredili", govde, ANAHTAR, 5, "m", "test-kredi")
        r = model_uc.post_json(taban + "/arac", govde, ANAHTAR, 5, "m", "test")
        ONAY(r["choices"][0]["message"]["tool_calls"][0]["function"]["name"] == "oku", "araç çağrılı yanıt döndü")
        try:
            model_uc.post_json(taban + "/yonlendir", govde, ANAHTAR, 5, "m", "test")
            ONAY(False, "yönlendirme izlenmedi")
        except Exception as x:
            ONAY("302" in str(x) or getattr(x, "code", None) == 302, "yönlendirme izlenmedi (302 hata oldu)")
        ONAY(YONLENDIRME_HEDEFINE_GELEN == [], "anahtar yönlendirme hedefine gitmedi")
        eski = model_uc.YANIT_SINIRI
        model_uc.YANIT_SINIRI = 1000
        try:
            model_uc.post_json(taban + "/buyuk", govde, ANAHTAR, 5, "m", "test")
            ONAY(False, "sınırı aşan yanıt reddedildi")
        except model_uc.YanitGecersiz:
            ONAY(True, "sınırı aşan yanıt reddedildi")
        model_uc.YANIT_SINIRI = eski
        for yol in ("/sema-disi", "/json-degil"):
            try:
                model_uc.post_json(taban + yol, govde, ANAHTAR, 5, "m", "test")
                ONAY(False, "şema dışı yanıt reddedildi (%s)" % yol)
            except model_uc.YanitGecersiz:
                ONAY(True, "şema dışı yanıt reddedildi (%s)" % yol)
        os.environ["FIVEGENT_MODEL_IZINLI_UCLAR"] = "model-api.example"
        try:
            model_uc.post_json(taban + "/tamam", govde, ANAHTAR, 5, "m", "test")
            ONAY(False, "izinli liste dışına istek atılmadı")
        except model_uc.UcReddedildi:
            ONAY(True, "izinli liste dışına istek atılmadı")
        os.environ.pop("FIVEGENT_MODEL_IZINLI_UCLAR")

        print("\n[M4] ajan istemcisi (LLM) kapıdan geçer")
        from fivegent.ajan.llm import LLM, ModelHatasi
        llm = LLM(uc=taban + "/tamam", anahtar=ANAHTAR, model="m", deneme=1)
        ONAY(llm.sohbet([{"role": "user", "content": GIZLI_ISTEM}])["content"] == "merhaba", "LLM yerel uçtan yanıt aldı")
        ONAY(llm.kullanim["girdi"] == 5 and llm.kullanim["cikti"] == 2, "token sayıları işlendi")
        bas = time.time()
        try:
            LLM(uc="http://model-api.example/v1", anahtar=ANAHTAR, model="m").sohbet([{"role": "user", "content": "x"}])
            ONAY(False, "LLM uzak http'ye istek atmadı")
        except (model_uc.UcReddedildi, ModelHatasi):
            ONAY(time.time() - bas < 2, "LLM uzak http'ye istek atmadı, yeniden denemeden reddetti")

        print("\n[M5] denetim kaydı")
        satirlar = [json.loads(s) for s in open(kayit, encoding="utf-8")]
        ham = open(kayit, encoding="utf-8").read()
        ONAY(len(satirlar) >= 7, "her çağrı kayda geçti (%d satır)" % len(satirlar))
        ONAY(GIZLI_ISTEM not in ham and ANAHTAR not in ham, "kayıtta istem metni ve anahtar yok")
        ONAY(all(len(s.get("istek_sha256", "")) == 64 for s in satirlar), "her satırda istek özeti var")
        ONAY({s["sonuc"] for s in satirlar} >= {"tamam", "http-302", "hata"}, "başarı, http hatası ve diğer hatalar ayrı")
        ONAY(any(s.get("kaynak") == "ajan.llm" for s in satirlar), "çağıran bileşen kayıtta")
        kr = [s for s in satirlar if s.get("kaynak") == "test-kredi"]
        ONAY(len(kr) == 1 and kr[0].get("kredi_harcanan") == "0.0012" and kr[0].get("kredi_kalan") == "99.5"
             and kr[0].get("yonlendirilen_model") == "m-v2", "sağlayıcı kredi muhasebesi kayda geçti")
        import subprocess
        ozet = subprocess.run([sys.executable, os.path.join(BURASI, "..", "..", "scripts", "model_kullanim.py"), kayit],
                              capture_output=True, text=True).stdout
        ONAY("| m |" in ozet and "0.0012" in ozet and "99.5" in ozet, "kullanım özeti model ve kredi gösteriyor")
        ONAY(stat.S_IMODE(os.stat(kayit).st_mode) == 0o600, "kayıt dosyası yalnız sahibine açık (0600)")
        sunucu.shutdown()
        os.environ.pop("FIVEGENT_DENETIM_KAYDI")

    print("\n==== SONUÇ: %d geçti, %d kaldı ====" % (_g, _k))
    return 0 if _k == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
