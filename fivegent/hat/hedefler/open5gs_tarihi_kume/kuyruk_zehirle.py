import sys
for p in sys.argv[1:]:
    s = open(p).read()
    if "FIVEGENT_KUYRUK" in s: continue
    s = s.replace('#include "fuzzing.h"', '#include "fuzzing.h"\n#include <sanitizer/asan_interface.h>\n/* 5GENT: girdinin sonrasındaki kullanılmayan tampon kuyruğu ASan\'a zehirli\n * gösterilir; girdiyi aşan okumalar artık görünür (FIVEGENT_KUYRUK). */', 1)
    s = s.replace("ogs_pkbuf_put_data(pkbuf, Data, Size);", "ogs_pkbuf_put_data(pkbuf, Data, Size);\n    ASAN_POISON_MEMORY_REGION(pkbuf->tail, pkbuf->end - pkbuf->tail);", 1)
    s = s.replace("ogs_pkbuf_put_data(pkbuf, Data + 1, Size - 1);", "ogs_pkbuf_put_data(pkbuf, Data + 1, Size - 1);\n    ASAN_POISON_MEMORY_REGION(pkbuf->tail, pkbuf->end - pkbuf->tail);", 1)
    s = s.replace("    ogs_pkbuf_free(pkbuf);", "    ASAN_UNPOISON_MEMORY_REGION(pkbuf->head, pkbuf->end - pkbuf->head);\n    ogs_pkbuf_free(pkbuf);")
    open(p, "w").write(s); print("yamalandi", p, s.count("ASAN_"))
