"""PICTURE string analysis and item sizes (GnuCOBOL 3.1.2 default dialect)."""
from __future__ import annotations

import re

from .errors import ParseError, UnsupportedFeature

_REP = re.compile(r"(.)\((\d+)\)")


def expand(pic: str, line: int = 0) -> str:
    """"S9(3)V99" -> "S999V99". CR/DB stay as two letters."""
    out = []
    i = 0
    p = pic.upper()
    while i < len(p):
        c = p[i]
        if c == "(":
            j = p.find(")", i)
            if j < 0 or not out or not p[i + 1:j].isdigit():
                raise ParseError(f"bad PICTURE {pic!r}", line)
            n = int(p[i + 1:j])
            if n < 1:
                raise ParseError(f"bad PICTURE {pic!r}", line)
            out.append(out[-1] * (n - 1))
            i = j + 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def analyze(pic: str, line: int = 0) -> dict:
    """Return category, digits, scale, signed, display size (bytes) and the
    expanded picture."""
    e = expand(pic, line)
    body = e.replace("CR", "c").replace("DB", "d")
    bad = set(body) - set("9XASVPZ*,.-+cd$B0/")
    if bad:
        raise UnsupportedFeature(f"PICTURE character {sorted(bad)[0]!r} in {pic!r}", line)
    if "P" in body:
        raise UnsupportedFeature(f"PICTURE scaling position P in {pic!r}", line)
    chars = set(body)
    signed = False
    digits = scale = 0
    if chars <= set("9SV"):
        if "9" not in chars or body.count("S") > 1 or body.count("V") > 1 \
                or ("S" in body and body[0] != "S"):
            raise ParseError(f"bad PICTURE {pic!r}", line)
        cat = "numeric"
        signed = "S" in body
        digits = body.count("9")
        scale = len(body.split("V")[1]) if "V" in body else 0
        size = digits
        if digits > 18:
            raise UnsupportedFeature(f"more than 18 digits in {pic!r}", line)
    elif chars <= set("A"):
        cat, size = "alphabetic", len(body)
    elif chars <= set("XA9"):
        cat, size = "alphanumeric", len(body)
    elif ("X" in chars or "A" in chars):
        if not chars <= set("XA9B0/"):
            raise ParseError(f"bad PICTURE {pic!r}", line)
        cat, size = "alphanumeric-edited", len(body)
    else:
        if "S" in chars:
            raise ParseError(f"bad PICTURE {pic!r}", line)
        cat = "numeric-edited"
        size = len(body) - body.count("V") + body.count("c") + body.count("d")
        floating = [ch for ch in "+-$" if body.count(ch) > 1]
        seen_point = False
        for k, ch in enumerate(body):
            if ch in ".V":
                seen_point = True
                continue
            is_digit = ch in "9Z*"
            if ch in floating and body.index(ch) != k:
                is_digit = True
            if is_digit:
                digits += 1
                if seen_point:
                    scale += 1
        signed = any(ch in chars for ch in "+-cd")
    return {"category": cat, "digits": digits, "scale": scale, "signed": signed,
            "size": size, "expanded": e}


def storage_size(info: dict, usage: str, sign_separate: bool) -> int:
    """Bytes occupied by one elementary item (verified against cobc 3.1.2:
    binary-size 1-2-4-8, i.e. COMP 1-2 digits = 1 byte, 3-4 = 2, 5-9 = 4,
    10-18 = 8; COMP-3 = digits // 2 + 1)."""
    if info["category"] != "numeric" or usage == "DISPLAY":
        return info["size"] + (1 if sign_separate and info["signed"]
                               and info["category"] == "numeric" else 0)
    d = info["digits"]
    if usage == "COMP":
        return 1 if d <= 2 else 2 if d <= 4 else 4 if d <= 9 else 8
    if usage == "COMP-3":
        return d // 2 + 1
    raise UnsupportedFeature(f"USAGE {usage}")
