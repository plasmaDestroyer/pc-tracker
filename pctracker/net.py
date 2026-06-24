"""Polite HTTP: per-domain rate limiting + retry-with-backoff over stdlib urllib.

Organization egress policies surface as 403/407 on the proxy CONNECT; those are NOT
retried (the README says report, don't route around them) — they raise immediately."""
import json
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

UA = "Mozilla/5.0 (pc-tracker)"
MIN_INTERVAL = 1.0  # seconds between requests to the same host
_last = {}          # host -> monotonic time of last request


def _raw(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _throttle(host, sleep, now):
    wait = MIN_INTERVAL - (now() - _last.get(host, 0.0))
    if wait > 0:
        sleep(wait)
    _last[host] = now()


def get_json(url, *, retries=3, timeout=30, fetch=_raw, sleep=time.sleep, now=time.monotonic):
    """GET + parse JSON, throttled per host, with exponential backoff on transient errors.

    `fetch`/`sleep`/`now` are injectable so the retry logic is testable offline."""
    _throttle(urlparse(url).netloc, sleep, now)
    last = None
    for attempt in range(retries):
        try:
            return fetch(url, timeout)
        except urllib.error.HTTPError as e:
            if e.code in (403, 407):  # egress-policy denial — report, never retry
                raise
            last = e
        except urllib.error.URLError as e:
            # proxy CONNECT denials surface as a tunnel URLError, not an HTTPError
            if any(s in str(e) for s in ("403", "407", "Tunnel connection failed")):
                raise
            last = e
        if attempt < retries - 1:
            sleep(2 ** attempt)
    raise last
