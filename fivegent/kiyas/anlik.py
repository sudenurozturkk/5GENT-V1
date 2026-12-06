#!/usr/bin/env python3
"""5GENT-Bench anlık görüntü kurucu: bir Open5GS sürümünü (.git OLMADAN, `git archive` ile) çıkarır ve yalnız ASan+UBSan'lı
UPF'i derler. Kör denemede ajan bu ağacın kaynağını okur; sürüm geçmişi ve gelecekteki düzeltmeler ağaçta bulunmaz.
Kullanım (kütüphane): kur(depo, rev, kok) -> {"kaynak", "insa", "upf"}
"""
import os
import shutil
import subprocess
import sys

C_ARGS = ("-fsanitize=fuzzer-no-link -fno-sanitize=alignment,function -fno-sanitize-recover=undefined "
          "-Wno-error=compound-token-split-by-macro -Wno-compound-token-split-by-macro -g -O1")


def kur(depo, rev, kok, alt=("freeDiameter", "prometheus-client-c"), gunluk=None, kapsam=False):
    """kapsam=True: aynı kaynaktan ayrı bir derleme (insa_kapsam) — ASan+UBSan + clang kaynak tabanlı kapsam ölçümü."""
    hedef = os.path.join(kok, rev[:10])
    kaynak, insa = os.path.join(hedef, "kaynak"), os.path.join(hedef, "insa_kapsam" if kapsam else "insa")
    upf = os.path.join(insa, "src", "upf", "open5gs-upfd")
    if os.path.exists(upf):
        return {"kaynak": kaynak, "insa": insa, "upf": upf, "onbellek": True}
    if not os.path.isfile(os.path.join(kaynak, "meson.build")):
        shutil.rmtree(hedef, ignore_errors=True)
        os.makedirs(kaynak)
        a = subprocess.Popen(["git", "-C", depo, "archive", rev], stdout=subprocess.PIPE)
        subprocess.run(["tar", "-x", "-C", kaynak], stdin=a.stdout, check=True)
        a.wait()
    shutil.rmtree(insa, ignore_errors=True)
    g = open(gunluk or os.path.join(hedef, "kurulum%s.log" % ("_kapsam" if kapsam else "")), "w")
    for s in alt:                                   # alt projeler (arşivde yok) çalışan ağaçtan kopyalanır
        k = os.path.join(depo, "subprojects", s)
        if os.path.isdir(k) and not os.path.isdir(os.path.join(kaynak, "subprojects", s)):
            shutil.copytree(k, os.path.join(kaynak, "subprojects", s))
    env = dict(os.environ, CC="clang", CXX="clang++")
    # Not: sürekli kip (-runtime-counter-relocation, %c) Open5GS'in paylaşımlı kitaplıklarıyla çalışmıyor
    # ("__llvm_profile_counter_bias is undefined", 28 Kasım ölçümü); statik derlemede de sayaçlar sıfır çıktı. Bu yüzden
    # her modül çıkışta kendi .profraw'ını yazar (%m). Sınır: sanitizer'ın öldürdüğü süreç profil YAZMAZ (temiz koşumlar ölçülür).
    ek = " -fprofile-instr-generate -fcoverage-mapping" if kapsam else ""
    r = subprocess.run(["meson", "setup", insa, "-Dfuzzing=true", "-Dlib_fuzzing_engine=-fsanitize=fuzzer",
                        "-Db_sanitize=address,undefined", "-Db_lundef=false", "-Dbuildtype=debug", "-Dc_args=" + C_ARGS + ek]
                       # upfd C++ bağlayıcısıyla bağlanır (libtins): cpp_link_args olmadan çalıştırılabilirin sayaçları yazılmaz
                       + (["-Dc_link_args=-fprofile-instr-generate", "-Dcpp_link_args=-fprofile-instr-generate"] if kapsam else []),
                       cwd=kaynak, stdout=g, stderr=subprocess.STDOUT, env=env)
    if r.returncode != 0:
        return {"hata": "meson setup başarısız", "gunluk": g.name}
    r = subprocess.run(["ninja", "-C", insa, "-j3", "src/upf/open5gs-upfd"], stdout=g, stderr=subprocess.STDOUT, env=env)
    if r.returncode != 0 or not os.path.exists(upf):
        return {"hata": "UPF derlenemedi", "gunluk": g.name}
    return {"kaynak": kaynak, "insa": insa, "upf": upf, "onbellek": False}


if __name__ == "__main__":
    import json
    print(json.dumps(kur(sys.argv[1], sys.argv[2], sys.argv[3]), ensure_ascii=False))
