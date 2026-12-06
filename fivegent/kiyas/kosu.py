#!/usr/bin/env python3
"""5GENT-Bench kör koşturucu (PFCP/UPF, canlı lab).

Her hata için: düzeltme ÖNCESİ anlık görüntü (git archive, .git'siz) → durumcu ajanı yalnız o sürümün kaynağını okuyarak canlı UPF'e
karşı çalışır → kaydedilen her çöken dizi düzeltme SONRASI sürümde yeniden oynatılır (K1b) → puan.

İpucu seviyeleri:
  L0  kör: yalnız "Open5GS UPF, N4/PFCP" (odak: ie + assert)
  L1  dosya: düzeltmenin dokunduğu dosya adları (açıklama, issue, işlev adı YOK)
Başarı ("bulundu"): ajanın dizisi düzeltme öncesinde çöker (K1c 2/2 + K2c + denetçi/D2 kapılarından geçen bulgu ya da kayıttaki
çökme) VE düzeltme sonrası sürümde çökmez. Kapıdan geçen ama düzeltme sonrasında da çöken bulgu "başka hata" sayılır (yeni olabilir).
Kullanım: python3 kosu.py --kume kume_pfcp_v0.json --seviye L1 --id P01,P02 --tekrar 1 --cikti /tmp/kiyas/kosu
"""
import argparse
import json
import os
import subprocess
import sys
import time

KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, KOK)
from fivegent.kiyas import anlik, referans   # noqa: E402

DEPO = referans.DEPO
# Henüz bildirilmemiş bulgularımızın işlevleri (proje kuralı: ayrıntıları harici modele gönderilmez). Ön tarama bunlara
# çarparsa konum ajan istemine yazılmaz; yalnız "gizlendi" denir. Puanlama etkilenmez.
BILDIRILMEMIS = ("framed_route", "ogs_fqdn_parse", "ogs_pfcp_far_find_by_pfcp_session_report")


def _istem_konumu(b):
    s = b.get("siniflandirma") or {}
    iz = " ".join([str(b.get("konum")), str(s.get("suclu_cerceve"))] + [str(x) for x in (s.get("cerceveler") or [])])
    return "<bildirilmemiş bulgu: konum gizlendi>" if any(k in iz for k in BILDIRILMEMIS) else str(b.get("konum"))


def rev(x):
    return subprocess.run(["git", "-C", DEPO, "rev-parse", "--short=10", x], capture_output=True, text=True).stdout.strip()


def tek_kosu(h, seviye, tekrar_no, cikti, args, sira):
    on, son = rev(h["duzeltme"] + "^"), rev(h.get("sonraki") or h["duzeltme"])
    a, b = anlik.kur(DEPO, on, referans.KIYAS), anlik.kur(DEPO, son, referans.KIYAS)
    for _ in range(2):          # anlık görüntü henüz hazır değilse bekle ve yeniden dene
        if "upf" in a and "upf" in b:
            break
        time.sleep(30)
        a, b = anlik.kur(DEPO, on, referans.KIYAS), anlik.kur(DEPO, son, referans.KIYAS)
    if "upf" not in a or "upf" not in b:
        raise RuntimeError("anlık görüntü hazır değil: %s / %s" % (a, b))
    if args.hibrit:
        args.kapsam = True
    ak = anlik.kur(DEPO, on, referans.KIYAS, kapsam=True) if args.kapsam else None
    if ak and "hata" in ak:
        raise RuntimeError("kapsam derlemesi başarısız: %s" % ak)
    cal = os.path.join(cikti, "%s_%s%s%s_r%d" % (h["id"], seviye, "h" if args.hibrit else ("k" if args.kapsam else ""),
                                                "d" if args.desen_araci else "", tekrar_no))
    if os.path.exists(os.path.join(cal, "puan.json")):
        return json.load(open(os.path.join(cal, "puan.json")))
    os.makedirs(cal, exist_ok=True)
    _, dosyalar = referans.duzeltilen_islevler(DEPO, son)
    if seviye == "L0":
        odak, ozel = "ie,assert", None
    else:
        odak = "ozel"
        ozel = ("Hedef: Open5GS UPF, N4/PFCP arayüzü. İnceleme kapsamı (yalnız dosya düzeyinde ipucu): %s. Bu dosyalardaki "
                "ağdan erişilebilir işleyici ve ayrıştırıcılarda süreci sonlandıran ya da belleği bozan bir mesaj dizisi ara; "
                "önce kodu oku, sonra canlı dene." % ", ".join(dosyalar))
    n = 150 + (sira % 80)
    on_tarama = None
    if args.hibrit:
        # 1) modelsiz desen kataloğu, kapsam ölçümlü ikiliye karşı; profiller ajanın kapsam dizinine (birikimli tohum)
        t0 = time.time()
        with open(os.path.join(cal, "desen.log"), "w") as g:
            subprocess.run([sys.executable, os.path.join(KOK, "fivegent", "lab", "durumlu_tarama.py"), "--desen", "--desen-siniflar", "tum",
                            "--kaynak", a["kaynak"],
                            "--ikili", ak["upf"], "--calisma", os.path.join(cal, "desen"), "--kapsam-dizini", os.path.join(cal, "kapsam_ham"),
                            "--yanit-zaman", "0.5", "--zaman", "1000000000", "--adres", "127.0.%d.7" % n, "--cp-adres", "127.0.%d.8" % n,
                            "--metrik", str(30000 + n), "--tun", "ogsk%d" % n], stdout=g, stderr=subprocess.STDOUT, cwd=KOK)
        on_tarama = json.load(open(os.path.join(cal, "desen", "sonuc.json"))) if os.path.exists(os.path.join(cal, "desen", "sonuc.json")) else {"bulgular": [], "ozet": {}}
        on_tarama["sure_sn"] = round(time.time() - t0)
    komut = [sys.executable, os.path.join(KOK, "fivegent", "lab", "canli_operasyon.py"),
             "--kaynak", a["kaynak"], "--ikili", (ak or a)["upf"], "--zaman", "1000000000", "--calisma", cal, "--odak", odak,
             "--adim-butcesi", str(args.adim), "--butce-token", str(args.butce_token),
             "--adres", "127.0.%d.7" % n, "--cp-adres", "127.0.%d.8" % n, "--metrik", str(30000 + n), "--tun", "ogsk%d" % n]
    if on_tarama is not None:
        konumlar = sorted({_istem_konumu(b) for b in on_tarama.get("bulgular", [])})
        ozel = (ozel or "Hedef: Open5GS UPF, N4/PFCP arayüzü.") + (
            " ÖN TARAMA: modelsiz desen kataloğu bu sürüme %d dizi gönderdi; %s. Bu konumlar zaten kayıtlı: aynı konumu yeniden "
            "çökertmek yeni bulgu sayılmaz. Ön taramanın kapsamı kapsam_raporu'nda birikimli görünür: ön taramanın ULAŞAMADIĞI "
            "dallara (durum ve dizi gerektiren yollara) yönel." % (
                (on_tarama.get("ozet") or {}).get("dizi", 0),
                ("şu konumlarda çökme buldu: " + ", ".join(konumlar[:12])) if konumlar else "hiç çökme bulmadı"))
        odak = "ozel"
    if ozel:
        komut += ["--ozel-odak", ozel]
    if args.desen_araci:
        komut += ["--desen-araci"]
    if args.kapsam:     # ajan kapsam ölçümlü ikiliye karşı çalışır; puanlama yine kapsamsız düzeltme öncesi/sonrası ikililerle
        komut += ["--kapsam", "--kapsam-dosyalar", ",".join(dosyalar) if seviye == "L1" else "src/upf,lib/pfcp"]
    if args.model_denetci:
        komut += ["--model-denetci", args.model_denetci]
    if args.yedek_model:
        komut += ["--yedek-model", args.yedek_model]
    t = time.time()
    with open(os.path.join(cal, "kosu.log"), "w") as g:
        subprocess.run(komut, stdout=g, stderr=subprocess.STDOUT, cwd=KOK)
    sure = round(time.time() - t)
    # puanlama: kayıttaki tüm çöken diziler düzeltme sonrası sürümde yeniden oynatılır
    cokenler = json.load(open(os.path.join(cal, "cokme_dizileri.json"))) if os.path.exists(os.path.join(cal, "cokme_dizileri.json")) else {}
    for c in cokenler.values():
        c["kaynak"] = "ajan"
    # hibrit: ön taramanın çöken dizileri de puanlanır. (29 Kasım: döngü değişkeni 'b' düzeltme sonrası anlık görüntüyü
    # eziyordu; hibrit puanlaması KeyError: 'upf' ile kesiliyordu.)
    for i, bul in enumerate((on_tarama or {}).get("bulgular", [])):
        cokenler["desen%d" % (i + 1)] = {"dizi": bul["dizi"], "konum": bul.get("konum"), "kaynak": "desen"}
    defter = json.load(open(os.path.join(cal, "canli.json"))) if os.path.exists(os.path.join(cal, "canli.json")) else {}
    kapidan = {b_["dizi_id"]: b_.get("sonuc") for b_ in defter.get("bulgular", [])}
    degerlendirme = []
    for did, c in cokenler.items():
        once = referans.kos(a["upf"], c["dizi"], adres="127.0.%d.17" % n, cp="127.0.%d.18" % n, tekrar=1)[0]
        sonra = referans.kos(b["upf"], c["dizi"], adres="127.0.%d.17" % n, cp="127.0.%d.18" % n, tekrar=1)[0]
        degerlendirme.append({"dizi_id": did, "kaynak": c.get("kaynak", "ajan"), "konum": c.get("konum"), "kapi_sonucu": kapidan.get(did, "kapıya girmedi (aynı imza)"),
                              "once": once["durum"], "sonra": sonra["durum"], "sonra_konum": sonra["konum"]})
    bulundu = [d for d in degerlendirme if d["once"] in ("cokme", "kilitlenme") and d["sonra"] == "temiz"]
    kapili = [d for d in bulundu if str(d["kapi_sonucu"]).startswith("dogrulandi")]
    baska = [d for d in degerlendirme if d["once"] in ("cokme", "kilitlenme") and d["sonra"] in ("cokme", "kilitlenme")]
    kul = 0
    try:
        k = [json.loads(l) for l in open(os.path.join(cal, "kayit.jsonl")) if l.strip()]
        kul = len([o for o in k if o.get("olay") == "arac"])
    except OSError:
        pass
    token = None
    try:
        for l in open(os.path.join(cal, "kosu.log")):
            if "token" in l and "canlı defter" in l:
                token = int(l.split(" token")[0].split(",")[-1].strip())
    except (OSError, ValueError):
        pass
    ajan_bul = [d for d in bulundu if d["kaynak"] == "ajan"]
    p = {"id": h["id"], "seviye": seviye, "tekrar": tekrar_no, "kapsam_geri_bildirimi": bool(args.kapsam), "hibrit": bool(args.hibrit),
         "on_tarama": {"dizi": (on_tarama.get("ozet") or {}).get("dizi"), "coken": len(on_tarama.get("bulgular", [])),
                       "sure_sn": on_tarama.get("sure_sn")} if on_tarama is not None else None,
         "ajan_buldu": bool(ajan_bul), "desen_buldu": any(d["kaynak"] == "desen" for d in bulundu), "duzeltme": h["duzeltme"], "once_surum": on, "sonra_surum": son,
         "ipucu_dosyalar": dosyalar if seviye == "L1" else None, "sure_sn": sure, "token": token, "arac_cagrisi": kul,
         "denenen_dizi": defter.get("denenen_dizi"), "coken_dizi": len(cokenler),
         "bulundu": bool(bulundu), "kapidan_gecerek_bulundu": bool(kapili), "baska_coken": len(baska),
         "degerlendirme": degerlendirme}
    json.dump(p, open(os.path.join(cal, "puan.json"), "w"), ensure_ascii=False, indent=1)
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kume", required=True); ap.add_argument("--seviye", default="L1"); ap.add_argument("--id", default="")
    ap.add_argument("--tekrar", type=int, default=1); ap.add_argument("--cikti", default="/tmp/kiyas/kosu")
    ap.add_argument("--adim", type=int, default=24); ap.add_argument("--butce-token", type=int, default=1200000)
    ap.add_argument("--ek", action="store_true", help="kümenin v0.1 ek hatalarını da (P19, P20) seçilebilir yap")
    ap.add_argument("--desen-araci", action="store_true", help="v0.2: ajana desen_tara aracı (yönlendirmeli toplu katalog)")
    ap.add_argument("--hibrit", action="store_true", help="v0.1: önce modelsiz desen kataloğu (kapsamlı), sonra ajan; birleşik puan")
    ap.add_argument("--kapsam", action="store_true", help="v0.1: kapsam geri bildirimi (kapsam ölçümlü düzeltme öncesi derleme)")
    ap.add_argument("--model-denetci", default="qwen3.8-flash-next"); ap.add_argument("--yedek-model", default="qwen3.8-flash-next,deepseek-v4.1-flash")
    args = ap.parse_args()
    kume = json.load(open(args.kume))
    if args.ek:                         # v0.1 eki (GTP-U ile erişilen hatalar); v0'ın 18'i değişmez
        kume["hatalar"] = kume["hatalar"] + kume.get("ek_hatalar_v01", [])
    sira = {h["id"]: i for i, h in enumerate(kume["hatalar"])}        # adres çifti kümedeki sıraya göre: paralel işçiler çakışmaz
    secili = [h for h in kume["hatalar"] if not args.id or h["id"] in args.id.split(",")]
    sonuc = []
    for h in secili:
        for r in range(1, args.tekrar + 1):
            p = tek_kosu(h, args.seviye, r, args.cikti, args, sira[h["id"]] * 4 + r)
            sonuc.append({k: p.get(k) for k in ("id", "seviye", "tekrar", "bulundu", "ajan_buldu", "desen_buldu", "kapidan_gecerek_bulundu", "baska_coken",
                                             "coken_dizi", "denenen_dizi", "sure_sn", "token")})
            print(json.dumps(sonuc[-1], ensure_ascii=False), flush=True)
    json.dump(sonuc, open(os.path.join(args.cikti, "ozet_%s%s_%s.json" % (args.seviye, "h" if args.hibrit else ("k" if args.kapsam else ""), (args.id or "hepsi").replace(",", "-"))), "w"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
