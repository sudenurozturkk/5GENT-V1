"""capraz_varyant: modelsiz plan, arama ve alıntı kapısı (sahte model ile; ağ yok)."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
from fivegent.ajan import capraz_varyant as cv  # noqa: E402

KART = {"id": "t", "aciklama": "bilinmeyen enum ölümcül", "kok_neden": "varsayılan dal panik",
        "kural_aramalari": {"go": [{"regex": "panic\\(", "neden": "panik"}]}}


def _kok():
    d = tempfile.mkdtemp()
    open(os.path.join(d, "a.go"), "w").write("package a\nfunc f(x int) {\n\tswitch x {\n\tdefault:\n\t\tpanic(\"x\")\n\t}\n}\n")
    open(os.path.join(d, "a_test.go"), "w").write("package a\nfunc g() { panic(\"test\") }\n")
    return d


def test_modelsiz_plan_ve_arama():
    kok = _kok()
    plan, kaynak = cv.plan_uret(KART, "go")
    assert kaynak == "kural" and plan[0]["regex"] == "panic\\("
    adaylar = cv.ara(plan, [kok], "go")
    assert len(adaylar) == 1 and adaylar[0]["dosya"].endswith("a.go") and adaylar[0]["satir"] == 5   # test dosyası hariç


def test_model_plani_gecersiz_regex_atilir():
    sahte = lambda istem: json.dumps({"aramalar": [{"regex": "panic\\(", "neden": "ok"}, {"regex": "(", "neden": "bozuk"}]})
    plan, kaynak = cv.plan_uret(KART, "go", sahte)
    assert kaynak == "model" and [a["regex"] for a in plan] == ["panic\\("]


def test_alinti_kapisi_uydurma_satiri_dusurur():
    kok = _kok()
    adaylar = cv.ara([{"regex": "panic\\(", "neden": ""}], [kok], "go")
    uydurma = lambda istem: json.dumps({"karar": "aday", "gerekce": "g", "alinti": "os.Exit(1) // yok"})
    assert cv.ele(KART, [dict(a) for a in adaylar], uydurma)[0]["karar"] == "belirsiz"
    gercek = lambda istem: json.dumps({"karar": "aday", "gerekce": "g", "alinti": 'panic("x")'})
    assert cv.ele(KART, [dict(a) for a in adaylar], gercek)[0]["karar"] == "aday"


def test_kayit_semasi():
    with tempfile.TemporaryDirectory() as c:
        _, kayit = cv.kos([KART], [_kok()], "go", c, model_kullan=False)
    for alan in ("kosu_id", "tarih_utc", "hedef", "yontem", "model", "cagri", "duvar_suresi_sn", "aday", "dogrulanan_k1"):
        assert alan in kayit
    assert kayit["model"] is None and kayit["aday"] == 1


if __name__ == "__main__":
    for ad, f in list(globals().items()):
        if ad.startswith("test_"):
            f()
            print("geçti:", ad)
