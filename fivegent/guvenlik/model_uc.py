"""Model sağlayıcı çağrıları için tek kapı (8 Aralık 2026).

Neden: model sağlayıcı katmanı HTTP tabanlı ve esnek; uç nokta ortam değişkeninden gelir. Bu modül, sağlayıcıya giden her
çağrının aynı denetimlerden geçmesini sağlar:
  1. Uç nokta politikası: yalnız https (şifresiz http yalnız yerel 127.0.0.0/8 ve localhost için). FIVEGENT_MODEL_IZINLI_UCLAR
     (virgülle ana makine adları) ayarlıysa yalnız o ana makinelere gidilir.
  2. Yönlendirme yasağı: 3xx yanıtı izlenmez (anahtar başka bir ana makineye taşınmasın).
  3. TLS: Python'ın varsayılan doğrulayan bağlamı; doğrulama kapatılamaz. (Sertifika sabitleme YOK; açık iş.)
  4. Yanıt sınırı ve şeması: en çok YANIT_SINIRI bayt okunur; JSON nesnesi ve bilinen sohbet şekillerinden biri olmalı.
  5. Denetim kaydı: her çağrı için bir JSON satırı (zaman, ana makine, model, istek/yanıt SHA-256, boyutlar, süre, sonuç,
     token sayıları). İstem ve yanıt METNİ ve anahtar yazılmaz; hata iletileri maskelenir.
     Yol: FIVEGENT_DENETIM_KAYDI (varsayılan ~/.fivegent/model-denetim.jsonl); "kapali" ile kapatılır.
"""
import hashlib
import ipaddress
import json
import os
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

import yalitim

YANIT_SINIRI = 8 * 1024 * 1024
IZIN_DEGISKENI = "FIVEGENT_MODEL_IZINLI_UCLAR"


def eski_adlari_esle(env=None):
    """Projenin eski adıyla (ÇATLAK) tanımlanmış CATLAK_MODEL_* ayarlarını FIVEGENT_MODEL_* olarak da görünür kılar
    (yeni ad ayarlıysa ona dokunmaz)."""
    env = os.environ if env is None else env
    for k in list(env):
        if k.startswith("CATLAK_MODEL_"):
            env.setdefault("FIVEGENT_MODEL_" + k[len("CATLAK_MODEL_"):], env[k])


eski_adlari_esle()


class UcReddedildi(ValueError):
    pass


class YanitGecersiz(ValueError):
    pass


def _yerel_mi(ana):
    if ana in ("localhost",):
        return True
    try:
        return ipaddress.ip_address(ana).is_loopback
    except ValueError:
        return False


def izinli_ana_makineler(env=None):
    v = (env if env is not None else os.environ).get(IZIN_DEGISKENI, "")
    return {x.strip().lower() for x in v.split(",") if x.strip()}


def uc_dogrula(uc, env=None):
    """Uç noktayı politikaya göre denetler; uygunsa aynen döndürür, değilse UcReddedildi (ValueError) fırlatır."""
    u = urlparse(uc or "")
    if u.scheme not in ("http", "https") or not u.netloc or not u.hostname:
        raise UcReddedildi("model uç noktası http(s) olmalı: %r" % (uc or "")[:60])
    ana = u.hostname.lower()
    if u.scheme == "http" and not _yerel_mi(ana):
        raise UcReddedildi("şifresiz http yalnız yerel uç noktada (127.0.0.1/localhost) kullanılabilir: %s" % ana)
    if u.username or u.password:
        raise UcReddedildi("uç nokta adresinde kullanıcı adı/parola olamaz; anahtar FIVEGENT_MODEL_ANAHTAR ile verilir")
    izinli = izinli_ana_makineler(env)
    if izinli and ana not in izinli:
        raise UcReddedildi("ana makine izinli listede değil (%s): %s" % (IZIN_DEGISKENI, ana))
    return uc


class _YonlendirmeYok(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "yönlendirme izlenmez (anahtar korunur)", headers, fp)


ACICI = urllib.request.build_opener(_YonlendirmeYok())


def yanit_semasi(veri):
    """Bilinen sohbet yanıt şekillerinden biri mi? (OpenAI uyumlu choices[] ya da Anthropic tarzı content[])"""
    if not isinstance(veri, dict):
        raise YanitGecersiz("yanıt JSON nesnesi değil")
    if "choices" in veri:
        c = veri["choices"]
        if not isinstance(c, list) or not c or not isinstance(c[0], dict) or not isinstance(c[0].get("message"), dict):
            raise YanitGecersiz("choices[0].message yok")
        m = c[0]["message"]
        if m.get("content") is not None and not isinstance(m["content"], str):
            raise YanitGecersiz("message.content metin değil")
        tc = m.get("tool_calls")
        if tc is not None:
            if not isinstance(tc, list):
                raise YanitGecersiz("tool_calls liste değil")
            for x in tc:
                f = x.get("function") if isinstance(x, dict) else None
                if not isinstance(f, dict) or not isinstance(f.get("name"), str) or not isinstance(x.get("id"), str):
                    raise YanitGecersiz("tool_calls öğesi geçersiz")
                if f.get("arguments") is not None and not isinstance(f["arguments"], str):
                    raise YanitGecersiz("tool_calls.arguments metin değil")
        return veri
    if "content" in veri:
        if not isinstance(veri["content"], list):
            raise YanitGecersiz("content liste değil")
        return veri
    raise YanitGecersiz("tanınan sohbet yanıtı şekli yok (choices ya da content)")


def _kayit_yolu():
    v = os.environ.get("FIVEGENT_DENETIM_KAYDI", "")
    if v.lower() == "kapali":
        return None
    return v or os.path.join(os.path.expanduser("~"), ".fivegent", "model-denetim.jsonl")


def denetim_yaz(kayit):
    yol = _kayit_yolu()
    if not yol:
        return
    try:
        os.makedirs(os.path.dirname(yol) or ".", exist_ok=True)
        fd = os.open(yol, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(json.dumps(kayit, ensure_ascii=False) + "\n")
    except OSError:
        pass  # kayıt yazılamaması çağrıyı durdurmaz; ama sessizce başarı da sayılmaz (sonuç alanı çağrıda döner)


def _ozet(b):
    return hashlib.sha256(b).hexdigest()


def post_json(uc, govde, anahtar="", zaman_asimi=180, model="", kaynak=""):
    """Politikaya uygun POST; doğrulanmış yanıt sözlüğünü döndürür.
    Hatalar: UcReddedildi, YanitGecersiz, urllib.error.HTTPError, urllib.error.URLError, TimeoutError."""
    uc = uc_dogrula(uc)
    veri = json.dumps(govde).encode("utf-8")
    istek = urllib.request.Request(uc, data=veri, method="POST")
    istek.add_header("Content-Type", "application/json")
    if anahtar:
        istek.add_header("Authorization", "Bearer " + anahtar)
    kayit = {"zaman": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "kaynak": kaynak,
             "ana_makine": urlparse(uc).hostname, "model": model or govde.get("model", ""),
             "istek_sha256": _ozet(veri), "istek_bayt": len(veri)}
    bas = time.time()
    try:
        with ACICI.open(istek, timeout=zaman_asimi) as y:
            ham = y.read(YANIT_SINIRI + 1)
        if len(ham) > YANIT_SINIRI:
            raise YanitGecersiz("yanıt %d baytı aşıyor" % YANIT_SINIRI)
        kayit.update(yanit_sha256=_ozet(ham), yanit_bayt=len(ham))
        try:
            d = json.loads(ham.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as x:
            raise YanitGecersiz("yanıt JSON değil: %s" % type(x).__name__)
        yanit_semasi(d)
        u = d.get("usage") or {}
        kayit.update(sonuc="tamam", girdi_token=u.get("prompt_tokens", u.get("input_tokens")),
                     cikti_token=u.get("completion_tokens", u.get("output_tokens")),
                     dusunme_token=(u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                     onbellek_token=(u.get("prompt_tokens_details") or {}).get("cached_tokens"))
        saglayici = u.get("evren") if isinstance(u.get("evren"), dict) else {}
        if saglayici:  # EVREN kredi muhasebesi (CR)
            kayit.update(kredi_harcanan=saglayici.get("credits_charged_cr"), kredi_kalan=saglayici.get("credits_remaining_cr"),
                         yonlendirilen_model=saglayici.get("routed_model"))
        return d
    except urllib.error.HTTPError as x:
        kayit.update(sonuc="http-%d" % x.code)
        raise
    except Exception as x:
        ileti = yalitim.maskele("%s: %s" % (type(x).__name__, str(x)[:160]))
        kayit.update(sonuc="hata", hata=ileti.replace(anahtar, "[GİZLİ]") if anahtar else ileti)
        raise
    finally:
        kayit["sure_sn"] = round(time.time() - bas, 3)
        denetim_yaz(kayit)
