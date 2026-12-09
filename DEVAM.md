# DEVAM — free5GC ikinci hedef (dal `gelistirme/free5gc-hedef`)

Durum 9 Aralık 2026: görev tamamlandı; sonuç raporu `testlogs/free5gc-2026-12-09.md`. Bu dosya birleştirmeden önce silinebilir.

- Arka planda çalışan iş yok.
- Kaynak (depoda değil): `bash fivegent/hedefler_go/free5gc/kaynak_cek.sh` -> `/tmp/hedefler/`.
- Ölçümü yeniden koşmak: `python3 fivegent/hedefler_go/olcum.py --hedef {nas,ngap,pfcp} --kol {upstream,duz,fivegent} --sure 600 --calisma <dizin>`;
  tablo: `python3 fivegent/hedefler_go/tablo.py <dizinler>`.
- Açık işler raporun sonunda.
