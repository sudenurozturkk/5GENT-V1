#!/usr/bin/env python3
"""5GENT — kapsam doyum analizi ("neden bulamıyoruz" sorusuna veri).

libFuzzer kosum.log'undaki '#N ... cov: C ft: F ... exec/s: R' satırlarından:
  - son kapsam (cov, ft) ve toplam koşum sayısı
  - son YENİ kapsamın (NEW) koşum sayısının yüzde kaçında geldiği
  - kapsamın %90 / %99'una koşumların yüzde kaçında ulaşıldığı
Yüksek doyum (yeni kapsam erken bitiyor) = hedef bu harness'le "tükenmiş".

Kullanım: doyum_analizi.py <fuzz_calisma_dizini> [cikti.json]
"""
import json, os, re, sys

SATIR = re.compile(r"^#(\d+)\s+(NEW|REDUCE|pulse|INITED|DONE)\s+cov: (\d+) ft: (\d+)")


def analiz(log):
    noktalar, son_new = [], 0
    for s in open(log, errors="replace"):
        m = SATIR.match(s)
        if not m:
            continue
        n, tur, cov, ft = int(m.group(1)), m.group(2), int(m.group(3)), int(m.group(4))
        noktalar.append((n, cov, ft))
        if tur == "NEW":
            son_new = n
    if not noktalar:
        return None
    toplam = max(n for n, _, _ in noktalar)
    m = re.search(r"stat::number_of_executed_units: (\d+)", open(log, errors="replace").read())
    if m:
        toplam = max(toplam, int(m.group(1)))
    son_cov = noktalar[-1][1]
    son_ft = max(ft for _, _, ft in noktalar)

    def ilk(oran):
        for n, cov, _ in noktalar:
            if cov >= oran * son_cov:
                return n
        return toplam

    yuzde = lambda n: round(100.0 * n / toplam, 2) if toplam else None
    return {"kosum": toplam, "cov": son_cov, "ft": son_ft,
            "son_yeni_kapsam_yuzde": yuzde(son_new),
            "cov90_yuzde": yuzde(ilk(0.90)), "cov99_yuzde": yuzde(ilk(0.99)),
            "cokme": len(os.listdir(os.path.join(os.path.dirname(log), "crash")))}


def main():
    d = sys.argv[1]
    sonuc = {}
    for t in sorted(os.listdir(d)):
        log = os.path.join(d, t, "kosum.log")
        if os.path.exists(log):
            a = analiz(log)
            if a:
                sonuc[t] = a
    if len(sys.argv) > 2:
        json.dump(sonuc, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)
    print(f"{'hedef':24} {'koşum':>10} {'cov':>6} {'ft':>6} {'%90cov@':>8} {'%99cov@':>8} {'sonNEW@':>8} çökme")
    for t, a in sonuc.items():
        print(f"{t:24} {a['kosum']:>10} {a['cov']:>6} {a['ft']:>6} "
              f"{a['cov90_yuzde']:>7}% {a['cov99_yuzde']:>7}% {a['son_yeni_kapsam_yuzde']:>7}% {a['cokme']}")


if __name__ == "__main__":
    main()
