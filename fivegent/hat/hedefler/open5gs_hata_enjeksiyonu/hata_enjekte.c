/*
 * 5GENT hata enjeksiyonu shim'i (LD_PRELOAD).
 *
 * Neden: 23 Kasım'da bulunan gerçek UAF (ogs_sock_socket) bir HATA YOLUNDA
 * yaşıyordu: socket() başarısız olunca. Girdi fuzzing'i (OSS-Fuzz dahil)
 * sistem çağrısı hatalarını hiç üretmez, bu yollar karanlıkta kalır.
 *
 * Ne yapar: FI_FUNC adlı fonksiyonun FI_NTH'inci çağrısını -1 / FI_ERRNO
 * ile başarısız yapar. FI_FUNC verilmezse yalnız sayar; FI_COUNT_OUT
 * dosyasına çıkışta "fonksiyon sayı" satırları yazar.
 *
 * Kapsam: yalnız yerel, izole sandbox'ta, kendi derlediğimiz açık kaynak
 * Open5GS ikilileri üzerinde. Ağa veya başka sisteme dokunmaz.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <netdb.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

enum { F_SOCKET, F_BIND, F_LISTEN, F_CONNECT, F_SETSOCKOPT, F_ACCEPT4,
       F_GETADDRINFO, F_PTHREAD_CREATE, F_SENDMSG, F_SENDTO, F_N };
static const char *ADLAR[F_N] = { "socket", "bind", "listen", "connect",
    "setsockopt", "accept4", "getaddrinfo", "pthread_create", "sendmsg",
    "sendto" };
static atomic_long sayac[F_N];
static int hedef = -1;
static long nth = 0;
static int hata = EMFILE;

__attribute__((constructor)) static void kur(void) {
    const char *f = getenv("FI_FUNC");
    if (f) for (int i = 0; i < F_N; i++) if (!strcmp(f, ADLAR[i])) hedef = i;
    const char *n = getenv("FI_NTH"); if (n) nth = atol(n);
    const char *e = getenv("FI_ERRNO"); if (e) hata = atoi(e);
}

__attribute__((destructor)) static void yaz(void) {
    const char *o = getenv("FI_COUNT_OUT");
    if (!o) return;
    long top = 0;
    for (int i = 0; i < F_N; i++) top += sayac[i];
    if (top == 0) return;          /* sarmalayıcı süreçler (timeout vb.) üstüne yazmasın */
    FILE *fp = fopen(o, "w");
    if (!fp) return;
    for (int i = 0; i < F_N; i++) fprintf(fp, "%s %ld\n", ADLAR[i], (long)sayac[i]);
    fclose(fp);
}

/* çağrı sayısını artır; bu çağrı enjekte edilecekse 1 döner */
static int vur(int i) {
    long k = atomic_fetch_add(&sayac[i], 1) + 1;
    if (i == hedef && k == nth) {
        fprintf(stderr, "[hata_enjekte] %s cagrisi #%ld basarisiz yapildi (errno=%d)\n",
                ADLAR[i], k, hata);
        return 1;
    }
    return 0;
}

#define GERCEK(ad) static __typeof__(&ad) gercek_##ad; \
    if (!gercek_##ad) gercek_##ad = (__typeof__(&ad))dlsym(RTLD_NEXT, #ad)

int socket(int d, int t, int p) {
    GERCEK(socket);
    if (vur(F_SOCKET)) { errno = hata; return -1; }
    return gercek_socket(d, t, p);
}
int bind(int s, const struct sockaddr *a, socklen_t l) {
    GERCEK(bind);
    if (vur(F_BIND)) { errno = EADDRINUSE; return -1; }
    return gercek_bind(s, a, l);
}
int listen(int s, int b) {
    GERCEK(listen);
    if (vur(F_LISTEN)) { errno = hata; return -1; }
    return gercek_listen(s, b);
}
int connect(int s, const struct sockaddr *a, socklen_t l) {
    GERCEK(connect);
    if (vur(F_CONNECT)) { errno = ECONNREFUSED; return -1; }
    return gercek_connect(s, a, l);
}
int setsockopt(int s, int lv, int on, const void *v, socklen_t l) {
    GERCEK(setsockopt);
    if (vur(F_SETSOCKOPT)) { errno = EINVAL; return -1; }
    return gercek_setsockopt(s, lv, on, v, l);
}
int accept4(int s, struct sockaddr *a, socklen_t *l, int f) {
    GERCEK(accept4);
    if (vur(F_ACCEPT4)) { errno = hata; return -1; }
    return gercek_accept4(s, a, l, f);
}
int getaddrinfo(const char *n, const char *sv, const struct addrinfo *h, struct addrinfo **r) {
    GERCEK(getaddrinfo);
    if (vur(F_GETADDRINFO)) return EAI_MEMORY;
    return gercek_getaddrinfo(n, sv, h, r);
}
int pthread_create(pthread_t *t, const pthread_attr_t *a, void *(*f)(void *), void *arg) {
    GERCEK(pthread_create);
    if (vur(F_PTHREAD_CREATE)) return EAGAIN;
    return gercek_pthread_create(t, a, f, arg);
}
ssize_t sendmsg(int s, const struct msghdr *m, int f) {
    GERCEK(sendmsg);
    if (vur(F_SENDMSG)) { errno = ENOBUFS; return -1; }
    return gercek_sendmsg(s, m, f);
}
ssize_t sendto(int s, const void *b, size_t n, int f, const struct sockaddr *a, socklen_t l) {
    GERCEK(sendto);
    if (vur(F_SENDTO)) { errno = ENOBUFS; return -1; }
    return gercek_sendto(s, b, n, f, a, l);
}
