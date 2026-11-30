"""Seeded garbage-input generation for the robustness tests."""
from __future__ import annotations

import random

_ALPHABET = (b"0123456789" * 4 + b"ABCDEFGHIJKLMNOPQRSTUVWXYZ" + b"abcxyz" + b" " * 8 + b"+-.,$*/" * 2
             + bytes([0x00, 0x09, 0x0d, 0x7f, 0x80, 0x82, 0xa0, 0x93, 0xfa, 0xff, 0x70, 0x79, 0x7b, 0x7d]))


def _rand_line(rng, maxlen=40):
    n = rng.choice([0, 1, 3, 5, 8, 10, 13, 20, 30, maxlen, rng.randint(0, maxlen)])
    return bytes(rng.choice(_ALPHABET) for _ in range(n))


def mutate(rng: random.Random, data: bytes) -> bytes:
    """Return a damaged variant of ``data`` (line-oriented input)."""
    lines = data.split(b"\n")
    mode = rng.randint(0, 9)
    if mode == 0:
        return b"\n".join(_rand_line(rng) for _ in range(rng.randint(0, 12))) + (b"\n" if rng.random() < 0.8 else b"")
    if mode == 1:
        return data[: rng.randint(0, len(data))]
    out = []
    for ln in lines:
        r = rng.random()
        if r < 0.08:
            continue                      # drop line
        if r < 0.16:
            out.append(ln)                # duplicate line
        b = bytearray(ln)
        k = rng.choice([0, 0, 1, 1, 2, 4])
        for _ in range(k):
            what = rng.randint(0, 5)
            pos = rng.randint(0, len(b)) if b else 0
            if what == 0 and b:
                b[min(pos, len(b) - 1)] = rng.choice(_ALPHABET)
            elif what == 1:
                b.insert(pos, rng.choice(_ALPHABET))
            elif what == 2 and b:
                del b[min(pos, len(b) - 1)]
            elif what == 3 and b:
                p = min(pos, len(b) - 1)
                if 0x30 <= b[p] <= 0x39:
                    b[p] = rng.choice(b"0123456789")
                else:
                    b[p] = rng.choice(_ALPHABET)
            elif what == 4:
                b = b[:pos]
            else:
                b += _rand_line(rng, 12)
        out.append(bytes(b))
        if rng.random() < 0.05:
            out.append(_rand_line(rng))
    res = b"\n".join(out)
    if rng.random() < 0.1:
        res = res.rstrip(b"\n")
    if rng.random() < 0.05:
        res = res.replace(b"\n", b"\r\n")
    return res


def cases_for(name: str, samples, count: int, seed: int = 20261201):
    """samples: list of (stdin, files). Yields ``count`` (stdin, files) garbage cases."""
    rng = random.Random("%s-%d" % (name, seed))
    out = []
    for i in range(count):
        stdin, files = samples[i % len(samples)]
        new_files = {}
        which = rng.randint(0, 3)
        for n, d in files.items():
            if rng.random() < 0.04:
                continue                  # missing input file
            new_files[n] = mutate(rng, d) if (which != 0 and rng.random() < 0.8) else d
        new_stdin = mutate(rng, stdin) if (which != 1 or not files) else stdin
        if rng.random() < 0.97:
            new_stdin = new_stdin.replace(b"\x03", b"?")
        out.append((new_stdin, new_files))
    return out
