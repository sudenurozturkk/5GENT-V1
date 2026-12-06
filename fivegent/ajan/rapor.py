"""durum.json -> insan okunur Markdown rapor (deterministik; model kullanılmaz)."""
import json


def rapor(durum, kullanim, baslik="5GENT ajan koşumu"):
    s = ["# %s" % baslik, "", "Başlangıç: %s" % durum.get("baslangic"), ""]
    sayac = {}
    for ad, k in durum["islevler"].items():
        for b in k.get("bulgular", []):
            sayac[b.get("sonuc", "?")] = sayac.get(b.get("sonuc", "?"), 0) + 1
    s += ["## Özet", "", "| İşlev | Hipotez | Sonuç(lar) | Süre |", "|---|---|---|---|"]
    for ad, k in durum["islevler"].items():
        sonuclar = ", ".join(b.get("sonuc", "?") for b in k.get("bulgular", [])) or "-"
        s.append("| `%s` | %d | %s | %s sn |" % (ad, len(k.get("hipotezler", [])), sonuclar, k.get("sure_sn")))
    s += ["", "Sonuç dağılımı: " + ", ".join("%s=%d" % kv for kv in sorted(sayac.items())), ""]
    s += ["Model kullanımı: " + ", ".join("%s: %d istek, %d girdi + %d çıktı token, %d hata, %.0f sn" % (
        r, u["istek"], u["girdi"], u["cikti"], u["hata"], u["sure_sn"]) for r, u in kullanim.items()), ""]
    for ad, k in durum["islevler"].items():
        for b in k.get("bulgular", []):
            if not str(b.get("sonuc", "")).startswith("dogrulandi") and not str(b.get("sonuc", "")).startswith("denetci"):
                continue
            s += ["## `%s` — %s" % (ad, b.get("sonuc")), "", "**Hipotez:** %s" % b["hipotez"].get("aciklama"), ""]
            for a in b.get("asamalar", []):
                for rol, v in a.items():
                    if rol == "denetci":
                        s.append("- **Denetçi:** %s — %s (sözleşmeye uygun harness: %s). Kök neden: %s. Erişilebilirlik: %s. Etki: %s" % (
                            v.get("karar"), v.get("neden"), v.get("harness_sozlesmeye_uygun"), v.get("kok_neden"),
                            v.get("erisilebilirlik"), v.get("etki")))
                    elif rol in ("T", "F", "K1", "K2", "D1", "D2", "Y", "Y1", "Y2"):
                        s.append("- **%s:** %s" % (rol, v))
            kn = b.get("kanit") or {}
            if kn:
                s += ["", "ASan özeti:", "```", (kn.get("asan_ozeti") or "")[:1500], "```"]
            if b.get("yama"):
                s += ["", "Yama (Y1=%s, Y2=%s):" % (b["yama"]["Y1"], b["yama"]["Y2"]), "```diff", b["yama"]["fark"], "```"]
            s.append("")
    return "\n".join(s)
