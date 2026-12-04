/*
 * 5GENT — Diameter mesaj harness'i (freeDiameter + Open5GS 3GPP sözlükleri).
 *
 * Neden: freeDiameter'ın OSS-Fuzz projesi yok, Open5GS'te de Diameter için
 * harness yok; oysa 2026 düzeltmelerinin önemli bir kısmı HSS/PCRF'deki AVP
 * işleme hatalarıydı. Tehdit modeli: S6a/Gx/Rx/Cx/SWx üzerinden kötü niyetli
 * bir Diameter eşi (ör. dolaşım/IPX ortağı) rastgele bir mesaj gönderir.
 *
 * Kapsanan yüzey (bir eşin gönderdiği her mesajın geçtiği yol):
 *   fd_msg_parse_buffer -> fd_msg_parse_dict (3GPP sözlükleriyle, gruplu AVP
 *   özyinelemesi dahil) -> fd_msg_parse_rules (ABNF kuralları) ->
 *   fd_msg_dump_full (Open5GS'in loglamada kullandığı döküm yolu).
 *
 * Girdi tam boyutlu malloc'a kopyalanır: girdiyi aşan her okuma ASan'a
 * görünür (bkz. tarihi küme: büyük tampona kopyalama kör noktası).
 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sanitizer/lsan_interface.h>

#include "fuzzing.h"
#include "ogs-diameter-common.h"
#include "ogs-diameter-s6a.h"
#include "ogs-diameter-gx.h"
#include "ogs-diameter-gy.h"
#include "ogs-diameter-rx.h"
#include "ogs-diameter-cx.h"
#include "ogs-diameter-swx.h"
#include "ogs-diameter-s6b.h"
#include "ogs-diameter-s13.h"

#define kMinInputLength 20      /* Diameter başlığı */
#define kMaxInputLength 65536

static int hazir = 0;

static void kur(void)
{
    if (hazir)
        return;
    /* Tek seferlik başlatma ayırmaları (yapılandırma ayrıştırma, gnutls
     * sertifika listesi, sözlük eklentilerinin ad kopyaları) süreç boyunca
     * yaşar ve serbest bırakılmaz; LeakSanitizer bunları girdiden bağımsız
     * sahte sızıntı sayar (26 Kasım: cer tohumu tek başına 8192+ bayt).
     * Yalnız başlatmada kapatılır; girdi yolundaki sızıntılar
     * (fd_msg_* — HSS/PCRF'de bellek büyütme/DoS) izlenmeye devam eder. */
    __lsan_disable();
    initialize();
    ogs_log_install_domain(&__ogs_diam_domain, "diam", OGS_LOG_NONE);
    if (fd_core_initialize() != 0)
        abort();
    /* 3GPP sözlük eklentileri (dict_dcca_3gpp vb.) yapılandırmadan yüklenir;
     * yol FIVEGENT_FD_CONF ortam değişkeniyle verilir. */
    if (!getenv("FIVEGENT_FD_CONF") ||
        fd_core_parseconf(getenv("FIVEGENT_FD_CONF")) != 0)
        abort();
    if (ogs_diam_message_init() != 0)
        abort();
    /* Arayüz sözlükleri: HSS (S6a, Cx, SWx), PCRF/PCF (Gx, Rx), OCS (Gy),
     * EIR (S13), AAA (S6b). */
    if (ogs_diam_s6a_init() != 0 || ogs_diam_gx_init() != 0 ||
        ogs_diam_gy_init() != 0 || ogs_diam_rx_init() != 0 ||
        ogs_diam_cx_init() != 0 || ogs_diam_swx_init() != 0 ||
        ogs_diam_s6b_init() != 0 || ogs_diam_s13_init() != 0)
        abort();
    /* freeDiameter her geçersiz girdide log basar; disk/hız için kapat. */
    fd_g_debug_lvl = FD_LOG_FATAL;
    __lsan_enable();
    hazir = 1;
}

int LLVMFuzzerTestOneInput(const uint8_t *Data, size_t Size)
{
    uint8_t *buf;
    struct msg *msg = NULL;
    struct fd_pei pei;
    char *dokum = NULL;
    size_t dokum_len = 0;

    if (Size < kMinInputLength || Size > kMaxInputLength)
        return 0;
    kur();

    buf = malloc(Size);
    if (!buf)
        return 0;
    memcpy(buf, Data, Size);

    /* Başarıda tamponun sahibi mesaj olur (*buf = NULL); hatada bizde kalır. */
    if (fd_msg_parse_buffer(&buf, Size, &msg) != 0) {
        free(buf);
        return 0;
    }

    /* Hata bilgisi (pei): ayrıştırıcı "eksik/fazla AVP" için bir AVP nesnesi
     * üretip pei_avp_free=1 yapar; sahibi çağıran taraftır
     * (bkz. libfdcore/messages.c:457). Serbest bırakmazsak LeakSanitizer
     * sahte sızıntı bildirir (26 Kasım ilk koşumda gözlendi; kütüphane
     * hatası değil, harness hatasıydı). */
    memset(&pei, 0, sizeof(pei));
    if (fd_msg_parse_dict(msg, fd_g_config->cnf_dict, &pei) == 0) {
        memset(&pei, 0, sizeof(pei));
        fd_msg_parse_rules(msg, fd_g_config->cnf_dict, &pei);
    }
    if (pei.pei_avp_free && pei.pei_avp)
        fd_msg_free(pei.pei_avp);

    fd_msg_dump_full(&dokum, &dokum_len, NULL, msg, fd_g_config->cnf_dict, 0, 1);
    free(dokum);

    fd_msg_free(msg);
    return 0;
}
