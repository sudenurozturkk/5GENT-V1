# Issue 4 — ogs_sock_socket(): sock->family read after ogs_sock_destroy()

**Title:** `[Bug]: ogs_sock_socket() logs sock->family after ogs_sock_destroy(sock) when socket() fails`

### Open5GS Release, Revision, or Tag
v2.8.0-545-g768177252 (main, 2026-12-03). The code has been unchanged since 2022.

### Steps to reproduce
The simplest reproduction uses the existing core test suite on a host without IPv6 support (for example, a container whose kernel has
IPv6 disabled):
1. Build with `-Db_sanitize=address`.
2. Run `./tests/core/core socket-test`.
3. `ogs_udp_server()` on `[::1]` calls `ogs_sock_socket()`. `socket(AF_INET6, ...)` fails with EAFNOSUPPORT, and the error path logs
   `sock->family` after `ogs_sock_destroy(sock)`.

Any other `socket()` failure takes the same path, for example an SCTP socket on a host without kernel SCTP.

### Logs
On 2fb3ad246 (the code is unchanged in 768177252):
```
ERROR: AddressSanitizer: heap-use-after-free ...
READ of size 4 ...
    #0 ... in ogs_sock_socket lib/core/ogs-socket.c:92:9
    #1 ... in ogs_udp_server lib/core/ogs-udp.c:42:15
```
After the fix, the error is logged with no ASan report. socket-test still fails on such a host afterwards, because the test calls
`ogs_sock_destroy(NULL)` when the IPv6 server cannot be created. That is a separate test-environment issue, not part of this fix.

### Expected behaviour
The error message is logged before the socket object is freed, or it uses the `family` argument.

### Observed Behaviour
- A freed object is read in the error path.
- Local only: it requires `socket()` to fail. Low severity.

### eNodeB/gNodeB
N/A

### UE Models and versions
N/A

---

## PR
**Title:** `core: do not read sock after ogs_sock_destroy() in ogs_sock_socket()`

**Body:**
Log with the `family` argument and free the socket afterwards. No functional change.

Fixes #5236.

**Patch:** `04-sock-socket-uaf.patch` (lib/core/ogs-socket.c, +2/−3)
