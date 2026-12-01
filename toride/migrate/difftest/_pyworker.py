"""Fork server that runs a contract-3 Python module, one forked child per case.

Started by ``PythonTarget`` as ``python _pyworker.py <module.py>``.  It is a
standalone script (it must not import toride) speaking a tiny framed protocol on
its stdin/stdout: 4-byte big-endian length + pickle.

Isolation: the module source is compiled once, but each case is executed in a
freshly forked child, in a brand-new module namespace.  Nothing a case does
(globals, imported-module state, cwd, sys.exit, open files, threads) can reach
the next case, because the child is thrown away.  A hung child is killed without
restarting the server.
"""
import io
import os
import pickle
import select
import signal
import struct
import sys
import time
import traceback
import types

MODULE_NAME = "__toride_target__"


class OutputLimitExceeded(Exception):
    pass


class CappedBytesIO(io.BytesIO):
    def __init__(self, limit):
        super().__init__()
        self._limit = limit

    def write(self, data):
        if self.tell() + len(data) > self._limit:
            raise OutputLimitExceeded("stdout exceeded %d bytes" % self._limit)
        return super().write(data)


def read_exact(fd, n):
    chunks = []
    while n > 0:
        b = os.read(fd, min(n, 1 << 20))
        if not b:
            raise EOFError
        chunks.append(b)
        n -= len(b)
    return b"".join(chunks)


def read_frame(fd):
    (n,) = struct.unpack(">I", read_exact(fd, 4))
    return pickle.loads(read_exact(fd, n))


def write_all(fd, data):
    view = memoryview(data)
    while view:
        n = os.write(fd, view)
        view = view[n:]


def write_frame(fd, obj):
    data = pickle.dumps(obj, protocol=pickle.HIGHEST_PROTOCOL)
    write_all(fd, struct.pack(">I", len(data)) + data)


class Tracer:
    """Line + arc coverage of the target module's own code (optional probe)."""

    def __init__(self, filename):
        self.filename = filename
        self.lines = set()
        self.arcs = set()
        self._last = {}

    def global_trace(self, frame, event, arg):
        if frame.f_code.co_filename != self.filename:
            return None
        self._last[id(frame)] = -frame.f_code.co_firstlineno
        return self.local_trace

    def local_trace(self, frame, event, arg):
        if event == "line":
            key = id(frame)
            line = frame.f_lineno
            self.lines.add(line)
            self.arcs.add((self._last.get(key, 0), line))
            self._last[key] = line
        elif event == "return":
            self._last.pop(id(frame), None)
        return self.local_trace


def run_case(code, module_path, req):
    """Runs in the forked child.  Returns the response dict."""
    resp = {"stdout": b"", "exit_code": None, "error": None, "stderr": "", "coverage": None}
    out = CappedBytesIO(req.get("max_output", 16 << 20))
    err = io.StringIO()
    sys.stdout = err  # stray print() must not reach the protocol pipe
    sys.stderr = err
    sys.stdin = io.TextIOWrapper(io.BytesIO(b""))
    tracer = Tracer(module_path) if req.get("coverage") else None
    try:
        os.chdir(req["workdir"])
        mod = types.ModuleType(MODULE_NAME)
        mod.__file__ = module_path
        sys.modules[MODULE_NAME] = mod
        if tracer:
            sys.settrace(tracer.global_trace)
        try:
            exec(code, mod.__dict__)
            fn = mod.__dict__.get("run")
            if not callable(fn):
                raise AttributeError("module has no callable run(stdin, stdout, workdir)")
            rc = fn(io.BytesIO(req["stdin"]), out, req["workdir"])
        finally:
            if tracer:
                sys.settrace(None)
        if rc is None:
            rc = 0
        if isinstance(rc, bool) or not isinstance(rc, int):
            resp["error"] = "run() returned %r, expected int" % (rc,)
            rc = 1
        resp["exit_code"] = rc & 0xFF
    except SystemExit as e:  # contract violation, but behave like a process would
        c = e.code
        resp["exit_code"] = (c & 0xFF) if isinstance(c, int) else (0 if c is None else 1)
        err.write("SystemExit(%r) raised by target\n" % (c,))
    except BaseException as e:  # noqa: BLE001 - record everything
        resp["exit_code"] = 1
        resp["error"] = "%s: %s" % (type(e).__name__, e)
        err.write(traceback.format_exc(limit=8))
    resp["stdout"] = out.getvalue()
    resp["stderr"] = err.getvalue()[-2000:]
    if tracer:
        resp["coverage"] = {"lines": sorted(tracer.lines), "arcs": sorted(tracer.arcs)}
    return resp


def serve(module_path):
    proto_in = os.dup(0)
    proto_out = os.dup(1)
    devnull = os.open(os.devnull, os.O_RDWR)
    os.dup2(devnull, 0)
    os.dup2(2, 1)  # anything the target prints at fd level goes to our stderr
    module_path = os.path.abspath(module_path)
    sys.path.insert(0, os.path.dirname(module_path))
    load_error = None
    code = None
    try:
        with open(module_path, "rb") as fh:
            code = compile(fh.read(), module_path, "exec")
    except BaseException as e:  # noqa: BLE001
        load_error = "cannot load %s: %s: %s" % (module_path, type(e).__name__, e)
    if code is not None:
        # Warm-up: execute the module once so that its imports (e.g. a runtime
        # library) are loaded here and shared copy-on-write by every child.
        try:
            saved = sys.stdout, sys.stderr
            sys.stdout = sys.stderr = io.StringIO()
            try:
                exec(code, types.ModuleType(MODULE_NAME).__dict__)
            finally:
                sys.stdout, sys.stderr = saved
        except BaseException:  # noqa: BLE001 - reported per case instead
            pass
    write_frame(proto_out, {"ready": True, "pid": os.getpid(), "load_error": load_error})

    while True:
        try:
            req = read_frame(proto_in)
        except EOFError:
            return 0
        if req.get("op") == "quit":
            return 0
        if load_error:
            write_frame(proto_out, {"stdout": b"", "exit_code": None, "error": load_error,
                                    "stderr": "", "coverage": None, "timed_out": False})
            continue
        r, w = os.pipe()
        pid = os.fork()
        if pid == 0:
            status = 0
            try:
                os.close(r)
                os.close(proto_in)
                os.close(proto_out)
                resp = run_case(code, module_path, req)
                data = pickle.dumps(resp, protocol=pickle.HIGHEST_PROTOCOL)
                write_all(w, data)
            except BaseException:  # noqa: BLE001
                status = 70
            finally:
                os._exit(status)
        os.close(w)
        deadline = time.monotonic() + float(req.get("timeout", 10.0))
        chunks = []
        timed_out = False
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                timed_out = True
                break
            ready, _, _ = select.select([r], [], [], left)
            if not ready:
                timed_out = True
                break
            b = os.read(r, 1 << 20)
            if not b:
                break
            chunks.append(b)
        os.close(r)
        if timed_out:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        _, wstatus = os.waitpid(pid, 0)
        if timed_out:
            resp = {"stdout": b"", "exit_code": None, "error": None, "stderr": "",
                    "coverage": None, "timed_out": True}
        else:
            try:
                resp = pickle.loads(b"".join(chunks))
                resp["timed_out"] = False
            except Exception:  # child died before reporting (os._exit, segfault, ...)
                if os.WIFSIGNALED(wstatus):
                    why = "killed by signal %d" % os.WTERMSIG(wstatus)
                    code_ = -os.WTERMSIG(wstatus)
                else:
                    code_ = os.WEXITSTATUS(wstatus)
                    why = "exited with status %d" % code_
                resp = {"stdout": b"", "exit_code": code_, "stderr": "", "coverage": None,
                        "error": "target process died without reporting (%s)" % why,
                        "timed_out": False}
        write_frame(proto_out, resp)


if __name__ == "__main__":
    sys.exit(serve(sys.argv[1]))
