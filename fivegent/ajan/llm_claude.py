"""Anthropic Messages API istemcisi (resmî `anthropic` SDK'sı). `llm.LLM` ile aynı arayüz: sohbet(), kullanim, model.

Neden ayrı sınıf: EVREN OpenAI uyumlu /chat/completions konuşuyor; Messages API'nin biçimi farklı (system ayrı alan,
tool_use / tool_result blokları). Çeviri bu sınıfın içinde kalır, çağıran kod değişmez.

Kurallar (CLAUDE.md, docs/plan/2026-12-15-claude-saglayici.md):
- Anahtar yalnız ortamdan (FIVEGENT_CLAUDE_ANAHTAR); hiçbir kayda, hata iletisine ya da çıktıya yazılmaz.
- Ana makine FIVEGENT_MODEL_IZINLI_UCLAR listesinde değilse çağrı yapılmaz (model_uc.uc_dogrula).
- Her çağrı için içeriksiz denetim kaydı (model_uc.denetim_yaz) yazılır.
- Dolar bütçesi (ClaudeButce) dolunca çağrı yapılmaz; ModelHatasi yükselir, YedekliLLM zinciri EVREN'e geçer.
- Henüz bildirilmemiş bulguların ayrıntısı gönderilmez: docs/guvenlik altındaki metinleri taşıyan istem reddedilir.
- Model, isteği güvenlik sınıflandırıcısıyla reddederse (stop_reason "refusal") bu ModelHatasi olur; zincir EVREN'e geçer.

Düşünme blokları geri gönderilmez: orkestratör geçmişi sıkıştırıyor (geçmiş düzenleniyor), düzenlenmiş geçmişte eski düşünme
bloğu doğrulamadan geçmeyebilir. Geçmişte yalnız metin ve araç çağrıları taşınır.
"""
import json
import os
import re
import sys as _sys
import time

_sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "guvenlik"))
import model_uc  # noqa: E402

try:
    from .llm import ModelHatasi
except ImportError:                                  # betik olarak içe aktarıldığında
    from llm import ModelHatasi  # type: ignore

UC = "https://api.anthropic.com"
ONEK = "claude:"
# 1M token başına dolar (girdi, çıktı); Anthropic fiyat tablosu, 15 Aralık 2026. Önbellek yazımı girdinin 1,25 katı,
# okuması 0,05 katı sayılır.
FIYAT = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}
VARSAYILAN_MODEL = "claude-opus-5-5"
VARSAYILAN_TOPLAM_USD = 20.0
# Bildirilmemiş bulgu metinlerinin işaretleri: aday/bulgu dosyalarının başlığı ya da yolu istemde geçerse gönderilmez.
GIZLI_DESEN = re.compile(r"docs/guvenlik/|ADAYLAR-\d{4}|GİZLİ\. Bildirilmemiş|aday_[a-z0-9]+\.py")


def claude_mi(model):
    return isinstance(model, str) and model.startswith(ONEK)


def maliyet_usd(model, girdi, cikti, onbellek_yaz=0, onbellek_oku=0):
    g, c = FIYAT.get(model, FIYAT[VARSAYILAN_MODEL])
    return (girdi * g + cikti * c + onbellek_yaz * g * 1.25 + onbellek_oku * g * 0.05) / 1e6


class ClaudeButce:
    """Kalıcı dolar bütçesi (depo dışında, ~/.fivegent/claude_harcama.json). İki sınır: koşum başına ve toplam."""

    def __init__(self, toplam_usd=None, kosu_usd=None, yol=None):
        e = os.environ
        self.toplam = float(toplam_usd if toplam_usd is not None else e.get("FIVEGENT_CLAUDE_TOPLAM_USD", VARSAYILAN_TOPLAM_USD))
        self.kosu = float(kosu_usd if kosu_usd is not None else e.get("FIVEGENT_CLAUDE_KOSU_USD", 0) or 0)
        self.yol = yol or os.path.join(os.path.expanduser("~"), ".fivegent", "claude_harcama.json")
        self.kosu_harcanan = 0.0

    def _oku(self):
        try:
            with open(self.yol, encoding="utf-8") as f:
                return float(json.load(f).get("toplam_usd", 0.0))
        except (OSError, ValueError, AttributeError):
            return 0.0

    def harcanan(self):
        return self._oku()

    def izin_var(self):
        if self.toplam and self._oku() >= self.toplam:
            return False
        if self.kosu and self.kosu_harcanan >= self.kosu:
            return False
        return True

    def ekle(self, usd):
        self.kosu_harcanan += usd
        toplam = self._oku() + usd
        os.makedirs(os.path.dirname(self.yol) or ".", exist_ok=True)
        gecici = self.yol + ".tmp"
        fd = os.open(gecici, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"toplam_usd": round(toplam, 6), "guncelleme": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, f)
        os.replace(gecici, self.yol)


# ---------------------------------------------------------------------------- biçim çevirisi (ağsız, test edilir)
def araclari_cevir(araclar):
    """OpenAI 'tools' -> Messages API 'tools'."""
    out = []
    for a in araclar or []:
        f = a.get("function", a)
        out.append({"name": f["name"], "description": f.get("description", ""),
                    "input_schema": f.get("parameters") or {"type": "object", "properties": {}}})
    return out


def _metin(icerik):
    if isinstance(icerik, str):
        return icerik
    if isinstance(icerik, list):
        return "".join(p.get("text", "") for p in icerik if isinstance(p, dict))
    return "" if icerik is None else str(icerik)


def mesajlari_cevir(mesajlar):
    """OpenAI ileti listesi -> (system, messages). Ardışık tool iletileri tek user iletisinde tool_result olur."""
    sistem, out = [], []

    def ekle(rol, bloklar):
        if out and out[-1]["role"] == rol:
            out[-1]["content"].extend(bloklar)
        else:
            out.append({"role": rol, "content": list(bloklar)})

    for m in mesajlar:
        rol = m.get("role")
        if rol == "system":
            sistem.append(_metin(m.get("content")))
        elif rol == "user":
            t = _metin(m.get("content"))
            if t:
                ekle("user", [{"type": "text", "text": t}])
        elif rol == "assistant":
            bloklar = []
            t = _metin(m.get("content"))
            if t:
                bloklar.append({"type": "text", "text": t})
            for c in m.get("tool_calls") or []:
                fn = c.get("function", {})
                try:
                    girdi = json.loads(fn.get("arguments") or "{}")
                except json.JSONDecodeError:
                    girdi = {"_ham": fn.get("arguments")}
                bloklar.append({"type": "tool_use", "id": c["id"], "name": fn.get("name", ""),
                                "input": girdi if isinstance(girdi, dict) else {"deger": girdi}})
            if bloklar:
                ekle("assistant", bloklar)
        elif rol == "tool":
            ekle("user", [{"type": "tool_result", "tool_use_id": m.get("tool_call_id", ""),
                           "content": _metin(m.get("content")) or "(boş)"}])
    if not out or out[0]["role"] != "user":
        out.insert(0, {"role": "user", "content": [{"type": "text", "text": "Başla."}]})
    return "\n\n".join(s for s in sistem if s), out


def yaniti_cevir(icerik_bloklari):
    """Messages API içerik blokları -> OpenAI biçimli asistan iletisi."""
    metin, cagrilar, dusunce = [], [], []
    for b in icerik_bloklari:
        tur = b.get("type") if isinstance(b, dict) else getattr(b, "type", None)
        g = (lambda k: b.get(k)) if isinstance(b, dict) else (lambda k: getattr(b, k, None))
        if tur == "text":
            metin.append(g("text") or "")
        elif tur == "tool_use":
            cagrilar.append({"id": g("id"), "type": "function",
                             "function": {"name": g("name"), "arguments": json.dumps(g("input") or {}, ensure_ascii=False)}})
        elif tur == "thinking" and g("thinking"):
            dusunce.append(g("thinking"))
    ileti = {"role": "assistant", "content": "".join(metin)}
    if cagrilar:
        ileti["tool_calls"] = cagrilar
    if dusunce:
        ileti["_dusunce"] = "\n".join(dusunce)        # yalnız kayda gider, modele geri gönderilmez
    return ileti


def gizli_icerik_var(system, messages):
    metin = system + json.dumps(messages, ensure_ascii=False)
    return bool(GIZLI_DESEN.search(metin))


# ---------------------------------------------------------------------------- istemci
class ClaudeLLM:
    def __init__(self, model=None, anahtar=None, max_tokens=8192, zaman_asimi=240, deneme=2, effort=None,
                 butce_usd=None, istemci=None, **_):
        ad = model or VARSAYILAN_MODEL
        self.model_id = ad[len(ONEK):] if claude_mi(ad) else ad
        self.model = ONEK + self.model_id
        self._anahtar = anahtar or os.environ.get("FIVEGENT_CLAUDE_ANAHTAR", "")
        self.max_tokens = max_tokens
        self.zaman_asimi = zaman_asimi
        self.deneme = deneme
        self.effort = effort or os.environ.get("FIVEGENT_CLAUDE_EFFORT", "high")
        self.butce = butce_usd if isinstance(butce_usd, ClaudeButce) else ClaudeButce(toplam_usd=butce_usd)
        self.kullanim = {"istek": 0, "girdi": 0, "cikti": 0, "sure_sn": 0.0, "hata": 0, "usd": 0.0, "ret": 0}
        self._istemci = istemci                      # testlerde sahte istemci enjekte edilir
        if self._istemci is None and not self._anahtar:
            raise ModelHatasi("FIVEGENT_CLAUDE_ANAHTAR ortamda yok")

    def _sdk(self):
        if self._istemci is None:
            model_uc.uc_dogrula(UC)                  # izin listesi; değilse UcReddedildi
            import anthropic
            self._istemci = anthropic.Anthropic(api_key=self._anahtar, base_url=UC, timeout=self.zaman_asimi,
                                                  max_retries=self.deneme)
        return self._istemci

    def sohbet(self, mesajlar, araclar=None):
        if not self.butce.izin_var():
            raise ModelHatasi("Claude dolar bütçesi doldu (%.2f USD); EVREN zincirine geçiliyor" % self.butce.harcanan())
        system, messages = mesajlari_cevir(mesajlar)
        if gizli_icerik_var(system, messages):
            raise model_uc.UcReddedildi("istem bildirilmemiş bulgu metni içeriyor; harici modele gönderilmez")
        govde = {"model": self.model_id, "max_tokens": self.max_tokens, "messages": messages,
                 "output_config": {"effort": self.effort}}
        if system:
            govde["system"] = system
        if araclar:
            govde["tools"] = araclari_cevir(araclar)
            govde["tool_choice"] = {"type": "auto"}
        kayit = {"zaman": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "kaynak": "ajan.llm_claude",
                 "ana_makine": "api.anthropic.com", "model": self.model_id,
                 "istek_bayt": len(json.dumps(govde, ensure_ascii=False).encode("utf-8"))}
        t = time.time()
        try:
            y = self._sdk().messages.create(**govde)
        except model_uc.UcReddedildi:
            raise
        except Exception as e:                        # SDK kendi yeniden denemesini yaptı; anahtar iletiye girmez
            self.kullanim["hata"] += 1
            kayit.update(sonuc="hata:" + type(e).__name__)
            model_uc.denetim_yaz(kayit)
            raise ModelHatasi("Claude çağrısı başarısız: %s" % type(e).__name__)
        sure = time.time() - t
        u = y.usage
        g, c = getattr(u, "input_tokens", 0) or 0, getattr(u, "output_tokens", 0) or 0
        yaz, oku = getattr(u, "cache_creation_input_tokens", 0) or 0, getattr(u, "cache_read_input_tokens", 0) or 0
        usd = maliyet_usd(self.model_id, g, c, yaz, oku)
        self.butce.ekle(usd)
        self.kullanim.update(istek=self.kullanim["istek"] + 1, girdi=self.kullanim["girdi"] + g + yaz + oku,
                             cikti=self.kullanim["cikti"] + c, sure_sn=self.kullanim["sure_sn"] + sure,
                             usd=round(self.kullanim["usd"] + usd, 6))
        kayit.update(sonuc="tamam" if y.stop_reason != "refusal" else "ret", girdi_token=g, cikti_token=c,
                     onbellek_token=oku, usd=round(usd, 6), durma=y.stop_reason)
        if y.stop_reason == "refusal":
            self.kullanim["ret"] += 1
            kategori = getattr(getattr(y, "stop_details", None), "category", None)
            kayit["ret_kategori"] = kategori
            model_uc.denetim_yaz(kayit)
            raise ModelHatasi("Claude isteği reddetti (kategori: %s); EVREN zincirine geçiliyor" % kategori)
        model_uc.denetim_yaz(kayit)
        return yaniti_cevir(y.content)
