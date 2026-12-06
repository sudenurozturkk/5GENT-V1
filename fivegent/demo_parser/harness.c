/*
 * harness.c — parse_tlv için en küçük libFuzzer harness'i.
 *
 * 5GENT hat bileşeni [2] (Harness Üreten Ajan) tarafından üretilecek
 * harness'in elle yazılmış referans örneğidir. Gerçek hatta bu dosyayı
 * ajan, hedef fonksiyonun imzasını okuyup otomatik üretir (OSS-Fuzz-Gen
 * deseni). Burada mekaniği göstermek için elle yazıldı.
 *
 * Derleme: clang -g -O1 -fsanitize=address,fuzzer harness.c tlv_parser.c
 */
#include <stdint.h>
#include <stddef.h>

int parse_tlv(const uint8_t *data, size_t size);

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
    parse_tlv(data, size);
    return 0;
}
