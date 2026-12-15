"""llm_claude: biçim çevirisi, dolar bütçesi, ret ve gizlilik kapısı, karışık zincir (sahte istemci; ağ yok)."""
import json
import os
import sys
import tempfile
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
os.environ["FIVEGENT_DENETIM_KAYDI"] = "kapali"
from fivegent.ajan import llm as L  # noqa: E402
from fivegent.ajan import llm_claude as C  # noqa: E402

ARAC = [{"type": "function", "function": {"name": "oku", "description": "dosya oku",
                                          "parameters": {"type": "object", "properties": {"yol": {"type": "string"}}}}}]


class SahteMesajlar:
    def __init__(self, yanitlar):
        self.yanitlar, self.istekler = list(yanitlar), []

    def create(self, **govde):
        self.istekler.append(govde)
        return self.yanitlar.pop(0)


def _yanit(bloklar, durma="end_turn", g=1000, c=200, kategori=None):
    return NS(content=bloklar, stop_reason=durma, stop_details=NS(category=kategori) if kategori else None,
              usage=NS(input_tokens=g, output_tokens=c, cache_creation_input_tokens=0, cache_read_input_tokens=0))


def _istemci(*yanitlar):
    m = SahteMesajlar(yanitlar)
    return NS(messages=m), m


def _butce(toplam=1.0, kosu=0):
    return C.ClaudeButce(toplam_usd=toplam, kosu_usd=kosu, yol=os.path.join(tempfile.mkdtemp(), "h.json"))


def test_mesaj_cevirisi():
    mesajlar = [{"role": "system", "content": "sistem"}, {"role": "user", "content": "başla"},
                {"role": "assistant", "content": "bakıyorum", "tool_calls": [
                    {"id": "t1", "type": "function", "function": {"name": "oku", "arguments": '{"yol": "a.c"}'}},
                    {"id": "t2", "type": "function", "function": {"name": "oku", "arguments": '{"yol": "b.c"}'}}]},
                {"role": "tool", "tool_call_id": "t1", "content": "A"}, {"role": "tool", "tool_call_id": "t2", "content": "B"}]
    system, msg = C.mesajlari_cevir(mesajlar)
    assert system == "sistem" and [m["role"] for m in msg] == ["user", "assistant", "user"]
    assert msg[1]["content"][1] == {"type": "tool_use", "id": "t1", "name": "oku", "input": {"yol": "a.c"}}
    # paralel araç sonuçları tek user iletisinde
    assert [b["tool_use_id"] for b in msg[2]["content"]] == ["t1", "t2"]
    assert C.araclari_cevir(ARAC)[0]["input_schema"]["properties"]["yol"]["type"] == "string"


def test_yanit_cevirisi_ve_kullanim():
    ist, m = _istemci(_yanit([NS(type="thinking", thinking=""), NS(type="text", text="tamam"),
                              NS(type="tool_use", id="u1", name="oku", input={"yol": "x.c"})], durma="tool_use"))
    c = C.ClaudeLLM(model="claude:claude-opus-5-5", istemci=ist, butce_usd=_butce())
    y = c.sohbet([{"role": "user", "content": "x"}], ARAC)
    assert y["content"] == "tamam" and json.loads(y["tool_calls"][0]["function"]["arguments"]) == {"yol": "x.c"}
    g = m.istekler[0]
    assert g["model"] == "claude-opus-5-5" and g["output_config"] == {"effort": "high"} and g["tool_choice"] == {"type": "auto"}
    assert "thinking" not in g and "temperature" not in g
    assert c.kullanim["istek"] == 1 and abs(c.kullanim["usd"] - (1000 * 4 + 200 * 20) / 1e6) < 1e-9


def test_butce_dolunca_cagri_yok():
    b = _butce(toplam=0.005)
    ist, m = _istemci(_yanit([NS(type="text", text="a")], g=1000, c=200), _yanit([NS(type="text", text="b")]))
    c = C.ClaudeLLM(istemci=ist, butce_usd=b)
    c.sohbet([{"role": "user", "content": "x"}])          # 0.008 USD -> sınır aşıldı
    try:
        c.sohbet([{"role": "user", "content": "y"}])
        assert False, "bütçe aşıldığı halde çağrı yapıldı"
    except L.ModelHatasi:
        pass
    assert len(m.istekler) == 1 and b.harcanan() > 0.005


def test_ret_modelhatasi():
    ist, _ = _istemci(_yanit([], durma="refusal", kategori="cyber"))
    c = C.ClaudeLLM(istemci=ist, butce_usd=_butce())
    try:
        c.sohbet([{"role": "user", "content": "x"}])
        assert False
    except L.ModelHatasi as e:
        assert "cyber" in str(e) and c.kullanim["ret"] == 1


def test_gizli_icerik_gonderilmez():
    ist, m = _istemci(_yanit([NS(type="text", text="a")]))
    c = C.ClaudeLLM(istemci=ist, butce_usd=_butce())
    try:
        c.sohbet([{"role": "user", "content": "şu dosyayı incele: docs/guvenlik/ADAYLAR-2026-12-14.md"}])
        assert False
    except C.model_uc.UcReddedildi:
        pass
    assert m.istekler == []


def test_karisik_zincir_claude_dusunce_evren():
    os.environ.setdefault("FIVEGENT_MODEL_UC", "https://ornek.invalid/v1/chat/completions")
    os.environ["FIVEGENT_CLAUDE_ANAHTAR"] = "test-yok"
    z = L.YedekliLLM(["claude:claude-opus-5-5", "evren-model"])
    assert isinstance(z.zincir[0], C.ClaudeLLM) and isinstance(z.zincir[1], L.LLM)
    ist, _ = _istemci(_yanit([], durma="refusal", kategori="cyber"))
    z.zincir[0]._istemci, z.zincir[0].butce = ist, _butce()
    z.zincir[1].sohbet = lambda mesajlar, araclar=None: {"role": "assistant", "content": "evren"}
    assert z._bir_tur([{"role": "user", "content": "x"}])["content"] == "evren"
    assert z.son_model == "evren-model" and z.gecis[0][0] == "claude:claude-opus-5-5"
    del os.environ["FIVEGENT_CLAUDE_ANAHTAR"]


def test_anahtar_kayda_girmez():
    kayit = os.path.join(tempfile.mkdtemp(), "d.jsonl")
    os.environ["FIVEGENT_DENETIM_KAYDI"] = kayit
    try:
        ist, _ = _istemci(_yanit([NS(type="text", text="a")]))
        c = C.ClaudeLLM(anahtar="GIZLI-ANAHTAR-123", istemci=ist, butce_usd=_butce())
        c.sohbet([{"role": "user", "content": "x"}])
        metin = open(kayit).read()
        satir = json.loads(metin.splitlines()[-1])
        assert "GIZLI-ANAHTAR-123" not in metin and "usd" in satir and satir["ana_makine"] == C.UC.split("//")[1]
    finally:
        os.environ["FIVEGENT_DENETIM_KAYDI"] = "kapali"


def test_yalitimda_anahtar_gorunmez():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "guvenlik"))
    import yalitim
    os.environ["FIVEGENT_CLAUDE_ANAHTAR"] = "GIZLI-ANAHTAR-456789"
    try:
        assert "FIVEGENT_CLAUDE_ANAHTAR" not in yalitim.temiz_ortam({"FIVEGENT_CLAUDE_ANAHTAR": "x"})
        assert yalitim.maskele("deger GIZLI-ANAHTAR-456789") == "deger [GİZLİ]"
    finally:
        del os.environ["FIVEGENT_CLAUDE_ANAHTAR"]


if __name__ == "__main__":
    n = 0
    for ad, f in list(globals().items()):
        if ad.startswith("test_"):
            f(); n += 1
    print("llm_claude: %d/%d geçti" % (n, n))
