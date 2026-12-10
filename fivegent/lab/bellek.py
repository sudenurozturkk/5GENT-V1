"""Bellek şişirme kapısı: bir dizi, sınanan NF'in yerleşik belleğini (RSS) kalıcı olarak büyütüyor mu?

Çökme kâhini "süreç öldü mü?", kilitlenme denetimi "yanıt veriyor mu?" diye sorar. Bu kapı "dizi süreci yavaşça
tüketiyor mu?" diye sorar (kaynak tüketimi sınıfı; ör. her istekte geri verilmeyen bağlam).

Ölçüm /proc/<pid>/status içindeki VmRSS'tir (kB). ASan'lı derlemede ölçmeyin: ASan serbest bırakılan belleği karantinada
tutar ve olağan bir yaşam döngüsü bile RSS'i her turda megabaytlarca büyütür (10 Aralık 2026 ölçümü, bulut Linux kum
havuzu: SGW-C yaşam döngüsü başına ~2,4 MB ASan'lı, ~10–20 kB sanitizer'sız). Kapı sanitizer'sız derlemeyle kullanılır.

İki karar:
  tek_olcum   : dizi öncesi ve sonrası RSS farkı esik_kb'yi geçerse "sisme" (tek koşum; gürültüye açık)
  tekrar_kapisi: aynı dizi aynı süreçte n kez koşulur; her tur RSS artıyor ve tur başına ortalama artış esik_tur_kb'yi
                 geçiyorsa "bulundu" (doğrusal büyüme: dizi başına geri verilmeyen bellek). Bu, sızıntıyı tek seferlik
                 önbellek ısınmasından ayırır.
"""
from __future__ import annotations

import os
from typing import Any, Callable

VARSAYILAN_ESIK_KB = 16 * 1024       # tek koşumda 16 MB
VARSAYILAN_ESIK_TUR_KB = 1024        # tekrar kapısında tur başına 1 MB


def rss_kb(pid: int | None, proc: str = "/proc") -> int | None:
    """Sürecin VmRSS değeri (kB). Süreç yoksa ya da okunamazsa None."""
    if not pid:
        return None
    try:
        with open(os.path.join(proc, str(pid), "status")) as f:
            for satir in f:
                if satir.startswith("VmRSS:"):
                    return int(satir.split()[1])
    except (OSError, ValueError, IndexError):
        return None
    return None


def tek_olcum(once: int | None, sonra: int | None, esik_kb: int = VARSAYILAN_ESIK_KB) -> dict[str, Any]:
    if once is None or sonra is None:
        return {"karar": "olculemedi", "once_kb": once, "sonra_kb": sonra}
    artis = sonra - once
    return {"karar": "sisme" if artis >= esik_kb else "normal", "once_kb": once, "sonra_kb": sonra, "artis_kb": artis,
            "esik_kb": esik_kb}


def tekrar_kapisi(olc: Callable[[], int | None], calistir: Callable[[], dict], n: int = 4,
                  esik_tur_kb: int = VARSAYILAN_ESIK_TUR_KB) -> dict[str, Any]:
    """olc(): sınanan sürecin RSS'i (kB). calistir(): diziyi AYNI süreçte bir kez koşar, lab sonucu döner.
    Süreç ölür ya da kilitlenirse kapı durur ve o sonucu bildirir (bellek kararı verilmez)."""
    olcumler = [olc()]
    for _ in range(max(2, n)):
        r = calistir()
        if r.get("durum") != "temiz":
            return {"karar": "durdu", "durum": r.get("durum"), "olcumler_kb": olcumler}
        olcumler.append(olc())
    if any(x is None for x in olcumler):
        return {"karar": "olculemedi", "olcumler_kb": olcumler}
    farklar = [b - a for a, b in zip(olcumler, olcumler[1:])]
    ortalama = sum(farklar) / len(farklar)
    tekduze = all(f > 0 for f in farklar)
    return {"karar": "bulundu" if tekduze and ortalama >= esik_tur_kb else "yok", "olcumler_kb": olcumler,
            "tur_basina_kb": round(ortalama), "esik_tur_kb": esik_tur_kb, "tekduze": tekduze}
