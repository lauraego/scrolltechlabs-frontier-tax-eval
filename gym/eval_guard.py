# Copyright (c) 2026 Scroll Tech Labs LLC. All rights reserved. Proprietary and confidential; see LICENSE.
"""Evaluation-package controls: license file check, expiry, tamper detection, affirmative acceptance, watermarks.

Inert in the main repository. Active only when gym/_eval_build.json exists (written by tools/make_sample.py).

Honest limits (also stated in the evaluator README and REVIEW-FOR-LAURA.md): an evaluation package ships as source
code, so a determined licensee can edit these checks out. The license file is signed with a per-licensee key derived
from a secret that never leaves Laura's machine, which makes casual edits (for example moving the expiry date) fail
loudly, but the verification key itself has to ship inside the package. The real protection is the contract plus the
per-licensee watermarks that trace leaked text back to the copy; a hosted evaluation is the strongest control.
"""
import base64
import datetime
import getpass
import hashlib
import hmac
import json
import os
import platform
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD_FILE = os.path.join(HERE, "_eval_build.json")
LICENSE_FILE = os.path.join(ROOT, "LICENSE-KEY.json")
ACCEPT_LOG = os.path.join(ROOT, "acceptance.log")
TERMS_FILE = os.path.join(ROOT, "licenses", "EVALUATION-LICENSE.md")
SIGNED_FIELDS = ("licensee", "licensee_id", "issued", "expires", "terms_version", "watermark", "tasks")
ZW0, ZW1, ZWB = "​", "‌", "⁠"


class LicenseError(Exception):
    pass


def build():
    if not os.path.exists(BUILD_FILE):
        return None
    with open(BUILD_FILE, encoding="utf-8") as fh:
        return json.load(fh)


def canonical(lic):
    return json.dumps({k: lic.get(k) for k in SIGNED_FIELDS}, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def sign(verify_key_hex, lic):
    return hmac.new(bytes.fromhex(verify_key_hex), canonical(lic).encode(), hashlib.sha256).hexdigest()


def acceptance_phrase(licensee):
    return f"{licensee}: I ACCEPT"


def check(now=None, interactive=None, environ=None):
    """Raise LicenseError unless the package is licensed, unexpired, untampered and accepted. Returns the license."""
    b = build()
    if b is None:
        return None
    environ = os.environ if environ is None else environ
    if not os.path.exists(LICENSE_FILE):
        raise LicenseError("LICENSE-KEY.json is missing. This evaluation package will not run without the license file "
                           "issued to your organisation by Scroll Tech Labs LLC.")
    try:
        with open(LICENSE_FILE, encoding="utf-8") as fh:
            lic = json.load(fh)
    except ValueError:
        raise LicenseError("LICENSE-KEY.json is unreadable or has been altered. Contact Scroll Tech Labs LLC.")
    if lic.get("licensee_id") != b["licensee_id"] or not hmac.compare_digest(
            str(lic.get("signature", "")), sign(b["verify_key"], lic)):
        raise LicenseError("LICENSE-KEY.json has been altered or does not belong to this package (signature check "
                           "failed). The package will not run. Contact Scroll Tech Labs LLC.")
    now = now or datetime.datetime.now(datetime.timezone.utc)
    exp = datetime.datetime.fromisoformat(lic["expires"])
    if now > exp:
        raise LicenseError(f"This evaluation license for {lic['licensee']} ({lic['licensee_id']}) expired on "
                           f"{lic['expires']}. The package will not run. Contact Scroll Tech Labs LLC to extend.")
    if not accepted(lic):
        accept(lic, interactive=interactive, environ=environ)
    return lic


def accepted(lic):
    if not os.path.exists(ACCEPT_LOG):
        return False
    with open(ACCEPT_LOG, encoding="utf-8") as fh:
        for line in fh:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("licensee_id") == lic["licensee_id"] and r.get("terms_version") == lic["terms_version"]:
                return True
    return False


def _record(lic, method):
    rec = {"timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "licensee": lic["licensee"], "licensee_id": lic["licensee_id"], "terms_version": lic["terms_version"],
           "user": getpass.getuser(), "hostname": platform.node(), "method": method}
    with open(ACCEPT_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")
    return rec


def accept(lic, interactive=None, environ=None):
    from .notice import NOTICE
    phrase = acceptance_phrase(lic["licensee"])
    environ = os.environ if environ is None else environ
    if environ.get("PSG_ACCEPT") is not None:
        if environ["PSG_ACCEPT"].strip() == phrase:
            return _record(lic, "environment variable PSG_ACCEPT")
        raise LicenseError(f'PSG_ACCEPT does not match. To accept the Terms of Evaluation and Use in an automated run, '
                           f'set PSG_ACCEPT="{phrase}" exactly. Read {TERMS_FILE} first.')
    if interactive is None:
        interactive = sys.stdin.isatty()
    if not interactive:
        raise LicenseError(f"The Terms of Evaluation and Use have not been accepted for this package. Read "
                           f"{TERMS_FILE}, then run interactively and accept, or set PSG_ACCEPT=\"{phrase}\".")
    print("=" * 78, file=sys.stderr)
    print("TERMS OF EVALUATION AND USE (DRAFT FOR ATTORNEY REVIEW)", file=sys.stderr)
    print(f"Licensee: {lic['licensee']}   Licensee ID: {lic['licensee_id']}   Expires: {lic['expires']}", file=sys.stderr)
    print(f"Full terms: {TERMS_FILE}", file=sys.stderr)
    print(f"NOTICE: {NOTICE}", file=sys.stderr)
    print("=" * 78, file=sys.stderr)
    name = input("Type the licensee name exactly as shown above: ").strip()
    word = input('Type I ACCEPT to accept the terms on behalf of the licensee: ').strip()
    if name != lic["licensee"] or word != "I ACCEPT":
        raise LicenseError("Terms not accepted. The package will not run.")
    return _record(lic, "interactive")


# ---------------------------------------------------------------- watermarks
def token_for(secret_hex, licensee_id):
    d = hmac.new(bytes.fromhex(secret_hex), ("wm:" + licensee_id).encode(), hashlib.sha256).digest()
    return base64.b32encode(d).decode()[:12]


def zw_encode(token):
    bits = "".join(f"{b:08b}" for b in token.encode("ascii"))
    return ZWB + "".join(ZW1 if c == "1" else ZW0 for c in bits) + ZWB


def zw_decode_all(text):
    out = []
    parts = text.split(ZWB)
    for p in parts[1::2]:
        bits = "".join("1" if c == ZW1 else "0" for c in p if c in (ZW0, ZW1))
        if bits and len(bits) % 8 == 0:
            try:
                out.append(bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)).decode("ascii"))
            except (ValueError, UnicodeDecodeError):
                pass
    return out


def mark_text(text):
    """Add the invisible per-licensee mark after the first line of text (no-op outside packages)."""
    b = build()
    if not b or not text:
        return text
    i = text.find("\n")
    mark = zw_encode(b["watermark"])
    return (text + mark) if i < 0 else (text[:i] + mark + text[i:])


def canary_suffix():
    b = build()
    return f" REF L-{b['watermark']}" if b else ""
