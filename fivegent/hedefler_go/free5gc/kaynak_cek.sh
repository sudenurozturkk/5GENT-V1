#!/usr/bin/env bash
# free5GC hedeflerini surumler.json'daki SABİT commit'lerle çeker ve Go bağımlılıklarını modül önbelleğine indirir.
# Kaynak depoya KONMAZ; varsayılan hedef dizini /tmp/hedefler (profiller/free5gc-*.json bu yolu kullanır).
# Kullanım: bash fivegent/hedefler_go/free5gc/kaynak_cek.sh [HEDEF_DIZIN]
# Gereken: git, go (GOTOOLCHAIN=go1.26.2 araç zincirini indirebilmesi için Go modül vekiline erişim).
set -euo pipefail
HEDEF="${1:-/tmp/hedefler}"
export GOTOOLCHAIN="${GOTOOLCHAIN:-go1.26.2}"
mkdir -p "$HEDEF"

cek() {   # cek <dizin> <url> <commit>
  local d="$HEDEF/$1" url="$2" c="$3"
  if [ -d "$d/.git" ] && [ "$(git -C "$d" rev-parse HEAD 2>/dev/null)" = "$c" ]; then
    echo "[var] $1 $c"; return
  fi
  rm -rf "$d"; mkdir -p "$d"
  git -C "$d" init -q
  if ! git -C "$d" fetch -q --depth 1 "$url" "$c" 2>/dev/null; then
    git -C "$d" fetch -q "$url"            # bazı sunucular commit ile sığ çekmeye izin vermez
  fi
  git -C "$d" -c advice.detachedHead=false checkout -q "$c"
  echo "[çekildi] $1 $(git -C "$d" rev-parse HEAD)"
}

cek free5gc-nas  https://github.com/free5gc/nas    ce9d4b4139dd7cf9a697a43490e637dcbcb82cf8
cek free5gc-ngap https://github.com/free5gc/ngap   7c6125004f5fa914412a4a87de3d48f0ca2ab1c8
cek go-pfcp      https://github.com/wmnsk/go-pfcp  837df543086816a27023644f27c1a31e1c0d371e
cek free5gc-amf  https://github.com/free5gc/amf    9fc0ac3f7f178136266896ab41c2b5206af19943
cek free5gc-smf  https://github.com/free5gc/smf    1c9d7662fb51de39df0591bad9c609ac85fec64d
cek free5gc-upf  https://github.com/free5gc/go-upf 616a4ff6cbd2e7de2bccd39399f37425f373bcc8

# Yalıtılmış koşumlarda ağ yoktur (GOPROXY=off): bağımlılıklar şimdi önbelleğe alınır.
for d in free5gc-nas free5gc-ngap go-pfcp free5gc-amf free5gc-smf free5gc-upf; do
  (cd "$HEDEF/$d" && go mod download) && echo "[modüller] $d"
done
go version
