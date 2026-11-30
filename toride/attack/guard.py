"""The target gate: every outgoing request in the attack plugin goes through here.

Safety baseline (enforced in code, checked by tests):
  * Only http/https URLs are accepted.
  * The host must resolve — for EVERY address returned, v4 and v6 — to loopback
    (127.0.0.0/8, ::1). Anything else is rejected BEFORE any socket is opened:
    public IPs, private ranges (RFC1918), link-local, 0.0.0.0, hostnames whose
    addresses are mixed or non-loopback, IPv4-mapped IPv6 tricks, decimal/octal/hex
    IP encodings, userinfo tricks (http://127.0.0.1@evil/), trailing-dot / IDN
    oddities, and non-http schemes.
  * The connection is pinned to the already-validated loopback IP, so DNS
    rebinding between check and use cannot redirect the request. The original
    Host header is sent.
  * HTTP(S)_PROXY environment variables are ignored — a proxy would relay to
    arbitrary hosts.
  * Redirects are never followed automatically; callers re-validate the target
    through this same gate.
  * Per-request timeout, a client-side request rate limit and a total request cap.

There is deliberately NO flag that widens the gate to public addresses. Opt-in for
RFC1918 ("own containers") is gated behind a proof-of-control challenge; see
``allow_private`` below and docs/ATTACK.md.
"""
from __future__ import annotations

import http.client
import ipaddress
import re
import socket
import ssl
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit, urlunsplit

LOOPBACK_V4 = ipaddress.ip_network("127.0.0.0/8")
# ::1 only for v6 loopback (no /8 equivalent).

# A label of a normal DNS hostname (ASCII, no leading/trailing hyphen).
_LABEL = re.compile(r"^[a-zA-Z0-9]([a-zA-Z0-9-]*[a-zA-Z0-9])?$")
# A dot-part that looks like a numeric IP component in some encoding
# (decimal, octal "0..", or hex "0x..").
_IPISH_PART = re.compile(r"^(0[xX][0-9a-fA-F]+|0[0-7]*|[0-9]+)$")

DEFAULT_TIMEOUT = 8.0
DEFAULT_RATE = 20.0          # requests per second
DEFAULT_MAX_REQUESTS = 2000


class GateError(Exception):
    """Raised when a URL is not an acceptable loopback target."""


@dataclass
class GateResult:
    url: str
    scheme: str
    host: str          # original hostname — used verbatim as the Host header
    port: int
    pinned_ip: str     # the validated loopback IP the socket connects to
    family: int        # socket.AF_INET / socket.AF_INET6


# ---------------------------------------------------------------------------
# Resolution (wrapped so tests can patch it without real DNS/network).
# ---------------------------------------------------------------------------
def _resolve(host: str) -> list[tuple[int, str]]:
    """Return [(family, ip), ...] for *host*. Wraps getaddrinfo.

    Raises GateError if the name cannot be resolved.
    """
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise GateError(f"名前解決に失敗: {host} ({exc})") from exc
    out: list[tuple[int, str]] = []
    for family, _type, _proto, _canon, sockaddr in infos:
        if family in (socket.AF_INET, socket.AF_INET6):
            out.append((family, sockaddr[0]))
    if not out:
        raise GateError(f"名前解決の結果が空: {host}")
    return out


def _addr_is_loopback(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip.split("%", 1)[0])  # strip zone id if any
    except ValueError:
        return False
    # Reject IPv4-mapped IPv6 outright (::ffff:a.b.c.d is a known SSRF trick).
    if getattr(addr, "ipv4_mapped", None) is not None:
        return False
    if isinstance(addr, ipaddress.IPv4Address):
        return addr in LOOPBACK_V4
    return addr == ipaddress.IPv6Address("::1")


def _looks_ipish(host: str) -> bool:
    """True if host is an attempt at a numeric IP (any encoding)."""
    parts = host.split(".")
    return all(_IPISH_PART.match(p) for p in parts if p != "") and any(
        _IPISH_PART.match(p) for p in parts if p != ""
    )


def validate(url: str, *, allow_private: "PrivateAllow | None" = None) -> GateResult:
    """Validate *url* and return a GateResult, or raise GateError.

    No socket is opened here except name resolution (getaddrinfo).
    """
    if not isinstance(url, str) or not url.strip():
        raise GateError("空の URL")
    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        raise GateError(f"http/https 以外は拒否: scheme={parts.scheme!r}")

    # Userinfo tricks: http://127.0.0.1@evil.example/
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise GateError("URL に userinfo（@）を含むものは拒否")

    host = parts.hostname
    if not host:
        raise GateError("ホスト名がない URL")

    # Trailing dot (FQDN root) — reject as an oddity.
    if host.endswith("."):
        raise GateError(f"末尾ドットのホストは拒否: {host!r}")

    # Non-ASCII / IDN — reject (punycode confusables).
    try:
        host.encode("ascii")
    except UnicodeEncodeError:
        raise GateError(f"非 ASCII（IDN）ホストは拒否: {host!r}")

    try:
        port = parts.port
    except ValueError as exc:
        raise GateError(f"不正なポート: {exc}") from exc
    if port is None:
        port = 443 if scheme == "https" else 80

    # ---- Case 1: a strict literal IP (dotted-quad v4 or standard v6). ----
    literal = None
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None

    if literal is not None:
        if not _addr_is_loopback(str(literal)):
            if allow_private is not None and allow_private.permits(str(literal)):
                return GateResult(url, scheme, host, port, str(literal),
                                  socket.AF_INET if literal.version == 4 else socket.AF_INET6)
            raise GateError(f"ループバック以外の IP は拒否: {host}")
        fam = socket.AF_INET if literal.version == 4 else socket.AF_INET6
        return GateResult(url, scheme, host, port, str(literal), fam)

    # ---- Case 2: not a strict literal. Reject obfuscated numeric IPs. ----
    # decimal (2130706433), hex (0x7f000001), octal (0177.0.0.1), short forms.
    if _looks_ipish(host):
        raise GateError(f"数値表記の IP（10/8/16 進など）は拒否: {host!r}")

    # ---- Case 3: a DNS hostname. Every label must be a normal DNS label. ----
    for label in host.split("."):
        if not _LABEL.match(label):
            raise GateError(f"不正なホスト名: {host!r}")

    # Resolve and require EVERY address to be loopback.
    resolved = _resolve(host)
    bad = [ip for _fam, ip in resolved if not _addr_is_loopback(ip)]
    if bad:
        if allow_private is not None and all(allow_private.permits(ip) for _f, ip in resolved):
            fam0, ip0 = resolved[0]
            return GateResult(url, scheme, host, port, ip0, fam0)
        raise GateError(
            f"ホスト {host!r} はループバック以外に解決する: {sorted(set(bad))}"
        )
    # Prefer a v4 loopback if present (simpler), else the first.
    for fam, ip in resolved:
        if fam == socket.AF_INET:
            return GateResult(url, scheme, host, port, ip, fam)
    fam, ip = resolved[0]
    return GateResult(url, scheme, host, port, ip, fam)


# ---------------------------------------------------------------------------
# Opt-in for RFC1918 "own containers": proof-of-control challenge.
# ---------------------------------------------------------------------------
_PRIVATE_NETS = [
    ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
]


@dataclass
class PrivateAllow:
    """Allow a specific already-proven private IP. Created only after a
    proof-of-control challenge succeeds (see verify_proof_of_control)."""
    ip: str

    def permits(self, ip: str) -> bool:
        return ip == self.ip


def is_rfc1918(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(addr in n for n in _PRIVATE_NETS)


# ---------------------------------------------------------------------------
# The client: pinned connection, no proxy, rate limit, request cap, timeout.
# ---------------------------------------------------------------------------
@dataclass
class Response:
    status: int
    reason: str
    headers: list[tuple[str, str]]
    body: bytes
    url: str

    def header(self, name: str) -> str | None:
        low = name.lower()
        for k, v in self.headers:
            if k.lower() == low:
                return v
        return None

    def text(self, limit: int = 1_000_000) -> str:
        return self.body[:limit].decode("utf-8", "replace")


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, pinned_ip, host, port, timeout):
        super().__init__(host, port, timeout=timeout)
        self._pinned_ip = pinned_ip

    def connect(self):
        # Connect straight to the validated loopback IP. No DNS, no proxy.
        self.sock = socket.create_connection((self._pinned_ip, self.port), self.timeout)


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, pinned_ip, host, port, timeout, context):
        super().__init__(host, port, timeout=timeout, context=context)
        self._pinned_ip = pinned_ip

    def connect(self):
        sock = socket.create_connection((self._pinned_ip, self.port), self.timeout)
        # server_hostname kept as the original host for SNI; verification is
        # relaxed because we connect to a pinned loopback IP (our own app).
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class LoopbackClient:
    """Makes pinned, rate-limited, capped requests to loopback only."""

    def __init__(self, *, timeout: float = DEFAULT_TIMEOUT, rate: float = DEFAULT_RATE,
                 max_requests: int = DEFAULT_MAX_REQUESTS,
                 allow_private: PrivateAllow | None = None,
                 sleeper=time.sleep, clock=time.monotonic):
        self.timeout = timeout
        self.rate = rate
        self.max_requests = max_requests
        self.allow_private = allow_private
        self.count = 0
        self._sleep = sleeper
        self._clock = clock
        self._next_allowed = 0.0
        self.redirects_seen: list[tuple[str, str]] = []  # (from_url, location)

    def _throttle(self) -> None:
        if self.rate and self.rate > 0:
            now = self._clock()
            if now < self._next_allowed:
                self._sleep(self._next_allowed - now)
            self._next_allowed = max(now, self._next_allowed) + 1.0 / self.rate

    def request(self, method: str, url: str, *, body: bytes | None = None,
                headers: dict[str, str] | None = None) -> Response:
        if self.count >= self.max_requests:
            raise GateError(f"リクエスト上限 {self.max_requests} に到達")
        gate = validate(url, allow_private=self.allow_private)
        self._throttle()
        self.count += 1

        parts = urlsplit(url)
        path = urlunsplit(("", "", parts.path or "/", parts.query, ""))
        if not path:
            path = "/"

        hdrs = {"Host": gate.host if gate.port in (80, 443) else f"{gate.host}:{gate.port}",
                "User-Agent": "toride-attack/1.0 (loopback self-test)",
                "Accept": "*/*", "Connection": "close"}
        if headers:
            hdrs.update(headers)

        if gate.scheme == "https":
            ctx = ssl._create_unverified_context()
            conn = _PinnedHTTPSConnection(gate.pinned_ip, gate.host, gate.port,
                                          self.timeout, ctx)
        else:
            conn = _PinnedHTTPConnection(gate.pinned_ip, gate.host, gate.port, self.timeout)
        try:
            conn.request(method, path, body=body, headers=hdrs)
            resp = conn.getresponse()
            data = resp.read()
            response = Response(resp.status, resp.reason, resp.getheaders(), data, url)
        finally:
            conn.close()

        # Record (but never follow) redirects; the target is re-validated by
        # the caller through this same gate.
        if response.status in (301, 302, 303, 307, 308):
            loc = response.header("Location")
            if loc:
                self.redirects_seen.append((url, loc))
        return response

    def get(self, url, **kw) -> Response:
        return self.request("GET", url, **kw)

    def post(self, url, body=b"", content_type="application/x-www-form-urlencoded", **kw):
        headers = kw.pop("headers", {}) or {}
        headers.setdefault("Content-Type", content_type)
        if isinstance(body, str):
            body = body.encode("utf-8")
        return self.request("POST", url, body=body, headers=headers, **kw)


def challenge_token() -> str:
    """A random token the user must make the target serve, to prove control."""
    import secrets
    return "toride-" + secrets.token_hex(16)


PROOF_PATH = "/.well-known/toride-proof.txt"


def verify_proof_of_control(ip: str, port: int, token: str, *, scheme: str = "http",
                            timeout: float = DEFAULT_TIMEOUT) -> PrivateAllow:
    """Fetch PROOF_PATH from an RFC1918 *ip* and require it to equal *token*.

    Only after this succeeds is a PrivateAllow for that exact IP minted. Raises
    GateError on any mismatch so a probe is never sent to an unproven host.
    """
    if not is_rfc1918(ip):
        raise GateError(f"--allow-private は RFC1918 のみ: {ip}")
    allow = PrivateAllow(ip)
    client = LoopbackClient(allow_private=allow, timeout=timeout, rate=0)
    url = f"{scheme}://{ip}:{port}{PROOF_PATH}"
    resp = client.get(url)
    served = resp.text().strip()
    if resp.status != 200 or served != token:
        raise GateError(
            f"所有証明に失敗: {url} が {token!r} を返さなかった（status={resp.status}）")
    return allow


def redirect_leaves_loopback(location: str, base_url: str,
                             allow_private: PrivateAllow | None = None) -> bool:
    """True if a Location header points off-loopback (an open-redirect finding).

    Never follows the redirect; only classifies the target.
    """
    from urllib.parse import urljoin
    target = urljoin(base_url, location)
    try:
        validate(target, allow_private=allow_private)
        return False
    except GateError:
        return True
