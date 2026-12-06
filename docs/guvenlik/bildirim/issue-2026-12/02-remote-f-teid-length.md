# Issue 2 — Remote F-TEID read without IE length check (SMF, Error Indication Report)

**Title:** `[Bug]: ogs_pfcp_far_find_by_pfcp_session_report() reads Remote F-TEID fields without checking the IE length`

### Open5GS Release, Revision, or Tag
v2.8.0-545-g768177252 (main, 2026-12-03), including a2b9156eb (#5183).

### Steps to reproduce
1. A UPF (or anything able to talk PFCP to the SMF on N4) sends a PFCP Session Report Request with an Error Indication Report whose
   Remote F-TEID IE is shorter than its flags require. For example, the IE length is 1–4 octets, or the V4/V6 flag is set but the
   address is missing.
2. In `lib/pfcp/context.c`, `ogs_pfcp_far_find_by_pfcp_session_report()` reads `remote_f_teid->ipv4/ipv6`, `->teid` and
   `->addr / ->addr6` from `error_indication_report->remote_f_teid.data` without looking at `.len`.

### Logs
- **Harness:** ASan reports a heap-buffer-overflow READ in this function on the struct-cast fields, when the IE data is in a buffer sized
  to the IE length.
- **Real receive path:** we did not run the SMF live in our setup, so this is from code reading. The read stays inside the PFCP receive
  buffer (at most ~20 octets past the IE), the values are only compared during FAR matching, and nothing is sent back.

### Expected behaviour
A Remote F-TEID shorter than 5 octets (flags + TEID), or shorter than its selected IPv4/IPv6 address, is rejected.

### Observed Behaviour
- The fields are read regardless of the IE length.
- a2b9156eb (#5183) changed the matching to also compare the address, but it did not add a length check.
- Low severity: an out-of-IE read within the receive buffer.

### eNodeB/gNodeB
N/A

### UE Models and versions
N/A

---

## PR
**Title:** `pfcp: check the Remote F-TEID length in Error Indication Reports`

**Body:**
Reject a Remote F-TEID shorter than flags + TEID (5 octets) before reading it, and one shorter than the IPv4/IPv6 address its flags
select before comparing the address. Well-formed reports are matched as before (a2b9156eb).

Fixes #5234.

**Patch:** `02-remote-f-teid-length.patch` (lib/pfcp/context.c, +13)
