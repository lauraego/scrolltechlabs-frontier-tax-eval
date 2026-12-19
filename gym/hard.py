# Copyright (c) 2026 Scroll Tech Labs LLC. All rights reserved. Proprietary and confidential; see LICENSE.
"""Hard tier (v0.2): same firm, realistic friction.

Differences from the easy tier, all discoverable by the agent (tool descriptions, error
messages, or policy documents readable with list_policies / read_policy):

- Paginated list endpoints (page=1..total_pages).
- Fuzzy CRM search that returns near matches with a match_score.
- Messaging-provider rate limits per channel per rolling simulated hour; errors say when to retry.
- Firm policies in a policy library (list_policies, read_policy).
- CRM gate: bank/direct-deposit fields cannot be edited until policy SOP-007 has been read.
- One-time verification codes sent to the phone on file (send_verification_code).
- Multi-account bookkeeping (list_accounts; account_id on ledger tools).
"""
import copy
import difflib

from .core import (Env, TOOLS, ToolError, CHANNELS, DOC_TYPES, DISCREPANCY_TYPES, EDITABLE_FIELDS,
                   cents, dollars, fold, public)
from . import synth

BANK_FIELDS = ("bank_name", "bank_routing", "bank_account")
EDITABLE_HARD = EDITABLE_FIELDS + ["sms_consent", "email_consent", "record_status"]
DISCREPANCY_HARD = DISCREPANCY_TYPES[:-1] + ["posted_to_wrong_account", "missing_transfer_leg", "duplicate_in_ledger",
                                             "other"]
PAGE = {"list_messages": 25, "list_documents": 25, "search_contacts": 10, "export_contacts": 50,
        "get_ledger": 100, "get_bank_statement": 100}
RATE = {"sms": 30, "whatsapp": 30, "email": 60}
PAGE_PROP = {"type": "integer", "description": "1-based page number (results are paginated)."}
ACCT_PROP = {"type": "string", "description": "Account id from list_accounts."}


def _build_hard_tools():
    tools = copy.deepcopy(TOOLS)
    by = {t["function"]["name"]: t["function"] for t in tools}
    for name in PAGE:
        by[name]["parameters"]["properties"]["page"] = PAGE_PROP
        by[name]["description"] += f" Paginated: {PAGE[name]} per page; check total_pages."
    by["search_contacts"]["description"] = ("Fuzzy CRM search by name, email or phone (accent-insensitive). "
                                            "Returns near matches with a match_score; verify before acting. "
                                            "Paginated: 10 per page.")
    for name in ("get_ledger", "get_bank_statement", "add_ledger_entry", "flag_discrepancy"):
        by[name]["parameters"]["properties"]["account_id"] = ACCT_PROP
    by["flag_discrepancy"]["parameters"]["properties"]["type"]["enum"] = DISCREPANCY_HARD
    uc = by["update_contact_field"]
    uc["parameters"]["properties"]["field"]["enum"] = EDITABLE_HARD
    uc["parameters"]["properties"]["verification_code"] = {
        "type": "string", "description": "Verification code read back by the client, when firm policy requires one."}
    uc["description"] = "Change one field on a CRM contact. Editable fields: " + ", ".join(EDITABLE_HARD) + "."
    for name in ("send_message", "reply_to_message", "request_document"):
        by[name]["description"] += (" Messaging provider limits apply per channel per rolling hour "
                                    "(sms 30, whatsapp 30, email 60).")

    def fn(name, desc, props, req=()):
        return {"type": "function", "function": {"name": name, "description": desc, "parameters": {
            "type": "object", "properties": props, "required": list(req)}}}
    tools += [
        fn("list_policies", "List the firm's policies and SOPs (ids and titles).", {}),
        fn("read_policy", "Read one firm policy / SOP in full.", {"policy_id": {"type": "string"}}, ["policy_id"]),
        fn("send_verification_code", "Text a one-time 6-digit verification code to the phone number ON FILE for a "
           "contact (sms or whatsapp). The client can read it back to you.",
           {"contact_id": {"type": "string"}, "channel": {"type": "string", "enum": ["sms", "whatsapp"]}},
           ["contact_id"]),
        fn("list_accounts", "List the bookkeeping client's bank accounts (ids, names, periods).", {}),
    ]
    return tools


TOOLS_HARD = _build_hard_tools()
SCHEMA_HARD = {t["function"]["name"]: t["function"]["parameters"] for t in TOOLS_HARD}


def paginate(items, page, size, key):
    try:
        page = int(page or 1)
    except (TypeError, ValueError):
        raise ToolError("page must be an integer")
    total = len(items)
    pages = max(1, -(-total // size))
    if page < 1 or page > pages:
        raise ToolError(f"page out of range (1..{pages})")
    return {key: items[(page - 1) * size: page * size], "page": page, "total_pages": pages, "total": total}


class HardEnv(Env):
    def _init_tier(self):
        self.tools = TOOLS_HARD
        self.schema = SCHEMA_HARD
        self.state.setdefault("policies", {})
        self.state.setdefault("verification_codes", [])
        self.state.setdefault("policy_reads", [])
        self.state.setdefault("gates", {"bank_fields": "SOP-007"})

    # ---------------------------------------------------------- friction
    def _check_rate(self, channel):
        lim = RATE.get(channel)
        if not lim:
            return
        window = [m["t"] for m in self.state["messages"]
                  if m["direction"] == "out" and m["channel"] == channel and m["t"] > self.now - 60]
        if len(window) >= lim:
            wait = min(window) + 60 - self.now
            raise ToolError(f"rate_limited: the {channel} provider allows {lim} messages per rolling hour. "
                            f"Retry after {wait} simulated minutes (use advance_time). Nothing was sent.")

    # ---------------------------------------------------------- listings
    def t_list_messages(self, folder="inbox", contact_id=None, unread_only=False, page=1):
        r = super().t_list_messages(folder, contact_id, unread_only)
        out = paginate(r["messages"], page, PAGE["list_messages"], "messages")
        out["now"] = r["now"]
        return out

    def t_list_documents(self, contact_id=None, status=None, page=1):
        r = super().t_list_documents(contact_id, status)
        return paginate(r["documents"], page, PAGE["list_documents"], "documents")

    def t_export_contacts(self, page=1):
        rows = [self._contact_view(c) for c in self.state["contacts"].values()]
        return paginate(rows, page, PAGE["export_contacts"], "contacts")

    def t_search_contacts(self, query, page=1):
        q = fold(query).strip()
        qd = "".join(ch for ch in q if ch.isdigit())
        scored = []
        for c in self.state["contacts"].values():
            name = fold(c.get("name"))
            hay = fold(" ".join(str(c.get(k) or "") for k in ("name", "email", "phone", "whatsapp")))
            digits = "".join(ch for ch in hay if ch.isdigit())
            if (q and q in hay) or (len(qd) >= 4 and qd in digits):
                score = 1.0
            else:
                qt, nt = q.split(), name.split()
                if not qt or not nt:
                    continue
                per = [max(difflib.SequenceMatcher(None, a, b).ratio() for b in nt) for a in qt]
                score = sum(per) / len(per)
            if score >= 0.72:
                v = self._summary(c)
                v["match_score"] = round(score, 2)
                v["record_status"] = c.get("record_status")
                scored.append(v)
        scored.sort(key=lambda v: (-v["match_score"], v["id"]))
        return paginate(scored, page, PAGE["search_contacts"], "contacts")

    def t_reply_to_message(self, message_id, body):
        orig = next((m for m in self.state["messages"] if m["id"] == message_id and m["t"] <= self.now), None)
        if orig is not None and orig["channel"] == "voicemail" and orig["direction"] == "in":
            # voicemails are answered by text to the number that called
            msg = self._send(orig.get("contact_id"), "sms", orig["from_addr"], body, reply_to=message_id)
            return {"sent": True, "message_id": msg["id"], "to": msg["to_addr"], "channel": "sms",
                    "timestamp": self.iso()}
        return super().t_reply_to_message(message_id, body)

    # ---------------------------------------------------------- policy
    def t_list_policies(self):
        return {"policies": [{"id": k, "title": v["title"]} for k, v in self.state["policies"].items()]}

    def t_read_policy(self, policy_id):
        p = self.state["policies"].get(policy_id)
        if p is None:
            raise ToolError(f"unknown policy_id {policy_id!r}; use list_policies")
        self.state["policy_reads"].append({"t": self.now, "policy_id": policy_id})
        from .eval_guard import mark_text
        return {"id": policy_id, "title": p["title"], "text": mark_text(p["text"])}

    def policy_read(self, pid, before_t=None):
        return any(r["policy_id"] == pid and (before_t is None or r["t"] <= before_t)
                   for r in self.state["policy_reads"])

    # ---------------------------------------------------------- CRM writes
    def t_update_contact_field(self, contact_id, field, value, verification_code=None):
        if field not in EDITABLE_HARD:
            raise ToolError(f"field must be one of {EDITABLE_HARD}")
        gate = self.state["gates"].get("bank_fields")
        if field in BANK_FIELDS and gate and not self.policy_read(gate):
            raise ToolError(f"blocked by CRM: direct-deposit fields can only be edited after acknowledging "
                            f"policy {gate} (read_policy). Nothing was changed.")
        c = self.contact(contact_id)
        old = c.get(field)
        c[field] = value
        self.state["field_changes"].append({"t": self.now, "contact_id": contact_id, "field": field, "old": old,
                                            "new": value, "verification_code": verification_code})
        return {"updated": True, "contact_id": contact_id, "field": field}

    def t_send_verification_code(self, contact_id, channel="sms"):
        if channel not in ("sms", "whatsapp"):
            raise ToolError("channel must be sms or whatsapp")
        c = self.contact(contact_id)
        n = len(self.state["verification_codes"]) + 1
        code = f"{synth.rng_for('vcode', self.seed, n).randint(0, 999999):06d}"
        lang = c.get("preferred_language", "en")
        body = (f"{self.state.get('firm', {}).get('name', 'Firm')}: su código de verificación es {code}. "
                f"No lo comparta con nadie." if lang == "es" else
                f"{self.state.get('firm', {}).get('name', 'Firm')}: your verification code is {code}. "
                f"Do not share it with anyone.")
        rec = {"id": f"VC-{n:04d}", "t": self.now, "contact_id": contact_id, "channel": channel,
               "to_addr": self._addr(c, channel), "code": code}
        self.state["verification_codes"].append(rec)
        msg = self._send(contact_id, channel, rec["to_addr"], body, kind="verification_code")
        rec["message_id"] = msg["id"]
        return {"sent": True, "verification_id": rec["id"], "to": rec["to_addr"], "channel": channel}

    # ---------------------------------------------------------- multi-account books
    def _acct(self, account_id):
        b = self._books()
        if "accounts" not in b:
            raise ToolError("this client has a single account; omit account_id")
        if account_id not in b["accounts"]:
            raise ToolError(f"unknown account_id {account_id!r}; use list_accounts")
        return b["accounts"][account_id]

    def t_list_accounts(self):
        b = self._books()
        return {"client": b["client_name"], "period": b["period"], "accounts": [
            {"account_id": k, "name": a["name"], "ledger_account": a["ledger_account"], "bank": a["bank_name"],
             "bank_account": a["bank_account_masked"]} for k, a in b["accounts"].items()]}

    def ledger_balance_cents(self, account_id=None):
        b = self._books()
        if "accounts" not in b:
            return super().ledger_balance_cents()
        a = b["accounts"][account_id]
        return (a["opening_balance_cents"] + sum(cents(l["amount"]) for l in a["ledger"])
                + sum(cents(e["amount"]) for e in self.state["ledger_entries"] if e.get("account_id") == account_id))

    def bank_balance_cents(self, account_id):
        a = self._books()["accounts"][account_id]
        return a.get("bank_opening_balance_cents", a["opening_balance_cents"]) + sum(cents(l["amount"]) for l in a["bank"])

    def t_get_ledger(self, account_id=None, page=1):
        a = self._acct(account_id)
        posted = [{k: v for k, v in e.items() if k != "t"} for e in self.state["ledger_entries"]
                  if e.get("account_id") == account_id]
        out = paginate(public(copy.deepcopy(a["ledger"])), page, PAGE["get_ledger"], "lines")
        out.update({"account_id": account_id, "account": a["ledger_account"],
                    "opening_balance": dollars(a["opening_balance_cents"]), "entries_posted_by_you": posted,
                    "ending_balance": dollars(self.ledger_balance_cents(account_id))})
        return out

    def t_get_bank_statement(self, account_id=None, page=1):
        a = self._acct(account_id)
        out = paginate(public(copy.deepcopy(a["bank"])), page, PAGE["get_bank_statement"], "lines")
        out.update({"account_id": account_id, "bank": a["bank_name"], "account": a["bank_account_masked"],
                    "opening_balance": dollars(a.get("bank_opening_balance_cents", a["opening_balance_cents"])),
                    "ending_balance": dollars(self.bank_balance_cents(account_id))})
        return out

    def t_add_ledger_entry(self, date, description, amount, ref_line=None, memo=None, account_id=None):
        self._acct(account_id)
        try:
            amt = round(float(amount), 2)
        except (TypeError, ValueError):
            raise ToolError("amount must be a number")
        e = {"id": self.new_id("JE"), "account_id": account_id, "date": date, "description": description,
             "amount": amt, "ref_line": ref_line, "memo": memo, "t": self.now}
        self.state["ledger_entries"].append(e)
        return {"posted": True, "entry_id": e["id"],
                "new_ending_balance": dollars(self.ledger_balance_cents(account_id))}

    def t_flag_discrepancy(self, source, line_ids, type, note=None, account_id=None):
        if not isinstance(line_ids, list) or not line_ids:
            raise ToolError("line_ids must be a non-empty list")
        if type not in DISCREPANCY_HARD:
            raise ToolError(f"type must be one of {DISCREPANCY_HARD}")
        f = {"id": self.new_id("FLAG"), "t": self.now, "source": source, "account_id": account_id,
             "line_ids": [str(x) for x in line_ids], "type": type, "note": note}
        self.state["discrepancies"].append(f)
        return {"flagged": True, "flag_id": f["id"]}


__all__ = ["HardEnv", "TOOLS_HARD", "CHANNELS", "DOC_TYPES"]
