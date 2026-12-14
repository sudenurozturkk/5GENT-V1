#!/usr/bin/env python3
"""go_cozucu_tarama: sarmalayıcı üretimi ve panik imzası ayrıştırma (çevrimdışı)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.lab import go_cozucu_tarama as g  # noqa: E402


def test_sarmalayici():
    s = g.sarmalayici("github.com/ornek/kutup", "ie", "*ie.IE", "ie.New({tur}, b)", "ie.IEType(tur)",
                      izinli=["FTEID"], bilinen=["45/QFI"])
    assert '"github.com/ornek/kutup/ie"' in s
    assert "reflect.TypeOf((*ie.IE)(nil))" in s
    assert "reflect.ValueOf(ie.New(ie.IEType(tur), b))" in s
    assert 'var izinli = map[string]bool{"FTEID": true}' in s
    assert 'var bilinen = map[string]bool{"45/QFI": true}' in s
    assert "{tur}" not in s


def test_imza():
    m = g._IMZA.search("    x_test.go:40: PANIK tur=45 yontem=QFI veri=3030: runtime error: index out of range [2] with length 2\n")
    assert m and m.group(1) == "45" and m.group(2) == "QFI" and m.group(3) == "3030"
    assert m.group(4).startswith("runtime error: index out of range")


if __name__ == "__main__":
    test_sarmalayici(); test_imza()
    print("go_cozucu_tarama: 2/2 geçti")
