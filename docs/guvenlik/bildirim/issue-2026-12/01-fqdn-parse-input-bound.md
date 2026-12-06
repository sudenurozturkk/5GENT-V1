# Issue 1 — ogs_fqdn_parse(): one-octet read past the input

**Title:** `[Bug]: ogs_fqdn_parse() can read one octet past the input when the last label length is the final octet`

### Open5GS Release, Revision, or Tag
v2.8.0-545-g768177252 (main, 2026-12-03). The function is unchanged since at least v2.7.x.

### Steps to reproduce
1. Build with `-Db_sanitize=address`.
2. Call `ogs_fqdn_parse(dst, src, length)` with a label-encoded name in which a label ends with exactly one octet of input left, and
   that last octet is a label length of 1. Example shapes: `01 xx 01`, or `00 01`.
3. In a network path this is reachable wherever a peer-supplied FQDN / DNN / APN is decoded:
   - NAS DNN / APN (`lib/nas/5gs/ies.c`, `lib/nas/eps/ies.c`);
   - GTPv1 APN (`lib/gtp/v1/types.c`);
   - GTPv2 APN (`src/smf/context.c`, `src/sgwc/s11-handler.c`);
   - PFCP Network Instance / APN-DNN / Node ID (`lib/pfcp/handler.c`, `lib/pfcp/util.c`, `src/upf/n4-handler.c`).

### Logs
ASan, with a heap buffer sized exactly to `length`:
`heap-buffer-overflow ... READ of size 1` in `ogs_fqdn_parse` (`lib/proto/types.c`). Full trace available on request.

### Expected behaviour
`ogs_fqdn_parse()` never reads `src` beyond `length` and returns `-EINVAL` for a label that does not fit in the input.

### Observed Behaviour
- **Mechanism:** the bound check uses the output offset `j` (`j + len + 1 > length`). The separator `'.'` is not written when exactly
  one octet of input remains, so `j` falls behind the input offset `i`. That last octet is then read as a label length; a length of 1
  passes the check, and `memcpy(&dst[j], &src[i], len)` reads one octet past `src`.
- **Size:** an exhaustive check of all inputs of up to 5 octets with label lengths 0–5 found 400 such inputs, all overreading by
  exactly 1 octet.
- **Impact:** on the PFCP N4 path we tested, the extra octet stayed inside the receive buffer and the session was accepted (no crash).
  We consider it low severity.

### eNodeB/gNodeB
N/A (found by fuzzing the library function and via PFCP to the UPF).

### UE Models and versions
N/A

---

## PR
**Title:** `proto: bound the input offset in ogs_fqdn_parse()`

**Body:**
`ogs_fqdn_parse()` only checks the output offset (`j + len + 1 > length`). When a label ends with exactly one input octet left, the
`'.'` is not written, `j` lags `i`, and the next label length of 1 passes the check, so the copy reads one octet past `src`. Also check
the input offset (`i + len > length`). Valid encodings parse exactly as before.

Fixes #5233.

**Patch:** `01-fqdn-parse-input-bound.patch` (lib/proto/types.c, +8/−3)
