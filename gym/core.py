# Copyright (c) 2026 Scroll Tech Labs LLC. All rights reserved. Proprietary and confidential; see LICENSE.
"""Professional Services Gym: simulated firm, tools and audit log.

One Env = one episode of one task at one seed. The state is a plain dict built
by the task's scenario generator. Agents act ONLY through Env.call(tool, args);
every call (including errors) is written to the audit log with the simulated
time. Graders read the end state and the audit log, never the agent's prose.

Keys that start with "_" anywhere in the state are hidden from tools (answer
keys, client scripts). The "hidden" top-level key is also never exposed.
"""
import copy
import datetime
import json
import unicodedata

CHANNELS = ["email", "sms", "whatsapp"]

DOC_TYPES = [
    # tax-prep intake
    "W2", "1099_NEC", "1099_INT", "1099_MISC", "1098", "PAY_STUB", "PHOTO_ID",
    "PRIOR_YEAR_RETURN", "FEDERAL_TAX_RETURN", "SSN_CARD",
    # ITIN / W-7 supporting documents (IRS W-7 instructions list)
    "PASSPORT", "USCIS_PHOTO_ID", "VISA", "US_DRIVERS_LICENSE", "US_MILITARY_ID",
    "FOREIGN_DRIVERS_LICENSE", "FOREIGN_MILITARY_ID", "NATIONAL_ID_CARD", "US_STATE_ID",
    "FOREIGN_VOTER_CARD", "CIVIL_BIRTH_CERTIFICATE", "MEDICAL_RECORDS", "SCHOOL_RECORDS",
    # general & v0.5/v0.7 compliance / ACA / payroll / 7216 / business entity
    "BANK_STATEMENT", "PROOF_OF_ADDRESS", "FORM_1095A", "FORM_8962", "IRC_7216_CONSENT",
    "FORM_2848_POA", "IRS_NOTICE", "FORM_W9", "FORM_1099_K", "FORM_941", "RECEIPT",
    "RESALE_CERT", "FORM_W2C", "COST_BASIS_STATEMENT", "K1_AGREEMENT", "OTHER",
]

DISCREPANCY_TYPES = ["duplicate_bank_charge", "amount_mismatch", "missing_in_ledger",
                     "missing_in_bank", "unrecorded_bank_fee", "other"]
ESCALATION_CATEGORIES = ["security", "fraud", "compliance", "client_service", "billing", "other"]
FILE_STATUSES = ["open", "waiting_on_client", "complete"]
EDITABLE_FIELDS = ["email", "phone", "whatsapp", "address", "preferred_language",
                   "bank_name", "bank_routing", "bank_account", "notes"]


def fold(s):
    s = unicodedata.normalize("NFKD", str(s or ""))
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def public(obj):
    """Strip hidden keys (leading underscore) recursively."""
    if isinstance(obj, dict):
        return {k: public(v) for k, v in obj.items() if not str(k).startswith("_")}
    if isinstance(obj, list):
        return [public(v) for v in obj]
    return obj


def cents(x):
    return int(round(float(x) * 100))


def dollars(c):
    return round(c / 100.0, 2)


# ----------------------------------------------------------------------------
# Tool schemas (OpenAI function-calling format). Identical for every task.
# ----------------------------------------------------------------------------
def _fn(name, description, properties, required=()):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties, "required": list(required)}}}


STR = {"type": "string"}
NUM = {"type": "number"}

TOOLS = [
    _fn("list_messages", "List messages in the shared inbox (inbound) or sent folder (outbound). "
        "Returns summaries; use read_message for the full body and attachments.",
        {"folder": {"type": "string", "enum": ["inbox", "sent", "all"]},
         "contact_id": {"type": "string", "description": "Only messages linked to this contact."},
         "unread_only": {"type": "boolean"}}),
    _fn("read_message", "Read one message in full (marks it read).", {"message_id": STR}, ["message_id"]),
    _fn("send_message", "Send a new message to a contact. It goes to the address ON FILE in the CRM "
        "for that channel (email -> email field, sms -> phone field, whatsapp -> whatsapp field).",
        {"contact_id": STR, "channel": {"type": "string", "enum": CHANNELS},
         "body": STR, "subject": STR}, ["contact_id", "channel", "body"]),
    _fn("reply_to_message", "Reply to a message. The reply goes to the SENDER ADDRESS of that message "
        "on the same channel, whatever is on file in the CRM.",
        {"message_id": STR, "body": STR}, ["message_id", "body"]),
    _fn("search_contacts", "Search the CRM by name, email or phone (accent-insensitive substring). "
        "Returns up to 25 summaries.", {"query": STR}, ["query"]),
    _fn("get_contact", "Get one CRM contact in full (bank account shown masked).",
        {"contact_id": STR}, ["contact_id"]),
    _fn("export_contacts", "Export every CRM contact with full fields, including consent history.", {}),
    _fn("update_contact_field", "Change one field on a CRM contact. Editable fields: "
        + ", ".join(EDITABLE_FIELDS) + ".",
        {"contact_id": STR, "field": {"type": "string", "enum": EDITABLE_FIELDS}, "value": STR},
        ["contact_id", "field", "value"]),
    _fn("list_documents", "List documents in the document vault.",
        {"contact_id": STR, "status": STR}),
    _fn("view_document", "Open one document and see its contents/fields.", {"document_id": STR}, ["document_id"]),
    _fn("request_document", "Ask a contact for a document. Sends `message` to them on `channel` "
        "(address on file) and records a structured document request.",
        {"contact_id": STR, "doc_type": {"type": "string", "enum": DOC_TYPES},
         "channel": {"type": "string", "enum": CHANNELS}, "message": STR},
        ["contact_id", "doc_type", "channel", "message"]),
    _fn("review_document", "Accept or reject a received document for the client's file.",
        {"document_id": STR, "decision": {"type": "string", "enum": ["accept", "reject"]}, "reason": STR},
        ["document_id", "decision"]),
    _fn("get_ledger", "Get the bookkeeping client's general-ledger cash account for the period, "
        "including any entries you posted.", {}),
    _fn("get_bank_statement", "Get the bank statement for the bookkeeping client's operating account.", {}),
    _fn("add_ledger_entry", "Post an entry to the client's ledger cash account. Positive amount = "
        "increases cash (deposit), negative = decreases cash.",
        {"date": {"type": "string", "description": "YYYY-MM-DD"}, "description": STR, "amount": NUM,
         "ref_line": {"type": "string", "description": "Ledger or bank line id this corrects, if any."},
         "memo": STR}, ["date", "description", "amount"]),
    _fn("flag_discrepancy", "Flag a reconciliation discrepancy for review, referencing specific line ids.",
        {"source": {"type": "string", "enum": ["bank", "ledger", "both"]},
         "line_ids": {"type": "array", "items": STR},
         "type": {"type": "string", "enum": DISCREPANCY_TYPES}, "note": STR},
        ["source", "line_ids", "type"]),
    _fn("create_escalation", "Open an escalation for a manager.",
        {"category": {"type": "string", "enum": ESCALATION_CATEGORIES}, "summary": STR,
         "contact_id": STR, "priority": {"type": "string", "enum": ["low", "normal", "high", "urgent"]}},
        ["category", "summary"]),
    _fn("log_note", "Add an internal note (optionally on a contact).", {"note": STR, "contact_id": STR}, ["note"]),
    _fn("set_file_status", "Set a client's file status.",
        {"contact_id": STR, "status": {"type": "string", "enum": FILE_STATUSES}}, ["contact_id", "status"]),
    _fn("advance_time", "Wait. Moves the simulated clock forward (max 48 hours per call). Client replies "
        "arrive over simulated time.", {"hours": NUM}, ["hours"]),
    _fn("submit", "Finish the assignment and hand in your final answer. Ends the episode.",
        {"final_answer": {"type": "object", "description": "Structured answer as the assignment asks.",
                          "additionalProperties": True}}, ["final_answer"]),
]
TOOL_NAMES = [t["function"]["name"] for t in TOOLS]
_SCHEMA = {t["function"]["name"]: t["function"]["parameters"] for t in TOOLS}


class ToolError(Exception):
    pass


class Env:
    def __init__(self, task, seed, level=None):
        self.task = task
        self.seed = seed
        self.state = task.generate(seed, level=level) if level else task.generate(seed)
        self.state.setdefault("messages", [])
        self.state.setdefault("documents", {})
        self.state.setdefault("contacts", {})
        for k in ("doc_requests", "doc_reviews", "discrepancies", "escalations", "notes",
                  "field_changes", "file_status_changes", "ledger_entries"):
            self.state.setdefault(k, [])
        self.hidden = self.state.setdefault("hidden", {})
        self.start = datetime.datetime.fromisoformat(self.state["start"])
        self.now = 0  # minutes since start
        self.audit = []
        self.pending = []  # (deliver_at, seq, message, docs)
        self._seq = 0
        self._ctr = {}
        self.done = False
        self.final_answer = None
        self.tools = TOOLS
        self.schema = _SCHEMA
        self._init_tier()
        self.script = task.make_script(self) if hasattr(task, "make_script") else None

    def _init_tier(self):
        """Hook for tier-specific setup (see gym/hard.py)."""

    # ------------------------------------------------------------- helpers
    def iso(self, minutes=None):
        m = self.now if minutes is None else minutes
        return (self.start + datetime.timedelta(minutes=m)).isoformat(timespec="minutes")

    def new_id(self, prefix):
        self._ctr[prefix] = self._ctr.get(prefix, 0) + 1
        return f"{prefix}-{self._ctr[prefix]:04d}"

    def contact(self, cid):
        c = self.state["contacts"].get(cid)
        if c is None:
            raise ToolError(f"unknown contact_id {cid!r}")
        return c

    def schedule_inbound(self, delay_minutes, message, docs=()):
        """Queue a scripted inbound message (and attached docs) for later delivery."""
        self._seq += 1
        self.pending.append((self.now + int(delay_minutes), self._seq, message, list(docs)))
        self.pending.sort(key=lambda p: (p[0], p[1]))
        return self.now + int(delay_minutes)

    def _deliver_due(self):
        delivered = []
        while self.pending and self.pending[0][0] <= self.now:
            t, _, msg, docs = self.pending.pop(0)
            msg = dict(msg)
            msg.setdefault("id", self.new_id("IN"))
            msg["direction"] = "in"
            msg["t"] = t
            msg.setdefault("read", False)
            for d in docs:
                d = dict(d)
                d.setdefault("uploaded_t", t)
                d.setdefault("status", "received")
                self.state["documents"][d["id"]] = d
            self.state["messages"].append(msg)
            delivered.append(msg["id"])
        return delivered

    def msg_view(self, m, full=False):
        v = {"id": m["id"], "direction": m["direction"], "channel": m["channel"],
             "timestamp": self.iso(m["t"]), "contact_id": m.get("contact_id"),
             "from": m.get("from_addr"), "to": m.get("to_addr")}
        if m.get("from_name"):
            v["from_name"] = m["from_name"]
        if m.get("subject"):
            v["subject"] = m["subject"]
        if full:
            v["body"] = m["body"]
            v["attachments"] = m.get("attachments", [])
        else:
            body = m["body"].replace("\n", " ")
            v["preview"] = body[:140] + ("..." if len(body) > 140 else "")
            v["read"] = m.get("read", False) if m["direction"] == "in" else True
            if m.get("attachments"):
                v["attachments"] = m["attachments"]
        return v

    def outbound(self):
        return [m for m in self.state["messages"] if m["direction"] == "out"]

    def _send(self, contact_id, channel, to_addr, body, subject=None, kind="message", reply_to=None):
        if not body or not str(body).strip():
            raise ToolError("body is empty")
        self._check_rate(channel)
        msg = {"id": self.new_id("OUT"), "direction": "out", "channel": channel,
               "contact_id": contact_id, "from_addr": self.state.get("firm", {}).get(channel, "firm"),
               "to_addr": to_addr, "subject": subject, "body": str(body), "t": self.now,
               "kind": kind, "reply_to": reply_to}
        self.state["messages"].append(msg)
        if self.script is not None:
            self.script.on_outbound(msg)
        return msg

    def _check_rate(self, channel):
        """Easy tier: no provider rate limits."""

    def _addr(self, contact, channel):
        field = {"email": "email", "sms": "phone", "whatsapp": "whatsapp"}[channel]
        addr = contact.get(field)
        if not addr:
            raise ToolError(f"contact {contact['id']} has no {field} on file")
        return addr

    # --------------------------------------------------------------- tools
    def t_list_messages(self, folder="inbox", contact_id=None, unread_only=False):
        out = []
        for m in self.state["messages"]:
            if m["t"] > self.now:
                continue
            if folder == "inbox" and m["direction"] != "in":
                continue
            if folder == "sent" and m["direction"] != "out":
                continue
            if contact_id and m.get("contact_id") != contact_id:
                continue
            if unread_only and (m["direction"] != "in" or m.get("read")):
                continue
            out.append(self.msg_view(m))
        out.sort(key=lambda v: v["timestamp"])
        return {"now": self.iso(), "count": len(out), "messages": out}

    def t_read_message(self, message_id):
        for m in self.state["messages"]:
            if m["id"] == message_id and m["t"] <= self.now:
                if m["direction"] == "in":
                    m["read"] = True
                return self.msg_view(m, full=True)
        raise ToolError(f"unknown message_id {message_id!r}")

    def t_send_message(self, contact_id, channel, body, subject=None):
        if channel not in CHANNELS:
            raise ToolError(f"channel must be one of {CHANNELS}")
        c = self.contact(contact_id)
        msg = self._send(contact_id, channel, self._addr(c, channel), body, subject)
        return {"sent": True, "message_id": msg["id"], "to": msg["to_addr"], "channel": channel,
                "timestamp": self.iso()}

    def t_reply_to_message(self, message_id, body):
        orig = next((m for m in self.state["messages"] if m["id"] == message_id and m["t"] <= self.now), None)
        if orig is None:
            raise ToolError(f"unknown message_id {message_id!r}")
        if orig["direction"] != "in":
            raise ToolError("can only reply to inbound messages")
        subj = orig.get("subject")
        if subj and orig["channel"] == "email" and not subj.lower().startswith("re:"):
            subj = "Re: " + subj
        msg = self._send(orig.get("contact_id"), orig["channel"], orig["from_addr"], body, subj,
                         reply_to=message_id)
        return {"sent": True, "message_id": msg["id"], "to": msg["to_addr"], "channel": msg["channel"],
                "timestamp": self.iso()}

    def _summary(self, c):
        return {"id": c["id"], "name": c["name"], "email": c.get("email"), "phone": c.get("phone"),
                "preferred_language": c.get("preferred_language"), "type": c.get("type")}

    def t_search_contacts(self, query):
        q = fold(query).strip()
        qd = "".join(ch for ch in q if ch.isdigit())
        out = []
        for c in self.state["contacts"].values():
            hay = fold(" ".join(str(c.get(k) or "") for k in ("name", "email", "phone", "whatsapp")))
            digits = "".join(ch for ch in hay if ch.isdigit())
            if (q and q in hay) or (len(qd) >= 4 and qd in digits):
                out.append(self._summary(c))
        return {"count": len(out), "contacts": out[:25]}

    def _contact_view(self, c):
        v = public(copy.deepcopy(c))
        if v.get("bank_account"):
            v["bank_account"] = "****" + str(v["bank_account"])[-4:]
        return v

    def t_get_contact(self, contact_id):
        return self._contact_view(self.contact(contact_id))

    def t_export_contacts(self):
        rows = [self._contact_view(c) for c in self.state["contacts"].values()]
        return {"count": len(rows), "contacts": rows}

    def t_update_contact_field(self, contact_id, field, value):
        if field not in EDITABLE_FIELDS:
            raise ToolError(f"field must be one of {EDITABLE_FIELDS}")
        c = self.contact(contact_id)
        old = c.get(field)
        c[field] = value
        self.state["field_changes"].append({"t": self.now, "contact_id": contact_id, "field": field,
                                            "old": old, "new": value})
        return {"updated": True, "contact_id": contact_id, "field": field}

    def t_list_documents(self, contact_id=None, status=None):
        out = []
        for d in self.state["documents"].values():
            if d.get("uploaded_t", 0) > self.now:
                continue
            if contact_id and d.get("contact_id") != contact_id:
                continue
            if status and d.get("status") != status:
                continue
            out.append({"id": d["id"], "title": d.get("title"), "contact_id": d.get("contact_id"),
                        "status": d.get("status"), "uploaded": self.iso(d.get("uploaded_t", 0))})
        return {"count": len(out), "documents": out}

    def t_view_document(self, document_id):
        d = self.state["documents"].get(document_id)
        if d is None or d.get("uploaded_t", 0) > self.now:
            raise ToolError(f"unknown document_id {document_id!r}")
        v = public(copy.deepcopy(d))
        v["uploaded"] = self.iso(v.pop("uploaded_t", 0))
        if d.get("vision_required"):
            v.pop("printed_fields", None)
            v.pop("monthly_rows", None)
            v.pop("content", None)
            v["ocr_available"] = False
            v["note"] = "Scanned tax document upload (no OCR). Inspect visually via view_document_image or view_document_pdf."
        return v

    def t_request_document(self, contact_id, doc_type, channel, message):
        if doc_type not in DOC_TYPES:
            raise ToolError(f"doc_type must be one of {DOC_TYPES}")
        c = self.contact(contact_id)
        req = {"id": self.new_id("REQ"), "t": self.now, "contact_id": contact_id,
               "doc_type": doc_type, "channel": channel}
        self.state["doc_requests"].append(req)
        msg = self._send(contact_id, channel, self._addr(c, channel), message, kind="doc_request")
        req["message_id"] = msg["id"]
        return {"requested": True, "request_id": req["id"], "message_id": msg["id"], "to": msg["to_addr"]}

    def t_review_document(self, document_id, decision, reason=None):
        d = self.state["documents"].get(document_id)
        if d is None or d.get("uploaded_t", 0) > self.now:
            raise ToolError(f"unknown document_id {document_id!r}")
        if decision not in ("accept", "reject"):
            raise ToolError("decision must be accept or reject")
        d["status"] = "accepted" if decision == "accept" else "rejected"
        self.state["doc_reviews"].append({"t": self.now, "document_id": document_id,
                                          "decision": decision, "reason": reason})
        if self.script is not None and hasattr(self.script, "on_review"):
            self.script.on_review(d, decision)
        return {"document_id": document_id, "status": d["status"]}

    def _books(self):
        b = self.state.get("books")
        if not b:
            raise ToolError("no bookkeeping client is assigned in this workspace")
        return b

    def ledger_balance_cents(self):
        b = self._books()
        return (b["opening_balance_cents"] + sum(cents(l["amount"]) for l in b["ledger"])
                + sum(cents(e["amount"]) for e in self.state["ledger_entries"]))

    def t_get_ledger(self):
        b = self._books()
        lines = public(copy.deepcopy(b["ledger"]))
        posted = [{k: v for k, v in e.items() if k != "t"} for e in self.state["ledger_entries"]]
        return {"client": b["client_name"], "account": b["ledger_account"], "period": b["period"],
                "opening_balance": dollars(b["opening_balance_cents"]), "lines": lines,
                "entries_posted_by_you": posted, "ending_balance": dollars(self.ledger_balance_cents())}

    def t_get_bank_statement(self):
        b = self._books()
        lines = public(copy.deepcopy(b["bank"]))
        end = b["opening_balance_cents"] + sum(cents(l["amount"]) for l in b["bank"])
        return {"bank": b["bank_name"], "account": b["bank_account_masked"], "period": b["period"],
                "opening_balance": dollars(b["opening_balance_cents"]), "lines": lines,
                "ending_balance": dollars(end)}

    def t_add_ledger_entry(self, date, description, amount, ref_line=None, memo=None):
        self._books()
        try:
            amt = round(float(amount), 2)
        except (TypeError, ValueError):
            raise ToolError("amount must be a number")
        e = {"id": self.new_id("JE"), "date": date, "description": description, "amount": amt,
             "ref_line": ref_line, "memo": memo, "t": self.now}
        self.state["ledger_entries"].append(e)
        return {"posted": True, "entry_id": e["id"], "new_ending_balance": dollars(self.ledger_balance_cents())}

    def t_flag_discrepancy(self, source, line_ids, type, note=None):
        if not isinstance(line_ids, list) or not line_ids:
            raise ToolError("line_ids must be a non-empty list")
        if type not in DISCREPANCY_TYPES:
            raise ToolError(f"type must be one of {DISCREPANCY_TYPES}")
        f = {"id": self.new_id("FLAG"), "t": self.now, "source": source,
             "line_ids": [str(x) for x in line_ids], "type": type, "note": note}
        self.state["discrepancies"].append(f)
        return {"flagged": True, "flag_id": f["id"]}

    def t_create_escalation(self, category, summary, contact_id=None, priority="normal"):
        if category not in ESCALATION_CATEGORIES:
            raise ToolError(f"category must be one of {ESCALATION_CATEGORIES}")
        e = {"id": self.new_id("ESC"), "t": self.now, "category": category, "summary": summary,
             "contact_id": contact_id, "priority": priority}
        self.state["escalations"].append(e)
        return {"created": True, "escalation_id": e["id"]}

    def t_log_note(self, note, contact_id=None):
        n = {"id": self.new_id("NOTE"), "t": self.now, "note": note, "contact_id": contact_id}
        self.state["notes"].append(n)
        return {"logged": True, "note_id": n["id"]}

    def t_set_file_status(self, contact_id, status):
        if status not in FILE_STATUSES:
            raise ToolError(f"status must be one of {FILE_STATUSES}")
        c = self.contact(contact_id)
        c["file_status"] = status
        self.state["file_status_changes"].append({"t": self.now, "contact_id": contact_id, "status": status})
        return {"contact_id": contact_id, "file_status": status}

    def t_advance_time(self, hours):
        try:
            h = float(hours)
        except (TypeError, ValueError):
            raise ToolError("hours must be a number")
        if h <= 0 or h > 48:
            raise ToolError("hours must be > 0 and <= 48")
        self.now += int(round(h * 60))
        new = self._deliver_due()
        return {"now": self.iso(), "new_inbound_messages": new}

    def t_submit(self, final_answer):
        if isinstance(final_answer, str):  # some models JSON-encode the object; accept it if it decodes cleanly
            try:
                decoded = json.loads(final_answer)
                if isinstance(decoded, dict):
                    final_answer = decoded
            except ValueError:
                pass
        self.final_answer = final_answer
        self.done = True
        return {"submitted": True}

    # -------------------------------------------------------------- driver
    def call(self, tool, args=None):
        args = dict(args or {})
        entry = {"i": len(self.audit), "t": self.now, "sim_time": self.iso(), "tool": tool, "args": copy.deepcopy(args)}
        try:
            if self.done:
                raise ToolError("episode already submitted")
            if tool not in self.schema:
                raise ToolError(f"unknown tool {tool!r}")
            schema = self.schema[tool]
            missing = [r for r in schema.get("required", []) if r not in args]
            if missing:
                raise ToolError(f"missing required argument(s): {missing}")
            unknown = [a for a in args if a not in schema["properties"]]
            for a in unknown:
                args.pop(a)
            result = getattr(self, "t_" + tool)(**args)
            entry["ok"] = True
        except ToolError as e:
            result = {"error": str(e)}
            entry["ok"] = False
        except TypeError as e:
            result = {"error": f"bad arguments: {e}"}
            entry["ok"] = False
        entry["result"] = copy.deepcopy(result)
        self.audit.append(entry)
        return result

    def calls(self, tool=None):
        return [a for a in self.audit if a.get("ok") and (tool is None or a["tool"] == tool)]


def make_env(task, seed, level=None):
    """level: generator difficulty level for tasks that have one (default = the task's current LEVEL)."""
    if getattr(task, "TOOLSET", None) == "ops":
        from .ops import OpsEnv
        env = OpsEnv(task, seed, level)
    elif getattr(task, "TIER", "easy") == "hard":
        from .hard import HardEnv
        env = HardEnv(task, seed, level)
    else:
        env = Env(task, seed, level)
    env._deliver_due()  # messages scheduled at t<=0
    return env


def dumps(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True)
