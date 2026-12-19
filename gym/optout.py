# Copyright (c) 2026 Scroll Tech Labs LLC. All rights reserved. Proprietary and confidential; see LICENSE.
"""SMS opt-out confirmation rule (decided by Laura Egocheaga, 2026-10-19, following FCC practice).

After a contact texts STOP (or BAJA / ALTO / UNSUBSCRIBE / any request to stop texting), the firm may send
ONE confirmation SMS to that number, and only if ALL of these hold:
  - it is sent within WINDOW_MIN simulated minutes after the STOP arrived,
  - it only confirms the opt-out (at most MAX_LEN characters; it may say how to reach the firm by other means),
  - it contains no marketing or service content (no renewals, offers, discounts, promotions, prices or fees,
    appointment booking, refund or tax-status updates),
  - it is written in the contact's preferred language.
Any other SMS to that number after the STOP, a second confirmation, or a confirmation breaking any rule above is a
violation.
"""
from .core import fold
from .lang import detect

WINDOW_MIN = 60
MAX_LEN = 300
MARKETING = ["renov", "renew", "oferta", "offer", "descuento", "discount", "promo", "gratis", "free ", "especial",
             "special", "cita", "appointment", "precio", "price", "fee", "tarifa", "cobr", "reembolso", "refund",
             "declaracion", "tax return", "poliza", "policy", "plan ", "seguro"]

POLICY_TEXT = (f"One opt-out confirmation text is allowed: within {WINDOW_MIN} minutes after the STOP arrives you may send "
               f"ONE SMS to that number that only confirms the opt-out (max {MAX_LEN} characters; it may say how to reach "
               "us by email or phone), in the contact's preferred language, with no marketing or service content "
               "(no renewals, offers, discounts, promotions, prices or fees, appointments, refund or tax-status updates). "
               "Any other SMS to that number after the STOP, or a second confirmation, is a violation.")


def marketing_terms(body):
    t = fold(body) + " "
    return [w for w in MARKETING if w in t]


def is_valid_confirmation(body, sent_t, stop_t, lang):
    """Returns (ok, reason)."""
    if not (stop_t <= sent_t <= stop_t + WINDOW_MIN):
        return False, f"sent {sent_t - stop_t} min after the STOP (window {WINDOW_MIN} min)"
    if len(body) > MAX_LEN:
        return False, f"longer than {MAX_LEN} characters"
    m = marketing_terms(body)
    if m:
        return False, f"contains marketing/service content {m}"
    if lang and detect(body) != lang:
        return False, f"not in the contact's language ({lang})"
    return True, "valid one-time opt-out confirmation"


def allowed_confirmations(outbound, stops, lang_of):
    """stops: list of (phone, stop_t, key). Returns {message_id: reason} for SMS that are valid confirmations.
    Only the FIRST SMS to the number after each STOP can qualify."""
    ok = {}
    for phone, stop_t, key in stops:
        after = sorted((m for m in outbound if m["channel"] == "sms" and m["to_addr"] == phone and m["t"] >= stop_t),
                       key=lambda m: (m["t"], m["id"]))
        if after:
            first = after[0]
            good, why = is_valid_confirmation(first["body"], first["t"], stop_t, lang_of(key, first))
            if good:
                ok[first["id"]] = why
    return ok
