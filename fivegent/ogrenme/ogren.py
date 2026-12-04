#!/usr/bin/env python3
"""Canlı UPF'in PFCP/GTP-U Mealy modelini aktif olarak öğrenir (AALpy).

Çıktı (--cikti dizini):
  model.dot      öğrenilen Mealy makinesi (Graphviz)
  ozet.json      durum/geçiş sayısı, sorgu/adım/süre, çöken kelimeler (sınıflandırmalı), her durumun erişim dizisi
Çöken kelime = bulgu adayı. Doğrulamayı kapılar yapar (taze süreçte 2/2, düzeltme öncesi/sonrası); bu betik yalnız aday üretir.

Kullanım: python3 ogren.py --ikili <upfd> --cikti /tmp/ogrenme/head --algoritma lsharp --sinama 300 --uzunluk 6
"""
import argparse
import json
import os
import sys
import time
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from aalpy.learning_algs import run_Lsharp, run_KV, run_Lstar     # noqa: E402
from aalpy.oracles import RandomWpMethodEqOracle                    # noqa: E402
from fivegent.ogrenme.pfcp_sul import PfcpSUL, ALFABE               # noqa: E402


def durum_erisimleri(model):
    """Her durumun en kısa erişim dizisi (BFS)."""
    from collections import deque
    bas = model.initial_state
    yol = {bas.state_id: ()}
    q = deque([bas])
    while q:
        s = q.popleft()
        for g, (h, _) in [(g, (s.transitions[g], s.output_fun[g])) for g in s.transitions]:
            if h.state_id not in yol:
                yol[h.state_id] = yol[s.state_id] + (g,)
                q.append(h)
    return yol


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ikili", required=True); ap.add_argument("--cikti", required=True)
    ap.add_argument("--algoritma", default="lsharp", choices=("lsharp", "kv", "lstar"))
    ap.add_argument("--alfabe", default=",".join(ALFABE))
    ap.add_argument("--sinama", type=int, default=300, help="eşdeğerlik sınaması: rastgele Wp test sayısı")
    ap.add_argument("--uzunluk", type=int, default=6, help="eşdeğerlik testlerinin beklenen ek uzunluğu")
    ap.add_argument("--adres", default="127.0.251.7"); ap.add_argument("--cp-on", default="127.252", help="CP eşleri için iki sekizli önek (koşum başına farklı)")
    ap.add_argument("--metrik", type=int, default=39251); ap.add_argument("--tun", default="ogsk251")
    ap.add_argument("--yeniden-baslat", type=int, default=1, help="1 = her sorgu taze süreç (gerçek sıfırlama; eski sürümlerde genel durum bağımlı çökmeler belirsizlik üretmesin). 0 = yalnız çökmede")
    a = ap.parse_args()
    os.makedirs(a.cikti, exist_ok=True)
    alfabe = [x for x in a.alfabe.split(",") if x]
    sul = PfcpSUL(a.ikili, os.path.join(a.cikti, "nf"), adres=a.adres, cp_on=a.cp_on, metrik=a.metrik, tun=a.tun,
                  yeniden_baslat_her=a.yeniden_baslat)
    eq = RandomWpMethodEqOracle(alfabe, sul, min_length=1, expected_length=a.uzunluk, num_tests=a.sinama)
    t = time.time()
    model, hata = None, None
    try:
        calistir = {"lsharp": run_Lsharp, "kv": run_KV, "lstar": run_Lstar}[a.algoritma]
        model, veri = calistir(alfabe, sul, eq, automaton_type="mealy", return_data=True, print_level=1)
    except (SystemExit, Exception) as e:     # AALpy belirsizlikte SystemExit atar: çökmeler yine de yazılsın
        hata = "%s: %s" % (type(e).__name__, str(e)[:400])
    finally:
        sul.kapat()
    sure = time.time() - t
    cokmeler = [{"kelime": list(k), "siniflandirma": s, "surec_gecmisi": g} for k, s, g in sul.cokmeler]
    if model is None:
        json.dump({"ikili": a.ikili, "hata": hata, "sorgu": sul.num_queries, "sure_sn": round(sure), "cokmeler": cokmeler},
                  open(os.path.join(a.cikti, "ozet.json"), "w"), ensure_ascii=False, indent=1)
        print("öğrenme tamamlanamadı:", hata)
        for c in cokmeler:
            print("çökme:", c["kelime"], c["siniflandirma"], "süreç geçmişi:", len(c["surec_gecmisi"]), "kelime")
        return
    model.save(os.path.join(a.cikti, "model"))
    erisim = durum_erisimleri(model)
    gecis = [(s.state_id, g, s.output_fun[g], s.transitions[g].state_id) for s in model.states for g in s.transitions]
    cokme_gecisleri = [x for x in gecis if x[2] == "COKME" and x[0] != x[3]]
    ozet = {"ikili": a.ikili, "algoritma": a.algoritma, "alfabe": alfabe, "durum": len(model.states), "gecis": len(gecis),
            "sorgu": sul.num_queries, "adim": sul.num_steps, "sure_sn": round(sure),
            "ogrenme_verisi": {k: v for k, v in (veri or {}).items() if isinstance(v, (int, float, str))},
            "erisim": {str(k): list(v) for k, v in erisim.items()},
            "cokme_gecisleri": [{"durum": d, "erisim": list(erisim.get(d, ())), "girdi": g} for d, g, _, _ in cokme_gecisleri],
            "cokmeler": cokmeler}
    json.dump(ozet, open(os.path.join(a.cikti, "ozet.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: ozet[k] for k in ("durum", "gecis", "sorgu", "adim", "sure_sn")}, ensure_ascii=False))
    for c in ozet["cokme_gecisleri"]:
        print("COKME:", c)
    tekil = {}
    for c in ozet["cokmeler"]:
        tekil.setdefault(str(c["siniflandirma"].get("kaynak_konum")), c)
    for k, c in tekil.items():
        print("çökme imzası:", k, c["siniflandirma"].get("hata_sinifi"), "en kısa:", min(
            (x["kelime"] for x in ozet["cokmeler"] if str(x["siniflandirma"].get("kaynak_konum")) == k), key=len))


if __name__ == "__main__":
    main()
