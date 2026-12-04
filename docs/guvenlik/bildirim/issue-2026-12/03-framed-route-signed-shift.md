# Issue 3 — UPF framed-route trie: `1 << 31` signed shift (UB)

**Title:** `[Bug]: UPF framed-route trie uses (1 << bit) with bit = 31 (signed shift overflow, UB)`

### Open5GS Release, Revision, or Tag
v2.8.0-545-g768177252 (main, 2026-12-03).

### Steps to reproduce
1. Build the UPF with `-Db_sanitize=undefined` (with `-fno-sanitize-recover`).
2. Establish a PFCP session whose Create PDR carries one IPv4 Framed-Route (for example `10.0.0.0/8`).
3. `add_framed_route_to_trie()` evaluates `(1 << bit)` with `bit = 31`. The same expression exists in:
   - `free_framed_route_from_trie()`;
   - the lookups `upf_sess_find_by_ipv4()` and `upf_sess_find_by_ipv6()`, which run for user-plane packets once any framed route
     exists.

### Logs
UBSan: `src/upf/context.c:641: runtime error: left shift of 1 by 31 places cannot be represented in type 'int'` (line from
2fb3ad246; the code is unchanged in 768177252).

### Expected behaviour
No undefined behaviour while building or looking up the framed-route trie.

### Observed Behaviour
- With UBSan the UPF aborts (reproduced 2/2 on main).
- A normal `-O2` build kept working in our tests: the UPF answered later requests and heartbeats.
- So this is undefined behaviour with low practical impact, not a DoS on release builds.

### eNodeB/gNodeB
N/A

### UE Models and versions
N/A

---

## PR
**Title:** `upf: use unsigned shifts in the framed-route trie`

**Body:**
`(1 << bit)` with `bit == 31` overflows a signed int. Use `1u << bit` in all six places: add, free, and the IPv4/IPv6 lookups. There is
no functional change on common compilers; this removes the UB that UBSan reports.

Fixes #5235.

**Patch:** `03-framed-route-signed-shift.patch` (src/upf/context.c, 6 lines)
