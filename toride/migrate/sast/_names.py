"""Name heuristics shared by the COBOL / Python / Java checks.

All three languages must use the *same* notion of "sensitive name" and "money-like name":
otherwise a faithful migration would look like it introduced (or removed) a finding.
"""
from __future__ import annotations

import re

# name segments that mark an item as a credential on their own
_SECRET_SEGMENTS = {
    "password", "passwd", "pwd", "passphrase", "secret", "secrets", "token",
    "credential", "credentials", "apikey", "passcode",
}
# "key" alone is usually a record / sort key; it only counts with one of these qualifiers
_KEY_QUALIFIERS = {"api", "secret", "private", "encrypt", "encryption", "crypt", "crypto",
                   "access", "auth", "master", "signing", "sign", "hmac", "aes", "des"}
_MONEY_SEGMENTS = {
    "amount", "amt", "balance", "bal", "price", "total", "tax", "fee", "salary", "wage", "wages",
    "cost", "interest", "payment", "pay", "principal", "charge", "deposit", "money", "yen",
    "kingaku", "zandaka", "gokei", "zei", "risoku", "kyuyo",
}

_CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")


def segments(name: str) -> list[str]:
    """WS-API-KEY / api_key / apiKey -> ['ws', 'api', 'key'] / ['api', 'key'] / ['api', 'key']."""
    out: list[str] = []
    for part in re.split(r"[^A-Za-z0-9]+", name):
        if not part:
            continue
        if part.isupper() or part.islower():
            out.append(part.lower())
        else:
            out.extend(m.group(0).lower() for m in _CAMEL.finditer(part))
    return out


def is_sensitive_name(name: str) -> bool:
    segs = segments(name)
    if any(s in _SECRET_SEGMENTS for s in segs):
        return True
    if "key" in segs and any(s in _KEY_QUALIFIERS for s in segs):
        return True
    return False


def is_money_name(name: str) -> bool:
    return any(s in _MONEY_SEGMENTS for s in segments(name))


def is_placeholder_secret(value: str) -> bool:
    """Empty / blank / all-same-filler values are initialisers, not credentials."""
    v = value.strip()
    if not v:
        return True
    return len(set(v)) == 1 and v[0] in "*-_xX0 ."
