#!/usr/bin/env python3
"""Go kodlayıcı/çözücü kütüphanelerinde alan düzeyi panik taraması (Go'nun yerleşik fuzz motoru ile).

Birçok Go protokol kütüphanesi (ör. go-pfcp) TLV'yi bir kez ayrıştırır, alanları ise ayrı erişim yöntemleriyle çözer.
Kütüphanelerin kendi fuzz testleri çoğu zaman yalnız TLV ayrıştırmasını kapsar. Bu araç, verilen alıcı türün
argümansız ve (T, error) dönen bütün yöntemlerini yansıma ile çağıran bir fuzz sarmalayıcısı üretir, rastgele tür ve
yük ile koşar, her paniği (tür, yöntem) imzasıyla kaydeder ve o imzayı atlayarak taramayı sürdürür.

Hedef kod yalnız Go'nun test çalışma zamanında, ağ kullanmadan çalışır. Üretilen sarmalayıcı hedefin kaynağını
değiştirmez. Örnek (go-upf'in kullandığı yöntemlerle sınırlı):
  python3 -m fivegent.lab.go_cozucu_tarama --modul github.com/wmnsk/go-pfcp --surum v0.0.23-0.20231009074152-d5a9c1f47114 \
      --paket ie --kurucu 'ie.New({tur}, b)' --tur-ifadesi 'tur' --alici '*ie.IE' --yontem UEIPAddress,FTEID --sure 90
"""
import argparse
import json
import os
import re
import subprocess
import tempfile

SABLON = '''package tarama

import (
	"fmt"
	"reflect"
	"testing"

	"{modul}/{paket}"
)

var izinli = map[string]bool{{{izinli}}}
var bilinen = map[string]bool{{{bilinen}}}
var yontemler []reflect.Method

func init() {{
	t := reflect.TypeOf((*{alici_tur})(nil))
	errT := reflect.TypeOf((*error)(nil)).Elem()
	for i := 0; i < t.NumMethod(); i++ {{
		m := t.Method(i)
		if len(izinli) > 0 && !izinli[m.Name] {{
			continue
		}}
		if m.Type.NumIn() == 1 && m.Type.NumOut() == 2 && m.Type.Out(1) == errT {{
			yontemler = append(yontemler, m)
		}}
	}}
}}

func FuzzAlan(f *testing.F) {{
	f.Add(uint16(1), []byte{{0x00, 0x01, 0x02}})
	f.Fuzz(func(t *testing.T, tur uint16, b []byte) {{
		v := reflect.ValueOf({kurucu})
		for _, m := range yontemler {{
			if bilinen[fmt.Sprintf("%d/%s", tur, m.Name)] {{
				continue
			}}
			func() {{
				defer func() {{
					if r := recover(); r != nil {{
						t.Fatalf("PANIK tur=%d yontem=%s veri=%x: %v", tur, m.Name, b, r)
					}}
				}}()
				v.Method(m.Index).Call(nil)
			}}()
		}}
	}})
}}
'''

_IMZA = re.compile(r"PANIK tur=(\d+) yontem=(\w+) veri=([0-9a-f]*): (.*)")


def sarmalayici(modul, paket, alici, kurucu, tur_ifadesi, izinli=(), bilinen=()):
    alici_tur = alici.lstrip("*")
    kur = kurucu.replace("{tur}", tur_ifadesi)
    return SABLON.format(modul=modul, paket=paket, alici_tur=alici_tur, kurucu=kur,
                         izinli=", ".join('"%s": true' % x for x in izinli),
                         bilinen=", ".join('"%s": true' % x for x in bilinen))


def tara(modul, surum, paket, alici, kurucu, tur_ifadesi, izinli=(), sure=60, tur_sayisi=8, yerel=None, dizin=None):
    dizin = dizin or tempfile.mkdtemp(prefix="go-cozucu-")
    gomod = "module tarama\n\ngo 1.24\n\nrequire %s %s\n" % (modul, surum or "v0.0.0")
    if yerel:
        gomod += "\nreplace %s => %s\n" % (modul, os.path.abspath(yerel))
    open(os.path.join(dizin, "go.mod"), "w").write(gomod)
    bulgular, bilinen = [], []
    open(os.path.join(dizin, "tarama_test.go"), "w").write(sarmalayici(modul, paket, alici, kurucu, tur_ifadesi, izinli))
    subprocess.run(["go", "mod", "tidy"], cwd=dizin, capture_output=True, text=True)
    for _ in range(tur_sayisi):
        open(os.path.join(dizin, "tarama_test.go"), "w").write(
            sarmalayici(modul, paket, alici, kurucu, tur_ifadesi, izinli, bilinen))
        p = subprocess.run(["go", "test", "-run", "^$", "-fuzz", "FuzzAlan", "-fuzztime", "%ds" % sure, "."],
                           cwd=dizin, capture_output=True, text=True, timeout=sure + 120)
        m = _IMZA.search(p.stdout + p.stderr)
        if not m:
            if p.returncode != 0:
                bulgular.append({"hata": (p.stdout + p.stderr)[-800:]})
            break
        tur, yontem, veri, neden = m.groups()
        bulgular.append({"tur": int(tur), "yontem": yontem, "veri_hex": veri, "panik": neden.strip()})
        bilinen.append("%s/%s" % (tur, yontem))
    return {"modul": modul, "surum": surum, "yerel": yerel, "alici": alici, "izinli": list(izinli),
            "tur_basina_sn": sure, "bulgular": bulgular, "dizin": dizin}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--modul", required=True)
    ap.add_argument("--surum", default=None, help="modül sürümü (go.mod sözdizimi)")
    ap.add_argument("--yerel", default=None, help="yerel kaynak ağacı (replace)")
    ap.add_argument("--paket", required=True)
    ap.add_argument("--alici", required=True, help="ör. '*ie.IE'")
    ap.add_argument("--kurucu", required=True, help="ör. 'ie.New({tur}, b)'; {tur} yerine --tur-ifadesi konur")
    ap.add_argument("--tur-ifadesi", default="tur", help="ör. 'ie.IEType(tur)'")
    ap.add_argument("--yontem", default="", help="virgüllü izinli yöntemler (boş: hepsi)")
    ap.add_argument("--sure", type=int, default=60, help="her tur için fuzz süresi (sn)")
    ap.add_argument("--tur-sayisi", type=int, default=8)
    ap.add_argument("--cikti", default=None)
    a = ap.parse_args()
    r = tara(a.modul, a.surum, a.paket, a.alici, a.kurucu, a.tur_ifadesi,
             [x for x in a.yontem.split(",") if x], a.sure, a.tur_sayisi, a.yerel)
    s = json.dumps(r, ensure_ascii=False, indent=1)
    if a.cikti:
        open(a.cikti, "w").write(s)
    print(s)


if __name__ == "__main__":
    main()
