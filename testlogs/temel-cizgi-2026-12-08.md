# Temel test çizgisi — 8 Aralık 2026

Ortam: bulut Linux kum havuzu (Python 3.13, bubblewrap var, clang var; Open5GS derleme ağacı, UBSan ağacı, aalpy ve Go hedefi YOK).
Komut: her `test_*.py` kendi klasöründe `python3` ile koşuldu.

Bu ortamda derleme ağacı gerektiren testler kendini **atlandı** diye yazar; atlanan test geçmiş sayılmaz.
Düzeltme: `fivegent/guvenlik/test_oz_denetim.py` derleme ağacı yokken S1/S2'de `KeyError` ile çöküyordu; artık atlıyor (S1'in yalıtım seviyesi denetimi yine koşar).

| Test dosyası | Geçti | Kaldı | Süre |
|---|---|---|---|
| `fivegent/ajan/testler/test_ajan.py` | 22 | 0 | 0 s |
| `fivegent/ajan/testler/test_ekip.py` | 24 | 0 | 0 s |
| `fivegent/ajan/testler/test_gelistirmeler.py` | 23 | 0 | 0 s |
| `fivegent/ajan/testler/test_go.py` | 13 | 0 | 11 s |
| `fivegent/ajan/testler/test_kanit_ortami.py` | 7 | 0 | 0 s |
| `fivegent/ajan/testler/test_tarama.py` | 14 | 0 | 0 s |
| `fivegent/ajan/testler/test_varyant.py` | 9 | 0 | 1 s |
| `fivegent/arayuz/test_sunucu.py` | 28 | 0 | 1 s |
| `fivegent/guvenlik/test_oz_denetim.py` | 40 | 0 | 3 s |
| `fivegent/hat/testler/test_durumlu.py` | 16 | 0 | 0 s |
| `fivegent/hat/testler/test_harness_ajani.py` | 11 | 0 | 1 s |
| `fivegent/hat/testler/test_hat.py` | 31 | 0 | 0 s |
| `fivegent/hat/testler/test_kampanya_eklentileri.py` | 11 | 0 | 0 s |
| `fivegent/hat/testler/test_model_saglayici.py` | 19 | 0 | 0 s |
| `fivegent/hat/testler/test_open5gs_fuzz.py` | 10 | 0 | 0 s |
| `fivegent/lab/test_lab.py` | 53 | 0 | 0 s |

**Toplam: 331 geçti, 0 kaldı** (16/16 dosya çıkış kodu 0).
