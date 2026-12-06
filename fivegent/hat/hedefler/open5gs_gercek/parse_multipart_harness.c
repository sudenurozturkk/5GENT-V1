/*
 * parse_multipart_harness.c — 5GENT libFuzzer/ASan harness'i
 * GERÇEK Open5GS SBI multipart ayrıştırıcısı için.
 * ==================================================================
 *
 * NE DERLENİR (iki kip, derleme-zamanı seçimi):
 *   (varsayılan)       YAMASIZ geri çağrımlar — Open5GS commit d919b274^
 *                      (v2.4.0 ÖNCESİ): part[num_of_part]'a SINIR DENETİMSİZ
 *                      yazım. 8'den fazla multipart bölümü -> part[8..]
 *                      taşması = ASan stack-buffer-overflow WRITE.
 *   -DFIVEGENT_YAMALI    YAMALI geri çağrımlar — Open5GS v2.7.2
 *                      ("#1247 Overflow" guard'ları): num_of_part < 8
 *                      denetimi -> taşma YOK. Regresyon ayracı.
 *
 * KAYNAK SADAKATİ (bkz. README.md):
 *   - multipart_parser.c/.h: open5gs_kaynak/ altında, Open5GS'ten BİRE BİR
 *     (yalnız #include "ogs-core.h" satırı ogs_shim.h ile değişti).
 *   - Aşağıdaki on_header_field/on_header_value/on_part_data/on_part_data_end
 *     geri çağrımları Open5GS message.c'ten BİRE BİR alınmıştır:
 *       * YAMASIZ kip: commit d919b274^ (6a6f2147, 2021-11-16) lib/sbi/message.c
 *       * YAMALI kip:  tag v2.7.2 (43fa485) lib/sbi/message.c
 *   - parse_multipart DRIVER'ı: sınır (boundary) çıkarımı + parser init +
 *     execute Open5GS'ten alınmıştır. Zafiyet execute SIRASINDA (geri
 *     çağrımlarda) tetiklenir; bu yüzden parse_json/pkbuf KUYRUĞU harness'te
 *     KISALTILMIŞTIR (ogs-sbi mesaj yapısı gerektirir, taşmadan sonra gelir).
 *     Kısaltılan kısım aşağıda "5GENT: kuyruk kısaltıldı" ile işaretli.
 *
 * DÜRÜST SINIR: message.c'te `multipart_parser_data_t data;` bir YIĞIN
 * (stack) yerelidir; dolayısıyla taşma ASan'da stack-buffer-overflow olarak
 * görünür. CVE-2026-116543 etiketi "heap OOB write" der — o AYRI bir
 * defekttir (bkz. README.md "sürüm haritası düzeltmesi"); burada yeniden
 * üretilen, part[8] taşması = #1247 sınıfıdır (yamalandı: v2.4.0, 2021).
 */

#include "ogs_shim.h"
#include <strings.h>   /* strcasecmp */
#include "open5gs_kaynak/multipart_parser.h"

static int ogs_strcasecmp_shim(const char *a, const char *b);  /* ileri bildirim */

/* parse_multipart imzası için asgari ogs-sbi tip taslakları (yalnız driver) */
typedef struct {
    char   *content;
    int     content_length;
} ogs_sbi_http_message_t;
typedef struct { int unused; } ogs_sbi_message_t;

/* parse_json KUYRUĞU kısaltıldığı için stub (çağrılmaz; yalnız derlensin) */
static int parse_json(ogs_sbi_message_t *m, char *ct, char *c)
{ (void)m; (void)ct; (void)c; return OGS_OK; }

/* ===== GERÇEK geri çağrımlar (Open5GS message.c, bire bir) ===== */

typedef struct multipart_parser_data_s {
    int num_of_part;
    struct {
        char *content_type;
        char *content_id;
        char *content;
        size_t content_length;
    } part[OGS_SBI_MAX_NUM_OF_PART];      /* sabit 8 slot */

    char *header_field;
} multipart_parser_data_t;

static int on_header_field(
        multipart_parser *parser, const char *at, size_t length)
{
    multipart_parser_data_t *data = NULL;
    ogs_assert(parser);
    data = multipart_parser_get_data(parser);
    ogs_assert(data);

    if (at && length) {
        if (data->header_field)
            ogs_free(data->header_field);
        data->header_field = ogs_strndup(at, length);
        ogs_assert(data->header_field);
    }
    return 0;
}

static int on_header_value(
        multipart_parser *parser, const char *at, size_t length)
{
    multipart_parser_data_t *data = NULL;
    ogs_assert(parser);
    data = multipart_parser_get_data(parser);
    ogs_assert(data);

#ifdef FIVEGENT_YAMALI
    /* --- v2.7.2 (yamalı): num_of_part < MAX guard --- */
    if (data->num_of_part < OGS_SBI_MAX_NUM_OF_PART && at && length) {
        if (!ogs_strcasecmp_shim(data->header_field, OGS_SBI_CONTENT_TYPE)) {
            ogs_assert(data->part[data->num_of_part].content_type == NULL);
            data->part[data->num_of_part].content_type = ogs_strndup(at, length);
            ogs_assert(data->part[data->num_of_part].content_type);
        } else if (!ogs_strcasecmp_shim(data->header_field, OGS_SBI_CONTENT_ID)) {
            ogs_assert(data->part[data->num_of_part].content_id == NULL);
            data->part[data->num_of_part].content_id = ogs_strndup(at, length);
            ogs_assert(data->part[data->num_of_part].content_id);
        } else {
            ogs_error("Unknown header field [%s]", data->header_field);
        }
    }
#else
    /* --- d919b274^ (YAMASIZ): guard YOK -> part[num_of_part] sınır denetimsiz --- */
    if (at && length) {
        SWITCH(data->header_field)
        CASE(OGS_SBI_CONTENT_TYPE)
            if (data->part[data->num_of_part].content_type)
                ogs_free(data->part[data->num_of_part].content_type);
            data->part[data->num_of_part].content_type = ogs_strndup(at, length);
            ogs_assert(data->part[data->num_of_part].content_type);
            break;
        CASE(OGS_SBI_CONTENT_ID)
            if (data->part[data->num_of_part].content_id)
                ogs_free(data->part[data->num_of_part].content_id);
            data->part[data->num_of_part].content_id = ogs_strndup(at, length);
            ogs_assert(data->part[data->num_of_part].content_id);
            break;
        DEFAULT
            ogs_error("Unknown header field [%s]", data->header_field);
        END
    }
#endif
    return 0;
}

static int on_part_data(
        multipart_parser *parser, const char *at, size_t length)
{
    multipart_parser_data_t *data = NULL;
    ogs_assert(parser);
    data = multipart_parser_get_data(parser);
    ogs_assert(data);

#ifdef FIVEGENT_YAMALI
    if (data->num_of_part < OGS_SBI_MAX_NUM_OF_PART && at && length) {
#else
    if (at && length) {
#endif
        SWITCH(data->part[data->num_of_part].content_type)
        CASE(OGS_SBI_CONTENT_JSON_TYPE)
        CASE(OGS_SBI_CONTENT_5GNAS_TYPE)
        CASE(OGS_SBI_CONTENT_NGAP_TYPE)
            size_t offset = 0;
            if (data->part[data->num_of_part].content == NULL) {
                data->part[data->num_of_part].content_length = length;
                data->part[data->num_of_part].content =
                    (char *)ogs_malloc(length + 1);
                ogs_assert(data->part[data->num_of_part].content);
            } else {
                offset = data->part[data->num_of_part].content_length;
                if ((data->part[data->num_of_part].content_length + length) >
                        OGS_HUGE_LEN) {
                    ogs_error("Overflow length");
                    ogs_assert_if_reached();
                    return 0;
                }
                data->part[data->num_of_part].content_length += length;
                data->part[data->num_of_part].content = (char *)ogs_realloc(
                    data->part[data->num_of_part].content,
                    data->part[data->num_of_part].content_length + 1);
                ogs_assert(data->part[data->num_of_part].content);
            }
            memcpy(data->part[data->num_of_part].content + offset, at, length);
            data->part[data->num_of_part].content[
                data->part[data->num_of_part].content_length] = 0;
            break;
        DEFAULT
            ogs_error("Unknown content_type");
        END
    }
    return 0;
}

static int on_part_data_end(multipart_parser *parser)
{
    multipart_parser_data_t *data = NULL;
    ogs_assert(parser);
    data = multipart_parser_get_data(parser);
    ogs_assert(data);

#ifdef FIVEGENT_YAMALI
    if (data->num_of_part < OGS_SBI_MAX_NUM_OF_PART) {
        data->num_of_part++;
    }
#else
    data->num_of_part++;   /* YAMASIZ: koşulsuz artış -> part[] indeksi taşar */
#endif
    return 0;
}

/* ogs_strcasecmp gerçek ogs'te var; yamalı kip için ince sarmalayıcı */
static int ogs_strcasecmp_shim(const char *a, const char *b)
{
    if (!a || !b) return 1;
    return strcasecmp(a, b);
}

/* ===== parse_multipart DRIVER (Open5GS message.c; kuyruk kısaltıldı) ===== */
static int parse_multipart(
        ogs_sbi_message_t *message, ogs_sbi_http_message_t *http)
{
    char *boundary = NULL;
    int i;
    multipart_parser_settings settings;
    multipart_parser_data_t data;
    multipart_parser *parser = NULL;

    ogs_assert(message);
    ogs_assert(http);

    memset(&settings, 0, sizeof(settings));
    settings.on_header_field = &on_header_field;
    settings.on_header_value = &on_header_value;
    settings.on_part_data = &on_part_data;
    settings.on_part_data_end = &on_part_data_end;

    /* sınır (boundary) çıkarımı — Open5GS'ten bire bir (d919b274^ sürümü) */
    for (i = 0; i < http->content_length; i++) {
        if (http->content[i] == '\r' && http->content[i+1] == '\n')
            break;
    }
    if (i >= http->content_length) {
        ogs_error("Invalid HTTP content");
        return OGS_ERROR;
    }
    boundary = ogs_strndup(http->content, i);
    ogs_assert(boundary);

    parser = multipart_parser_init(boundary, &settings);
    ogs_assert(parser);

    memset(&data, 0, sizeof(data));
    multipart_parser_set_data(parser, &data);
    /* ZAFİYET burada tetiklenir (geri çağrımlar part[]'a yazar) */
    multipart_parser_execute(parser, http->content, http->content_length);

    multipart_parser_free(parser);
    ogs_free(boundary);

    /* 5GENT: kuyruk kısaltıldı — Open5GS burada parse_json + ogs_pkbuf ile
     * message->part[] doldurur (ogs-sbi gerektirir). Taşma EXECUTE sırasında
     * olur; kuyruğa yamalı kipte ulaşılır. Burada yalnız ayrılan belleği
     * dürüstçe serbest bırakıyoruz (num_of_part yamalı kipte <=8). */
    {
        int n = data.num_of_part;
        if (n > OGS_SBI_MAX_NUM_OF_PART) n = OGS_SBI_MAX_NUM_OF_PART;
        for (i = 0; i < n; i++) {
            if (data.part[i].content_id)   ogs_free(data.part[i].content_id);
            if (data.part[i].content_type) ogs_free(data.part[i].content_type);
            if (data.part[i].content)      ogs_free(data.part[i].content);
            (void)parse_json; /* stub referansı */
        }
        if (data.header_field) ogs_free(data.header_field);
    }
    return data.num_of_part;
}

/* ===== libFuzzer giriş noktası ===== */
int LLVMFuzzerTestOneInput(const uint8_t *buf, size_t size)
{
    if (size < 2) return 0;                 /* content[i+1] okuması için asgari */
    /* içeriği ayrı bir ASan tamponuna kopyala: parser/driver sınır-dışı
     * okursa (content[i+1]) ASan yakalasın diye tam-boy tampon */
    char *content = (char *)malloc(size);
    if (!content) return 0;
    memcpy(content, buf, size);

    ogs_sbi_message_t message; message.unused = 0;
    ogs_sbi_http_message_t http;
    http.content = content;
    http.content_length = (int)size;

    (void)parse_multipart(&message, &http);

    free(content);
    return 0;
}

/* ===== bağımsız tekrar-oynatma (seed doğrulama): -DFIVEGENT_REPLAY ===== */
#ifdef FIVEGENT_REPLAY
#include <stdio.h>
int main(int argc, char **argv)
{
    if (argc < 2) { fprintf(stderr, "kullanım: %s <girdi>\n", argv[0]); return 2; }
    FILE *f = fopen(argv[1], "rb");
    if (!f) { perror("fopen"); return 2; }
    fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    char *b = (char *)malloc(n > 0 ? n : 1);
    size_t rd = fread(b, 1, n, f); fclose(f);
    char *content = (char *)malloc(rd);
    memcpy(content, b, rd); free(b);
    ogs_sbi_message_t message; message.unused = 0;
    ogs_sbi_http_message_t http; http.content = content; http.content_length = (int)rd;
    int parts = parse_multipart(&message, &http);
    fprintf(stderr, "[REPLAY] girdi=%zu bayt -> num_of_part=%d\n", rd, parts);
    free(content);
    return 0;
}
#endif
