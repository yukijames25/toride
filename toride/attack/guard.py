"""The target gate: every outgoing request in the attack plugin goes through here.

Safety baseline (enforced in code, checked by tests):
  * Only http/https URLs are accepted.
  * The host must be a LITERAL loopback IP (127.0.0.0/8, ::1) or the exact name
    ``localhost`` (mapped in-process to 127.0.0.1 — the resolver is never
    called). Every other hostname is rejected before any name resolution, so
    not even a DNS query leaves the machine. Also rejected before any socket is
    opened: public IPs, private ranges (RFC1918), link-local, 0.0.0.0,
    IPv4-mapped IPv6 tricks, decimal/octal/hex IP encodings, IPv6 zone ids,
    userinfo tricks (http://127.0.0.1@evil/), trailing-dot / IDN oddities, and
    non-http schemes.
  * The connection goes straight to that validated IP (no DNS at all, so no
    DNS rebinding). The Host header is derived from the validated URL and
    cannot be overridden by callers.
  * HTTP(S)_PROXY environment variables are ignored — a proxy would relay to
    arbitrary hosts.
  * Redirects are never followed automatically; callers re-validate the target
    through this same gate.
  * Per-operation timeout, total per-request deadline, response body cap,
    client-side request rate limit and a total request cap.

There is deliberately NO flag that widens the gate to public addresses. Opt-in for
one RFC1918 (ip, port) ("own container") is gated behind a proof-of-control
challenge; see ``issue_proof_token`` / ``verify_proof_of_control`` and
docs/ATTACK.md.
"""
from __future__ import annotations

import hmac
import http.client
import ipaddress
import os
import re
import secrets
import socket
import ssl
import threading
import time
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit, urlunsplit

LOOPBACK_V4 = ipaddress.ip_network("127.0.0.0/8")
_LOOPBACK_V6 = ipaddress.IPv6Address("::1")

# A dot-part that looks like a numeric IP component in some encoding
# (decimal, octal "0..", or hex "0x..").
_IPISH_PART = re.compile(r"^(0[xX][0-9a-fA-F]+|0[0-7]*|[0-9]+)$")

DEFAULT_TIMEOUT = 8.0        # per socket operation
DEFAULT_DEADLINE = 30.0      # total per request (connect + send + read)
DEFAULT_MAX_BODY = 2 * 1024 * 1024
DEFAULT_RATE = 20.0          # requests per second
DEFAULT_MAX_REQUESTS = 2000


class GateError(Exception):
    """Raised when a URL is not an acceptable target, or a request is refused."""


class RequestCapError(GateError):
    """The total request cap was reached."""


class TransportError(GateError):
    """Connection error, timeout or total deadline exceeded."""


@dataclass
class GateResult:
    url: str
    scheme: str
    host: str          # hostname as written in the URL (no brackets)
    port: int
    pinned_ip: str     # the validated IP the socket connects to
    family: int        # socket.AF_INET / socket.AF_INET6


@dataclass(frozen=True)
class PrivateAllow:
    """Allow exactly one already-proven private (ip, port). Minted only by
    verify_proof_of_control after the challenge succeeds."""
    ip: str
    port: int

    def permits(self, ip: str, port: int) -> bool:
        return ip == self.ip and int(port) == int(self.port)


def _addr_is_loopback(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    # Reject IPv4-mapped IPv6 outright (::ffff:a.b.c.d is a known SSRF trick).
    if getattr(addr, "ipv4_mapped", None) is not None:
        return False
    if isinstance(addr, ipaddress.IPv4Address):
        return addr in LOOPBACK_V4
    return addr == _LOOPBACK_V6


def _looks_ipish(host: str) -> bool:
    """True if host is an attempt at a numeric IP (any encoding)."""
    parts = [p for p in host.split(".") if p != ""]
    return bool(parts) and all(_IPISH_PART.match(p) for p in parts)


def validate(url: str, *, allow_private: PrivateAllow | None = None) -> GateResult:
    """Validate *url* and return a GateResult, or raise GateError.

    Pure string/number checks: no socket is opened and the resolver is never
    called.
    """
    if not isinstance(url, str) or not url.strip():
        raise GateError("空の URL")
    try:
        parts = urlsplit(url.strip())
    except ValueError as exc:
        raise GateError(f"URL を解釈できない: {exc}") from exc
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        raise GateError(f"http/https 以外は拒否: scheme={parts.scheme!r}")

    # Userinfo tricks: http://127.0.0.1@evil.example/
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise GateError("URL に userinfo（@）を含むものは拒否")

    host = parts.hostname
    if not host:
        raise GateError("ホスト名がない URL")
    if host.endswith("."):
        raise GateError(f"末尾ドットのホストは拒否: {host!r}")
    if "%" in host:
        raise GateError(f"IPv6 ゾーン ID 付きのホストは拒否: {host!r}")
    try:
        host.encode("ascii")
    except UnicodeEncodeError:
        raise GateError(f"非 ASCII（IDN）ホストは拒否: {host!r}") from None

    try:
        port = parts.port
    except ValueError as exc:
        raise GateError(f"不正なポート: {exc}") from exc
    if port is None:
        port = 443 if scheme == "https" else 80
    if port == 0:
        raise GateError("ポート 0 は拒否")

    # ---- the exact name "localhost": mapped in-process, never resolved ----
    if host == "localhost":
        return GateResult(url, scheme, host, port, "127.0.0.1", socket.AF_INET)

    # ---- a strict literal IP (dotted-quad v4 or standard v6) --------------
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None

    if literal is not None:
        fam = socket.AF_INET if literal.version == 4 else socket.AF_INET6
        if _addr_is_loopback(str(literal)):
            return GateResult(url, scheme, host, port, str(literal), fam)
        if allow_private is not None and allow_private.permits(str(literal), port):
            return GateResult(url, scheme, host, port, str(literal), fam)
        raise GateError(f"ループバック以外の IP は拒否: {host}:{port}")

    # ---- anything else is rejected WITHOUT resolving it -------------------
    if _looks_ipish(host):
        raise GateError(f"数値表記の IP（10/8/16 進など）は拒否: {host!r}")
    raise GateError(
        f"ホスト名は拒否（リテラルのループバック IP か localhost のみ可。"
        f"名前解決はしません）: {host!r}")


# ---------------------------------------------------------------------------
# Opt-in for one RFC1918 (ip, port): proof-of-control challenge.
# ---------------------------------------------------------------------------
_PRIVATE_NETS = [
    ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
]
PROOF_PATH = "/.well-known/toride-proof.txt"
TOKEN_RE = re.compile(r"^toride-[0-9a-f]{32}$")


def is_rfc1918(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return isinstance(addr, ipaddress.IPv4Address) and any(addr in n for n in _PRIVATE_NETS)


def challenge_token() -> str:
    """A random token the user must make the target serve, to prove control."""
    return "toride-" + secrets.token_hex(16)


def _proof_store_dir() -> str:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "toride", "attack-proofs")


def _proof_file(ip: str, port: int) -> str:
    if not is_rfc1918(ip):
        raise GateError(f"--allow-private は RFC1918 の IPv4 のみ: {ip}")
    port = int(port)
    if not 1 <= port <= 65535:
        raise GateError(f"不正なポート: {port}")
    canon = str(ipaddress.ip_address(ip))
    return os.path.join(_proof_store_dir(), f"{canon}_{port}.token")


def issue_proof_token(ip: str, port: int) -> str:
    """Mint a token for (ip, port) and persist it locally with mode 0600.
    Only a token issued here is ever accepted by verify_proof_of_control."""
    path = _proof_file(ip, port)
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    token = challenge_token()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as fh:
        fh.write(token)
    os.chmod(path, 0o600)
    return token


def _stored_token(ip: str, port: int) -> str | None:
    try:
        with open(_proof_file(ip, port), encoding="ascii") as fh:
            tok = fh.read(64)
    except (OSError, UnicodeDecodeError):
        return None
    return tok if TOKEN_RE.match(tok) else None


def proof_body_matches(body: bytes, token: str) -> bool:
    """The raw body must BE the token (at most one trailing newline)."""
    want = token.encode("ascii")
    return hmac.compare_digest(body, want) or hmac.compare_digest(body, want + b"\n")


def verify_proof_of_control(ip: str, port: int, token: str, *, scheme: str = "http",
                            timeout: float = DEFAULT_TIMEOUT) -> PrivateAllow:
    """Verify the challenge for (ip, port) and mint a PrivateAllow for exactly
    that pair. Checks, in order, all before any probe:
      1. *ip* is RFC1918 and *token* has the toride token format;
      2. *token* equals the one toride issued and stored for (ip, port);
      3. the target serves exactly that token at PROOF_PATH.
    Steps 1-2 happen before any packet is sent. Raises GateError otherwise."""
    if scheme not in ("http", "https"):
        raise GateError(f"http/https 以外は拒否: {scheme!r}")
    if not is_rfc1918(ip):
        raise GateError(f"--allow-private は RFC1918 の IPv4 のみ: {ip}")
    if not isinstance(token, str) or not TOKEN_RE.match(token):
        raise GateError("所有証明トークンの形式が不正（toride が発行したものを使う）")
    stored = _stored_token(ip, port)
    if stored is None or not hmac.compare_digest(stored, token):
        raise GateError(
            f"このトークンは {ip}:{port} 用に toride が発行したものではありません。"
            "--proof-token なしで実行して発行し直してください")
    allow = PrivateAllow(str(ipaddress.ip_address(ip)), int(port))
    client = LoopbackClient(allow_private=allow, timeout=timeout, rate=0,
                            max_requests=1, max_body=256, deadline=min(DEFAULT_DEADLINE, 15.0))
    url = f"{scheme}://{allow.ip}:{allow.port}{PROOF_PATH}"
    resp = client.get(url)
    if resp.status != 200 or resp.truncated or not proof_body_matches(resp.body, token):
        raise GateError(
            f"所有証明に失敗: {url} の本文がトークンと一致しない（status={resp.status}）")
    return allow


# ---------------------------------------------------------------------------
# The client: pinned connection, no proxy, rate limit, caps, deadline.
# ---------------------------------------------------------------------------
@dataclass
class Response:
    status: int
    reason: str
    headers: list[tuple[str, str]]
    body: bytes
    url: str
    truncated: bool = False     # body exceeded the cap and was cut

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
        # Connect straight to the validated IP literal. No DNS, no proxy.
        self.sock = socket.create_connection((self._pinned_ip, self.port), self.timeout)


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, pinned_ip, host, port, timeout, context):
        super().__init__(host, port, timeout=timeout, context=context)
        self._pinned_ip = pinned_ip

    def connect(self):
        sock = socket.create_connection((self._pinned_ip, self.port), self.timeout)
        # Certificate verification is off: the peer is a pinned loopback (or
        # proven private) IP, typically with a self-signed certificate.
        self.sock = self._context.wrap_socket(sock)


def _host_header(gate: GateResult) -> str:
    host = f"[{gate.host}]" if ":" in gate.host else gate.host
    default = 443 if gate.scheme == "https" else 80
    return host if gate.port == default else f"{host}:{gate.port}"


class LoopbackClient:
    """Makes pinned, rate-limited, capped requests through the gate."""

    def __init__(self, *, timeout: float = DEFAULT_TIMEOUT, rate: float = DEFAULT_RATE,
                 max_requests: int = DEFAULT_MAX_REQUESTS,
                 allow_private: PrivateAllow | None = None,
                 max_body: int = DEFAULT_MAX_BODY, deadline: float = DEFAULT_DEADLINE,
                 sleeper=time.sleep, clock=time.monotonic):
        self.timeout = timeout
        self.rate = rate
        self.max_requests = max_requests
        self.allow_private = allow_private
        self.max_body = max_body
        self.deadline = deadline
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
            raise RequestCapError(f"リクエスト上限 {self.max_requests} に到達")
        gate = validate(url, allow_private=self.allow_private)
        self._throttle()
        self.count += 1

        parts = urlsplit(url)
        path = urlunsplit(("", "", parts.path or "/", parts.query, "")) or "/"

        hdrs = {"User-Agent": "toride-attack/1.0 (loopback self-test)",
                "Accept": "*/*"}
        for k, v in (headers or {}).items():
            # Callers may not override routing/framing headers.
            if k.lower() in ("host", "connection", "content-length", "transfer-encoding"):
                continue
            hdrs[k] = v
        hdrs["Host"] = _host_header(gate)
        hdrs["Connection"] = "close"

        if gate.scheme == "https":
            ctx = ssl._create_unverified_context()
            conn = _PinnedHTTPSConnection(gate.pinned_ip, gate.host, gate.port,
                                          self.timeout, ctx)
        else:
            conn = _PinnedHTTPConnection(gate.pinned_ip, gate.host, gate.port, self.timeout)

        t0 = time.monotonic()
        timed_out = threading.Event()
        timer = None
        try:
            conn.connect()
            sock = conn.sock

            def _kill():
                timed_out.set()
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

            remaining = max(0.01, self.deadline - (time.monotonic() - t0))
            timer = threading.Timer(remaining, _kill)
            timer.daemon = True
            timer.start()
            conn.request(method, path, body=body, headers=hdrs)
            resp = conn.getresponse()
            data = resp.read(self.max_body + 1)
            if timed_out.is_set():
                raise TransportError(f"リクエストの合計制限時間 {self.deadline}s を超過: {url}")
            truncated = len(data) > self.max_body
            response = Response(resp.status, resp.reason, resp.getheaders(),
                                data[:self.max_body], url, truncated)
        except (OSError, http.client.HTTPException) as exc:
            if timed_out.is_set():
                raise TransportError(
                    f"リクエストの合計制限時間 {self.deadline}s を超過: {url}") from exc
            raise TransportError(f"通信エラー: {url}: {exc}") from exc
        finally:
            if timer is not None:
                timer.cancel()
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
        headers = dict(kw.pop("headers", None) or {})
        headers.setdefault("Content-Type", content_type)
        if isinstance(body, str):
            body = body.encode("utf-8")
        return self.request("POST", url, body=body, headers=headers, **kw)


def redirect_leaves_loopback(location: str, base_url: str,
                             allow_private: PrivateAllow | None = None) -> bool:
    """True if a Location header points outside the gate (an open-redirect
    finding). Never follows or resolves the target; only classifies it."""
    try:
        validate(urljoin(base_url, location), allow_private=allow_private)
        return False
    except (GateError, ValueError):
        return True
