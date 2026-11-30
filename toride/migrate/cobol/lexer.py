"""Fixed-format COBOL lexer.

Columns 1-6 are ignored, column 7 is the indicator (``*`` ``/`` comment,
``D`` debugging line (ignored), ``-`` continuation), columns 8-72 are code.
Source bytes are decoded as latin-1 so that one character is one byte.
"""
from __future__ import annotations

from dataclasses import dataclass

from .errors import ParseError, UnsupportedFeature

WORD, NUM, STR, PIC, OP, DOT, EOF = "WORD", "NUM", "STR", "PIC", "OP", "DOT", "EOF"


@dataclass
class Token:
    kind: str
    value: str      # WORD: upper case; NUM: digits[.digits]; STR: content; OP: symbol
    line: int
    after_comma: bool = False   # a separator comma/semicolon preceded this token

    def __repr__(self) -> str:
        return f"{self.kind}:{self.value!r}@{self.line}"


def _open_quote(text: str):
    """Return the quote char if ``text`` ends inside an open literal, else None."""
    q = None
    i = 0
    while i < len(text):
        c = text[i]
        if q is None:
            if c in "\"'":
                q = c
            elif c == "*" and text[i:i + 2] == "*>":
                return None
        elif c == q:
            if text[i + 1:i + 2] == q:
                i += 1
            else:
                q = None
        i += 1
    return q


def logical_lines(text: str) -> list[tuple[int, str]]:
    """Strip sequence/indicator areas, drop comments, join continuation lines."""
    out: list[tuple[int, str]] = []
    for no, raw in enumerate(text.split("\n"), 1):
        raw = raw.rstrip("\r")
        if "\t" in raw:
            raw = raw.expandtabs(8)
        if len(raw) < 7:
            continue
        ind = raw[6]
        area = raw[7:72]
        if ind in "*/":
            continue
        if ind in "dD":
            continue
        if ind == "$" or (ind == " " and area.lstrip().startswith(">>")):
            raise UnsupportedFeature("compiler directive", no)
        if ind == "-":
            if not out:
                raise ParseError("continuation line without a previous line", no)
            pno, prev = out[-1]
            cont = area.lstrip()
            q = _open_quote(prev)
            if q:
                if not cont or cont[0] not in "\"'":
                    raise ParseError("continued literal must restart with a quote", no)
                out[-1] = (pno, prev.ljust(65) + cont[1:])
            else:
                out[-1] = (pno, prev.rstrip() + cont)
            continue
        if ind != " ":
            raise ParseError(f"invalid indicator {ind!r} in column 7", no)
        if not area.strip():
            continue
        out.append((no, area))
    return out


_WORDCH = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")
_DIGITS = set("0123456789")


def tokenize(text: str) -> list[Token]:
    toks: list[Token] = []
    comma_before: set[int] = set()
    want_pic = False
    for no, line in logical_lines(text):
        i, n = 0, len(line)
        while i < n:
            c = line[i]
            if c == " ":
                i += 1
                continue
            if c == "*" and line[i:i + 2] == "*>":
                break
            if want_pic:
                j = i
                while j < n and line[j] != " ":
                    j += 1
                s = line[i:j]
                if s.upper() == "IS":
                    i = j
                    continue
                dot = False
                while s and s[-1] in ".,;":
                    dot = dot or s[-1] == "."
                    s = s[:-1]
                toks.append(Token(PIC, s.upper(), no))
                if dot:
                    toks.append(Token(DOT, ".", no))
                want_pic = False
                i = j
                continue
            if c in "\"'":
                j = i + 1
                buf = []
                while True:
                    if j >= n:
                        raise ParseError("unterminated literal", no)
                    if line[j] == c:
                        if line[j + 1:j + 2] == c:
                            buf.append(c)
                            j += 2
                            continue
                        break
                    buf.append(line[j])
                    j += 1
                toks.append(Token(STR, "".join(buf), no))
                i = j + 1
                continue
            if c in "xXzZnN" and line[i + 1:i + 2] in ("\"", "'"):
                if c in "xX":
                    q = line[i + 1]
                    j = line.find(q, i + 2)
                    if j < 0:
                        raise ParseError("unterminated hex literal", no)
                    try:
                        val = bytes.fromhex(line[i + 2:j]).decode("latin-1")
                    except ValueError:
                        raise ParseError("bad hex literal", no) from None
                    toks.append(Token(STR, val, no))
                    i = j + 1
                    continue
                raise UnsupportedFeature(f"{c.upper()}\"...\" literal", no)
            if c == "." and line[i + 1:i + 2] in _DIGITS and line[i + 1:i + 2] \
                    and (i == 0 or line[i - 1] == " "):
                k = i + 1
                while k < n and line[k] in _DIGITS:
                    k += 1
                toks.append(Token(NUM, "0" + line[i:k], no))
                i = k
                continue
            if c in _DIGITS:
                j = i
                while j < n and line[j] in _WORDCH:
                    j += 1
                s = line[i:j].rstrip("-")
                j = i + len(s)
                if all(ch in _DIGITS for ch in s):
                    if line[j:j + 1] == "." and line[j + 1:j + 2] in _DIGITS \
                            and line[j + 1:j + 2]:
                        k = j + 1
                        while k < n and line[k] in _DIGITS:
                            k += 1
                        s = s + line[j:k]
                        j = k
                    toks.append(Token(NUM, s, no))
                else:
                    toks.append(Token(WORD, s.upper(), no))
                i = j
                continue
            if c in _WORDCH and c != "-":
                j = i
                while j < n and line[j] in _WORDCH:
                    j += 1
                s = line[i:j].rstrip("-")
                j = i + len(s)
                u = s.upper()
                toks.append(Token(WORD, u, no))
                if u in ("PIC", "PICTURE"):
                    want_pic = True
                i = j
                continue
            if c == ".":
                toks.append(Token(DOT, ".", no))
                i += 1
                continue
            if c in ",;":
                comma_before.add(len(toks))
                i += 1
                continue
            two = line[i:i + 2]
            if two in ("**", "<=", ">=", "<>"):
                toks.append(Token(OP, two, no))
                i += 2
                continue
            if c in "+-*/=<>():":
                toks.append(Token(OP, c, no))
                # ` -1`: a sign glued to a digit and preceded by a separator is a signed literal
                # in cobc's argument lists (`F(A -1)` has two arguments, `F(A - 1)` has one)
                if c in "+-" and line[i + 1:i + 2].isdigit() and (i == 0 or line[i - 1] in " ,;"):
                    toks[-1].after_comma = True
                i += 1
                continue
            raise ParseError(f"unexpected character {c!r}", no)
    last = toks[-1].line if toks else 0
    toks.append(Token(EOF, "", last))
    for idx in comma_before:
        if idx < len(toks):
            toks[idx].after_comma = True
    return toks
