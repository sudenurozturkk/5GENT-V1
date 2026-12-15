"""OpenAI uyumlu sohbet istemcisi (araç çağırma destekli). EVREN ile sınandı.

Anahtar yalnız istek başlığına konur; hiçbir kayda, hata iletisine ya da çıktıya yazılmaz.
"""
import os
import sys as _sys_u
_sys_u.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "guvenlik"))
import model_uc  # noqa: E402
import time
import urllib.error
import urllib.request


class ModelHatasi(Exception):
    pass


class LLM:
    def __init__(self, uc=None, anahtar=None, model=None, dusunme=False,
                 max_tokens=8192, zaman_asimi=240, deneme=5):
        self.uc = uc or os.environ.get("FIVEGENT_MODEL_UC", "")
        self._anahtar = anahtar or os.environ.get("FIVEGENT_MODEL_ANAHTAR", "")
        self.model = model or os.environ.get("FIVEGENT_MODEL_AD", "")
        self.dusunme = dusunme
        self.max_tokens = max_tokens
        self.zaman_asimi = zaman_asimi
        self.deneme = deneme
        self.kullanim = {"istek": 0, "girdi": 0, "cikti": 0, "sure_sn": 0.0, "hata": 0}
        if not self.uc or not self.model:
            raise ModelHatasi("FIVEGENT_MODEL_UC ve FIVEGENT_MODEL_AD gerekli")

    def _govde(self, mesajlar, araclar):
        g = {"model": self.model, "messages": mesajlar, "max_tokens": self.max_tokens}
        if "ssyz.org.tr" in self.uc:          # EVREN'e özgü: düşünme bütçesini kapat/aç
            g["thinking"] = bool(self.dusunme)
        if araclar:
            g["tools"] = araclar
            g["tool_choice"] = "auto"
        return g

    def sohbet(self, mesajlar, araclar=None):
        """Bir asistan iletisi döndürür: {"role","content","tool_calls"?}."""
        govde = self._govde(mesajlar, araclar)
        son_hata = None
        for i in range(self.deneme):
            t = time.time()
            try:
                d = model_uc.post_json(self.uc, govde, self._anahtar, self.zaman_asimi, self.model, "ajan.llm")
                self.kullanim["istek"] += 1
                self.kullanim["sure_sn"] += time.time() - t
                u = d.get("usage") or {}
                self.kullanim["girdi"] += u.get("prompt_tokens", 0)
                self.kullanim["cikti"] += u.get("completion_tokens", 0)
                m = d["choices"][0]["message"]
                ileti = {"role": "assistant", "content": m.get("content") or ""}
                akil = m.get("reasoning_content") or m.get("reasoning")
                if isinstance(akil, str) and akil.strip():
                    ileti["_dusunce"] = akil      # sağlayıcının düşünme metni: yalnız kayda gider, modele geri gönderilmez
                if m.get("tool_calls"):
                    ileti["tool_calls"] = [
                        {"id": c["id"], "type": "function",
                         "function": {"name": c["function"]["name"],
                                      "arguments": c["function"].get("arguments") or "{}"}}
                        for c in m["tool_calls"]]
                return ileti
            except model_uc.UcReddedildi:
                raise                                 # politika: yeniden deneme yok
            except urllib.error.HTTPError as e:
                self.kullanim["hata"] += 1
                son_hata = "HTTP %d" % e.code
                if e.code in (400, 401, 403, 404):   # kalıcı: yeniden deneme anlamsız
                    govde = e.read()[:300].decode("utf-8", "replace")
                    raise ModelHatasi("%s: %s" % (son_hata, govde))
            except Exception as e:                    # bağlantı kesintisi, zaman aşımı
                self.kullanim["hata"] += 1
                son_hata = type(e).__name__ + ": " + str(e)[:120]
            time.sleep(min(30, 3 * (i + 1)))
        raise ModelHatasi("model çağrısı %d denemede başarısız: %s" % (self.deneme, son_hata))


class Butce:
    """Koşum geneli token bütçesi (tüm roller ve modeller ortak). Sınıra yaklaşınca orkestratör
    rolleri toparlanmaya zorlar; aşılınca yeni rol başlatılmaz (ARTEX'teki görev bütçesine karşılık)."""
    def __init__(self, token_siniri=0, toparlanma_payi=0.1):
        self.sinir = int(token_siniri or 0)
        self.pay = toparlanma_payi
        self.harcanan = 0

    def ekle(self, girdi, cikti):
        self.harcanan += int(girdi or 0) + int(cikti or 0)

    def toparlanmali(self):
        return bool(self.sinir) and self.harcanan >= self.sinir * (1 - self.pay)

    def asildi(self):
        return bool(self.sinir) and self.harcanan >= self.sinir


def _istemci_olustur(model, **kw):
    """'claude:<model>' adı Messages API istemcisini (llm_claude.ClaudeLLM), diğerleri EVREN uyumlu LLM'i seçer."""
    if isinstance(model, str) and model.startswith("claude:"):
        try:
            from .llm_claude import ClaudeLLM
        except ImportError:
            from llm_claude import ClaudeLLM  # type: ignore
        return ClaudeLLM(model=model, **kw)
    return LLM(model=model, **kw)


class YedekliLLM:
    """Sıralı model listesi: birincil hata verirse sıradakine geçer (bağlantı kesintisi, kalıcı hata).
    Bir model art arda `esik` kez düşerse o koşum boyunca sona alınır."""
    def __init__(self, modeller, butce=None, esik=2, **kw):
        kw.setdefault("deneme", 2)            # yedek varken uzun bekleme yerine hızlı geçiş
        self.zincir = [_istemci_olustur(m, **kw) for m in modeller]
        self.butce = butce
        self.esik = esik
        self.dusus = {m.model: 0 for m in self.zincir}
        self.gecis = []                        # (birincil, yedek, neden) kayıtları

    @property
    def model(self):
        return self.zincir[0].model

    @property
    def kullanim(self):
        t = {"istek": 0, "girdi": 0, "cikti": 0, "sure_sn": 0.0, "hata": 0}
        for m in self.zincir:
            for k in t:
                t[k] += m.kullanim[k]
        t["yedege_gecis"] = len(self.gecis)
        return t

    TUR_SAYISI = 3            # zincirin tamamı düşerse beklemeli tam tur (EVREN kesintileri çoğunlukla geçici)
    TUR_BEKLEME = (20, 60)

    def sohbet(self, mesajlar, araclar=None):
        son = None
        for tur in range(self.TUR_SAYISI):
            try:
                return self._bir_tur(mesajlar, araclar)
            except ModelHatasi as e:
                son = e
                if tur + 1 < self.TUR_SAYISI:
                    time.sleep(self.TUR_BEKLEME[min(tur, len(self.TUR_BEKLEME) - 1)])
        raise son

    def _bir_tur(self, mesajlar, araclar=None):
        son = None
        for m in list(self.zincir):
            once_g, once_c = m.kullanim["girdi"], m.kullanim["cikti"]
            try:
                y = m.sohbet(mesajlar, araclar)
                self.son_model = m.model              # yanıtı veren model (yedeğe geçişte kayıt için)
                self.dusus[m.model] = 0
                if self.butce:
                    self.butce.ekle(m.kullanim["girdi"] - once_g, m.kullanim["cikti"] - once_c)
                return y
            except ModelHatasi as e:
                son = e
                self.dusus[m.model] += 1
                yedek = next((x.model for x in self.zincir if x is not m), None)
                self.gecis.append((m.model, yedek, str(e)[:120]))
                if self.dusus[m.model] >= self.esik and len(self.zincir) > 1:
                    self.zincir.remove(m); self.zincir.append(m)
        raise ModelHatasi("tüm modeller başarısız: %s" % son)
