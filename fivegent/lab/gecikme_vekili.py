#!/usr/bin/env python3
"""5GENT — seçici gecikme vekili: tek bir NF'nin SBI (HTTP/2 düz metin, TCP) bağlantısını sabit süre geciktirir.

NF'yi dondurmak (SIGSTOP) o NF'nin TÜM yanıtlarını durdurur; bu vekil yalnız seçilen NF'ye giden/gelen baytları, sırayı koruyarak,
`gecikme_ms` kadar geciktirir (yön başına). Kullanım: hedef NF gerçek adresinde dinler, NRF'ye vekilin adresini duyurur
(Open5GS: sbi.server[].advertise); öbür NF'ler vekile bağlanır. Yalnız lab'ın 127.0.0.x adresleri.

Komut satırı: python3 -m fivegent.lab.gecikme_vekili 127.0.0.105:7777 127.0.0.106:7777 5
"""
import collections
import socket
import sys
import threading
import time


class GecikmeVekili:
    def __init__(self, dinle, hedef, gecikme_ms):
        for adres in (dinle[0], hedef[0]):
            if not adres.startswith("127."):
                raise ValueError("yalnız döngü adresleri: %s" % adres)
        self.dinle, self.hedef, self.gecikme = dinle, hedef, gecikme_ms / 1000.0
        self.sk = None
        self._dur = threading.Event()
        self.baglanti = 0
        self.kes = 0.0          # sn; > 0 ise: istek iletildikten sonra bu süre içinde yanıt gelmezse bağlantı kapatılır
        self.kesilen = 0        # (yanıtı beklemeden kapanan istemci benzetimi; çalışırken değiştirilebilir)

    def baslat(self):
        self.sk = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sk.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sk.bind(self.dinle)
        self.sk.listen(64)
        self.sk.settimeout(0.3)
        threading.Thread(target=self._kabul, daemon=True).start()

    def durdur(self):
        self._dur.set()
        if self.sk:
            self.sk.close()

    def _kabul(self):
        while not self._dur.is_set():
            try:
                c, _ = self.sk.accept()
            except (socket.timeout, OSError):
                continue
            try:
                s = socket.create_connection(self.hedef, timeout=3)
            except OSError:
                c.close()
                continue
            self.baglanti += 1
            iz = {"istek": 0.0, "yanit": 0.0}
            threading.Thread(target=self._kesici, args=(c, s, iz), daemon=True).start()
            for a, b in ((c, s), (s, c)):
                a.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                kuyruk = collections.deque()
                threading.Thread(target=self._oku, args=(a, kuyruk, iz, "istek" if a is c else "yanit"), daemon=True).start()
                threading.Thread(target=self._yaz, args=(b, kuyruk), daemon=True).start()

    def _kesici(self, c, s, iz):
        while not self._dur.is_set():
            time.sleep(0.005)
            if c.fileno() < 0 or s.fileno() < 0:
                return
            if self.kes > 0 and iz["istek"] > iz["yanit"] and time.monotonic() - iz["istek"] > self.kes:
                self.kesilen += 1
                for x in (c, s):
                    try:
                        x.shutdown(socket.SHUT_RDWR)
                        x.close()
                    except OSError:
                        pass
                return

    def _oku(self, kaynak, kuyruk, iz=None, yon=""):
        while not self._dur.is_set():
            try:
                veri = kaynak.recv(65536)
            except OSError:
                veri = b""
            if iz is not None and (yon == "yanit" or len(veri) > 40):      # 40 bayt altı: HTTP/2 denetim çerçeveleri
                iz[yon] = time.monotonic()
            kuyruk.append((time.monotonic() + self.gecikme, veri))
            if not veri:
                return

    def _yaz(self, hedef, kuyruk):
        while not self._dur.is_set():
            if not kuyruk:
                time.sleep(0.0005)
                continue
            an, veri = kuyruk[0]
            bekle = an - time.monotonic()
            if bekle > 0:
                time.sleep(bekle)
            kuyruk.popleft()
            if not veri:
                try:
                    hedef.shutdown(socket.SHUT_WR)
                except OSError:
                    pass
                return
            try:
                hedef.sendall(veri)
            except OSError:
                return


def _adres(m):
    ip, port = m.rsplit(":", 1)
    return ip, int(port)


if __name__ == "__main__":
    v = GecikmeVekili(_adres(sys.argv[1]), _adres(sys.argv[2]), float(sys.argv[3]))
    v.baslat()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        v.durdur()
