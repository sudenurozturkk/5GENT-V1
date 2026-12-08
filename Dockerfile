# 5GENT — yeniden üretilebilir ortam (Ubuntu 24.04).
#
# Yapı:   docker build -t fivegent:0.1.0 .
# Hızlı testler:
#   docker run --rm fivegent:0.1.0
# Yalıtım NOTU: 5GENT model üretimli kodu bubblewrap ile yalıtır. bubblewrap kapsayıcı
# içinde kullanıcı ad alanı açabilmelidir; varsayılan Docker seccomp/AppArmor profili
# bunu çoğu zaman engeller ve 5GENT o durumda model kodunu ÇALIŞTIRMAZ (fail-closed).
# Tam yalıtımla koşmak için örnek:
#   docker run --rm --security-opt seccomp=unconfined --security-opt apparmor=unconfined fivegent:0.1.0
# Bu bayraklar kapsayıcının ana makineye karşı yalıtımını zayıflatır; yalnız güvendiğiniz
# bir makinede, yalnız açık kaynak hedeflerle kullanın.
FROM ubuntu:24.04

WORKDIR /opt/fivegent
COPY scripts/sistem_paketleri.sh scripts/
RUN bash scripts/sistem_paketleri.sh && rm -rf /var/lib/apt/lists/*

# Kurumsal/vekil sunucu CA'sı gerekiyorsa (isteğe bağlı):
#   docker build --secret id=ek_ca,src=/yol/ca.crt -t fivegent:0.1.0 .
RUN --mount=type=secret,id=ek_ca,required=false \
    if [ -f /run/secrets/ek_ca ]; then cp /run/secrets/ek_ca /usr/local/share/ca-certificates/ek_ca.crt && update-ca-certificates; fi
ENV PIP_CERT=/etc/ssl/certs/ca-certificates.crt

COPY . .
RUN useradd -m fivegent && chown -R fivegent /opt/fivegent
USER fivegent
RUN python3 -m venv .venv && .venv/bin/pip install -q -e ".[gelistirme]"
ENV PATH=/opt/fivegent/.venv/bin:$PATH

CMD ["python3", "scripts/testleri_kos.py"]
