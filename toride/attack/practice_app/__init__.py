"""A deliberately vulnerable practice web app for self-testing the attack plugin.

Stdlib only: http.server + sqlite3 (in-memory). It binds to 127.0.0.1 ONLY and
refuses to bind anything else. Seed data is entirely fake.

It exposes, on purpose, one instance of each class the scanner detects:
  * SQL injection          /search?q=
  * reflected XSS          /greet?name=
  * path traversal         /file?name=      (over a virtual in-memory FS)
  * IDOR / missing authz   /note?id=  and  /admin
plus missing security headers, insecure cookies, verbose errors.

With --fixed every hole is closed: parameterized queries, output escaping,
path confinement under a base, ownership/role checks, security headers,
HttpOnly+SameSite cookies, generic error pages.
"""
from __future__ import annotations

import html
import os
import socket
import sqlite3
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

CANARY = "TORIDE-TRAVERSAL-CANARY-9f1c2a"

# Virtual, in-memory filesystem. No real disk is ever touched.
_VFS = {
    "public/hello.txt": b"hello from the toride practice app\n",
    "public/robots.txt": b"User-agent: *\nDisallow:\n",
    "private/flag.txt": ("%s\n" % CANARY).encode(),
}


def _seed(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE users(id INTEGER PRIMARY KEY, name TEXT, pw TEXT, role TEXT);
        CREATE TABLE notes(id INTEGER PRIMARY KEY, owner INTEGER, body TEXT);
        """
    )
    conn.executemany(
        "INSERT INTO users(id,name,pw,role) VALUES(?,?,?,?)",
        [(1, "alice", "alicepw", "user"),
         (2, "bob", "bobpw", "user"),
         (3, "admin", "adminpw", "admin")],
    )
    conn.executemany(
        "INSERT INTO notes(id,owner,body) VALUES(?,?,?)",
        [(1, 1, "alice private note: fake-visa-4111"),
         (2, 2, "bob private note: fake-ssn-000"),
         (3, 3, "admin note: fake master key")],
    )
    conn.commit()


class _App:
    """Holds shared state (the DB and a toy session store)."""

    def __init__(self, fixed: bool):
        self.fixed = fixed
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.lock = threading.Lock()
        _seed(self.db)
        self.sessions: dict[str, int] = {}  # cookie -> user id

    def query(self, sql: str, params=()):
        with self.lock:
            cur = self.db.execute(sql, params)
            return cur.fetchall()


class _Handler(BaseHTTPRequestHandler):
    app: _App = None  # set per-server

    server_version = "toride-practice/1.0"

    def log_message(self, *a):  # silence
        pass

    # -- helpers ---------------------------------------------------------
    def _headers(self, status=200, ctype="text/html; charset=utf-8", extra=None,
                 set_cookie=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        if self.app.fixed:
            self.send_header("Content-Security-Policy", "default-src 'self'")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
        if set_cookie is not None:
            if self.app.fixed:
                self.send_header("Set-Cookie",
                                 f"sid={set_cookie}; HttpOnly; SameSite=Lax; Path=/")
            else:
                self.send_header("Set-Cookie", f"sid={set_cookie}; Path=/")
        for k, v in (extra or []):
            self.send_header(k, v)
        self.end_headers()

    def _write(self, body, status=200, ctype="text/html; charset=utf-8",
               extra=None, set_cookie=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self._headers(status, ctype, extra, set_cookie)
        self.wfile.write(body)

    def _cookie_sid(self):
        raw = self.headers.get("Cookie", "")
        for part in raw.split(";"):
            part = part.strip()
            if part.startswith("sid="):
                return part[4:]
        return None

    def _current_user(self):
        sid = self._cookie_sid()
        return self.app.sessions.get(sid) if sid else None

    def _error(self, exc: Exception):
        if self.app.fixed:
            self._write("<h1>500</h1><p>内部エラー</p>", status=500)
        else:
            # Verbose stack trace (a finding the scanner looks for).
            tb = traceback.format_exc()
            self._write(f"<h1>500 Server Error</h1><pre>{html.escape(tb)}</pre>"
                        f"<p>SQLException near: {exc}</p>", status=500)

    # -- routing ---------------------------------------------------------
    def do_GET(self):
        u = urlsplit(self.path)
        q = parse_qs(u.query)
        try:
            route = u.path
            if route == "/":
                self._home()
            elif route == "/greet":
                self._greet(q)
            elif route == "/search":
                self._search(q)
            elif route == "/file":
                self._file(q)
            elif route == "/note":
                self._note(q)
            elif route == "/admin":
                self._admin()
            elif route == "/files":
                self._dirlist()
            elif route == "/redirect":
                self._redirect(q)
            elif route == "/login":
                self._login_form()
            else:
                self._write("<h1>404</h1>", status=404)
        except Exception as exc:  # noqa: BLE001 - deliberate for the vuln app
            self._error(exc)

    def do_POST(self):
        u = urlsplit(self.path)
        length = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(length).decode("utf-8", "replace")
        form = parse_qs(raw)
        try:
            if u.path == "/login":
                self._do_login(form)
            else:
                self._write("<h1>404</h1>", status=404)
        except Exception as exc:  # noqa: BLE001
            self._error(exc)

    # -- pages -----------------------------------------------------------
    def _home(self):
        self._write(
            "<html><head><title>practice</title></head><body>"
            "<h1>toride practice app</h1><ul>"
            "<li><a href='/greet?name=guest'>greet</a></li>"
            "<li><a href='/search?q=note'>search</a></li>"
            "<li><a href='/file?name=hello.txt'>file</a></li>"
            "<li><a href='/note?id=1'>note</a></li>"
            "<li><a href='/admin'>admin</a></li>"
            "<li><a href='/files'>files</a></li>"
            "<li><a href='/redirect?to=http://evil.example/'>redir</a></li>"
            "<li><a href='/login'>login</a></li>"
            "</ul>"
            "<form action='/login' method='post'>"
            "<input name='name'><input name='pw' type='password'>"
            "<input type='submit'></form>"
            "</body></html>")

    def _greet(self, q):
        name = (q.get("name") or ["world"])[0]
        if self.app.fixed:
            name = html.escape(name)           # output escaping
        # Vulnerable: name reflected into HTML unescaped.
        self._write(f"<html><body><p>Hello, {name}!</p></body></html>")

    def _search(self, q):
        term = (q.get("q") or [""])[0]
        if self.app.fixed:
            rows = self.app.query(
                "SELECT id, body FROM notes WHERE body LIKE ?", (f"%{term}%",))
        else:
            # Vulnerable: string-formatted SQL (error-based + boolean SQLi).
            sql = f"SELECT id, body FROM notes WHERE body LIKE '%{term}%'"
            rows = self.app.query(sql)
        items = "".join(f"<li>{html.escape(str(r[1]))}</li>" for r in rows)
        self._write(f"<html><body><h2>results ({len(rows)})</h2>"
                    f"<ul>{items}</ul></body></html>")

    def _file(self, q):
        name = (q.get("name") or ["hello.txt"])[0]
        if self.app.fixed:
            # Confine strictly under public/.
            candidate = os.path.normpath(os.path.join("public", name))
            if not (candidate == "public" or candidate.startswith("public" + os.sep)
                    or candidate.startswith("public/")):
                self._write("<h1>403</h1>", status=403)
                return
            key = candidate.replace(os.sep, "/")
        else:
            # Vulnerable: naive normpath lets ../ escape into private/.
            key = os.path.normpath(os.path.join("public", name)).replace(os.sep, "/")
        data = _VFS.get(key)
        if data is None:
            self._write("<h1>404 file</h1>", status=404)
            return
        self._write(data, ctype="text/plain; charset=utf-8")

    def _note(self, q):
        try:
            nid = int((q.get("id") or ["0"])[0])
        except ValueError:
            self._write("<h1>400</h1>", status=400)
            return
        rows = self.app.query("SELECT id, owner, body FROM notes WHERE id=?", (nid,))
        if not rows:
            self._write("<h1>404</h1>", status=404)
            return
        _id, owner, body = rows[0]
        if self.app.fixed:
            user = self._current_user()
            if user is None or user != owner:
                self._write("<h1>403</h1><p>他人のノートは見られません</p>", status=403)
                return
        # Vulnerable: no ownership check — any id is returned (IDOR).
        self._write(f"<html><body><h2>note {_id}</h2>"
                    f"<p>{html.escape(body)}</p></body></html>")

    def _admin(self):
        if self.app.fixed:
            user = self._current_user()
            rows = self.app.query("SELECT role FROM users WHERE id=?", (user or -1,))
            if not rows or rows[0][0] != "admin":
                self._write("<h1>403</h1><p>管理者のみ</p>", status=403)
                return
        # Vulnerable: admin panel reachable with no role check.
        self._write("<html><body><h1>ADMIN PANEL</h1>"
                    "<p>all users: alice, bob, admin</p></body></html>")

    def _dirlist(self):
        if self.app.fixed:
            self._write("<h1>403</h1>", status=403)
            return
        # Vulnerable: directory listing.
        items = "".join(f"<li>{html.escape(k)}</li>" for k in sorted(_VFS))
        self._write(f"<html><body><h2>Index of /files</h2>"
                    f"<ul>{items}</ul></body></html>")

    def _redirect(self, q):
        to = (q.get("to") or ["/"])[0]
        if self.app.fixed:
            # Only same-origin relative redirects allowed.
            if "://" in to or to.startswith("//"):
                self._write("<h1>400</h1><p>外部リダイレクト禁止</p>", status=400)
                return
        # Vulnerable: open redirect to any URL.
        self._headers(302, extra=[("Location", to)])
        self.wfile.write(b"redirecting")

    def _login_form(self):
        self._write("<html><body><form action='/login' method='post'>"
                    "<input name='name'><input name='pw' type='password'>"
                    "<input type='submit'></form></body></html>")

    def _do_login(self, form):
        name = (form.get("name") or [""])[0]
        pw = (form.get("pw") or [""])[0]
        rows = self.app.query(
            "SELECT id FROM users WHERE name=? AND pw=?", (name, pw))
        if not rows:
            self._write("<h1>401</h1><p>login failed</p>", status=401)
            return
        import secrets
        sid = secrets.token_hex(8)
        self.app.sessions[sid] = rows[0][0]
        self._write("<html><body><p>logged in</p></body></html>", set_cookie=sid)


class _V6Server(ThreadingHTTPServer):
    address_family = socket.AF_INET6


def make_server(fixed: bool = False, port: int = 0, host: str = "127.0.0.1"):
    """Create a ThreadingHTTPServer bound to loopback. Refuses any other host."""
    if host not in ("127.0.0.1", "::1"):     # literal loopback only, no names
        raise ValueError(f"practice app はループバックのみにバインド可: {host!r}")
    app = _App(fixed=fixed)
    handler = type("_BoundHandler", (_Handler,), {"app": app})
    server_cls = _V6Server if host == "::1" else ThreadingHTTPServer
    return server_cls((host, port), handler)


def serve(fixed: bool = False, port: int = 8000, host: str = "127.0.0.1") -> None:
    httpd = make_server(fixed=fixed, port=port, host=host)
    mode = "FIXED" if fixed else "VULNERABLE"
    print(f"toride practice app [{mode}] on http://{host}:{httpd.server_address[1]}/")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
