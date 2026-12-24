"""Bounded HTTPS for explicit fixed providers; no redirects, proxies or retries."""
import re
import math
import http.client
import json
import time
from runtime_paths import APP_VERSION


class Cancelled(ValueError):
    pass


def request_bytes(host, path, *, body=None, key=None, cancel=None, limit=1024 * 1024, deadline=None):
    if host not in ("boards-api.greenhouse.io", "api.openai.com", "api.lever.co", "api.eu.lever.co", "api.ashbyhq.com", "freehire.me", "api.thejobsapi.com", "hacker-news.firebaseio.com") or not path.startswith("/"):
        raise ValueError("Unsupported provider endpoint")
    if host == "hacker-news.firebaseio.com" and not re.fullmatch(r"/v0/(?:jobstories|item/[1-9][0-9]{0,11})\.json", path):
        raise ValueError("Only public HN job-index and numeric item reads are supported")
    if host == "api.thejobsapi.com":
        endpoint = "/v1/demo/jobs" if key is None else "/v1/jobs"
        if body is not None or path.partition("?")[0] != endpoint:
            raise ValueError("Unsupported Jobs API request")
    elif host != "api.openai.com" and (key is not None or body is not None):
        raise ValueError("Public job-board requests must be unauthenticated GET requests")
    if any(ord(c) < 33 or ord(c) > 126 for c in path) or path.startswith("//"):
        raise ValueError("Unsupported provider path")
    if type(limit) is not int or not 1 <= limit <= 8 * 1024 * 1024:
        raise ValueError("Unsupported provider response limit")
    if cancel is not None and cancel.is_set():
        raise Cancelled("Cancelled locally")
    headers = {"Accept": "application/json", "User-Agent": "RoleWeave/" + APP_VERSION}
    if key is not None:
        if not isinstance(key, str) or not key or len(key) > 1000 or not key.isascii() or any(ord(c) < 33 or ord(c) > 126 for c in key):
            raise ValueError("Enter a valid session API key")
        headers["Authorization"] = "Bearer " + key
    if body is not None:
        headers["Content-Type"] = "application/json"
    connection = None
    if deadline is not None and (type(deadline) not in (int, float) or not math.isfinite(deadline)):
        raise ValueError("Unsupported provider deadline")
    deadline = min(time.monotonic() + 60, deadline) if deadline is not None else time.monotonic() + 60
    if time.monotonic() >= deadline:
        raise ValueError("Provider request exceeded the local deadline")
    try:
        try:
            connection = http.client.HTTPSConnection(host, timeout=5)
        except OSError:
            raise ValueError("Secure connection initialization failed. The app runtime may be incomplete; use the complete updated Windows package.") from None
        if cancel is not None and cancel.is_set():
            raise Cancelled("Cancelled locally")
        connection.request("POST" if body is not None else "GET", path, body=body, headers=headers)
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"Provider returned HTTP {response.status}; no redirect or retry was attempted")
        content_type = response.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            raise ValueError("Provider did not return JSON")
        parts, size = [], 0
        while True:
            if cancel is not None and cancel.is_set():
                raise Cancelled("Cancelled locally")
            if time.monotonic() > deadline:
                raise ValueError("Provider request exceeded the local deadline")
            part = response.read1(min(65536, limit + 1 - size))
            if not part:
                break
            parts.append(part)
            size += len(part)
            if size > limit:
                raise ValueError("Provider response exceeds the size limit")
        if getattr(response, "length", None) not in (None, 0):
            raise ValueError("Provider response ended before its declared length")
        return b"".join(parts)
    except (OSError, http.client.HTTPException) as exc:
        # Never propagate provider response bodies, keys or arbitrary error text.
        raise ValueError("Provider connection failed or timed out; no automatic retry") from None
    finally:
        if connection is not None:
            connection.close()


def json_object(snapshot):
    def unique(pairs):
        values = {}
        for key, value in pairs:
            if key in values:
                raise ValueError("Duplicate provider JSON key")
            values[key] = value
        return values
    try:
        return json.loads(snapshot.decode("utf-8"), object_pairs_hook=unique)
    except (UnicodeError, json.JSONDecodeError, RecursionError, TypeError) as exc:
        raise ValueError("Invalid provider JSON") from None
