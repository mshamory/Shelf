"""Download the signed file of an add-on version from addons.mozilla.org, if it has one.

    python amo_signed.py GUID VERSION OUT.xpi

Exits 0 with the file saved, or 2 when AMO doesn't have this version, so the release signs
it. A version sent before and still being checked is waited for (up to 30 minutes). The API
key and secret are read from WEB_EXT_API_KEY and WEB_EXT_API_SECRET, as web-ext does.
Standard library only.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://addons.mozilla.org/api/v5"
WAIT = 30 * 60


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def token() -> str:
    """A JWT for AMO's API (a fresh one each request: they last a minute)."""
    now = int(time.time())
    head = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = b64(json.dumps({"iss": os.environ["WEB_EXT_API_KEY"], "jti": secrets.token_hex(16),
                           "iat": now, "exp": now + 60}).encode())
    signed = f"{head}.{body}".encode()
    key = os.environ["WEB_EXT_API_SECRET"].encode()
    return f"{head}.{body}.{b64(hmac.new(key, signed, hashlib.sha256).digest())}"


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"Authorization": f"JWT {token()}",
                                               "User-Agent": "shelf-release"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def main(guid: str, version: str, out: str) -> int:
    url = (f"{API}/addons/addon/{urllib.parse.quote(guid)}/versions/"
           f"v{urllib.parse.quote(version)}/")
    deadline = time.time() + WAIT
    while True:
        try:
            info = json.loads(get(url))
        except urllib.error.HTTPError as e:
            if e.code == 404:  # a new add-on, or a new version of it
                print(f"{guid} {version} isn't on addons.mozilla.org yet")
                return 2
            if e.code in (401, 403):
                sys.exit(f"addons.mozilla.org refused the API key ({e.code}): check the "
                         "MOZ_JWT_ISSUER and MOZ_JWT_SECRET secrets")
            raise
        status = (info.get("file") or {}).get("status")
        if status == "public":
            with open(out, "wb") as f:
                f.write(get(info["file"]["url"]))
            print(f"{guid} {version} was signed before: downloaded it")
            return 0
        if status == "disabled":
            sys.exit(f"addons.mozilla.org rejected {guid} {version}; change the version "
                     "and release again")
        if time.time() > deadline:
            sys.exit(f"{guid} {version} is still being checked by addons.mozilla.org")
        print(f"{guid} {version} is being checked by addons.mozilla.org ({status}); waiting")
        time.sleep(30)


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
