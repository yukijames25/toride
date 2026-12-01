"""Shared helpers for checks: sending a single parameter value on an endpoint."""
from __future__ import annotations

from urllib.parse import urlencode

from toride.attack.crawler import Endpoint
from toride.attack.guard import LoopbackClient, Response


def send(client: LoopbackClient, ep: Endpoint, param: str, value: str,
         *, cookie: str | None = None, base_values: dict | None = None) -> Response:
    """Send *value* for *param* on endpoint *ep*. Other known params get a benign
    filler. Returns the Response."""
    values = {p: (base_values or {}).get(p, "1") for p in ep.params}
    values[param] = value
    headers = {"Cookie": cookie} if cookie else None
    if ep.method == "POST":
        body = urlencode(values)
        return client.post(ep.url, body=body, headers=headers or {})
    url = ep.url + ("?" + urlencode(values) if values else "")
    return client.get(url, headers=headers)


def similar(a: str, b: str) -> float:
    """Cheap similarity ratio in [0,1] by length and shared prefix — no heavy deps."""
    if a == b:
        return 1.0
    la, lb = len(a), len(b)
    if max(la, lb) == 0:
        return 1.0
    return 1.0 - abs(la - lb) / max(la, lb)
