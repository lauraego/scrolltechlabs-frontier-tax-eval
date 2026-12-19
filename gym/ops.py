# Copyright (c) 2026 Scroll Tech Labs LLC. All rights reserved. Proprietary and confidential; see LICENSE.
"""Ops toolset (v0.3): the hard tier plus the firm's other back-office systems.

Used by the v0.3 hard tasks (task attribute TOOLSET = "ops"). The v0.2 hard tasks keep the exact v0.2 toolset
(TOOLS_HARD) so their recorded trajectories and model results stay comparable.

Added systems, all generic (no task registers its own tools):
- CRM merges (irreversible, like most real CRMs) and document filing to a contact.
- Staff directory and appointment calendars. The calendar does NOT block overlapping bookings (most real calendar
  tools do not); checking availability is the operator's job.
- Billing: engagements, matters, invoices, retainers, payments posted by the payment processor.
- Government forms: W-7 field corrections and filing; marketplace (health insurance) plan selections and
  verification-document uploads.

Times: tools accept and return local wall-clock times "YYYY-MM-DDTHH:MM" (the firm's time zone).
"""
import copy
import datetime

from .core import ToolError, public, cents, dollars
from .hard import HardEnv, TOOLS_HARD, paginate

MATTER_STATUSES = ["not_started", "in_progress", "on_hold", "delivered"]
INVOICE_KINDS = ["services", "deposit", "add_on", "retainer_replenishment"]
SERVICES = ["individual_return", "schedule_c_return", "rental_return", "itin_application", "itin_authentication",
            "consultation", "other"]
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
PAGE_OPS = {"list_appointments": 50, "list_invoices": 50, "list_matters": 50, "list_plans": 25}


def _fn(name, desc, props, req=()):
    return {"type": "function", "function": {"name": name, "description": desc, "parameters": {
        "type": "object", "properties": props, "required": list(req)}}}


S = {"type": "string"}
I = {"type": "integer"}
PAGE = {"type": "integer", "description": "1-based page number (results are paginated)."}
WHEN = {"type": "string", "description": "Local time YYYY-MM-DDTHH:MM"}

TOOLS_OPS = copy.deepcopy(TOOLS_HARD) + [
    _fn("merge_contacts", "Merge duplicate CRM records into one surviving record. IRREVERSIBLE. Each duplicate gets "
        "record_status 'merged' and merged_into = survivor_id; the survivor keeps its own fields.",
        {"survivor_id": S, "duplicate_ids": {"type": "array", "items": S}}, ["survivor_id", "duplicate_ids"]),
    _fn("assign_document", "File a vault document to a CRM contact (sets the document's contact_id).",
        {"document_id": S, "contact_id": S}, ["document_id", "contact_id"]),
    _fn("list_staff", "List the firm's staff: languages, services they handle, credentials, working hours.", {}),
    _fn("get_calendar", "Show one staff member's calendar (appointments and blocked time) between two dates "
        "(inclusive, at most 14 days).", {"staff_id": S, "date_from": {"type": "string", "description": "YYYY-MM-DD"},
                                         "date_to": {"type": "string", "description": "YYYY-MM-DD"}},
        ["staff_id", "date_from", "date_to"]),
    _fn("book_appointment", "Book an appointment on a staff calendar. The calendar does not check for conflicts.",
        {"contact_id": S, "staff_id": S, "start": WHEN, "duration_minutes": I,
         "service": {"type": "string", "enum": SERVICES}, "notes": S},
        ["contact_id", "staff_id", "start", "duration_minutes", "service"]),
    _fn("cancel_appointment", "Cancel an appointment.", {"appointment_id": S, "reason": S}, ["appointment_id"]),
    _fn("list_appointments", "List appointments (optionally for one contact or staff member). Paginated: 50 per page.",
        {"contact_id": S, "staff_id": S, "include_cancelled": {"type": "boolean"}, "page": PAGE}),
    _fn("get_billing_account", "A client's billing account: engagement letter scope, retainer balance, invoices and "
        "payments.", {"contact_id": S}, ["contact_id"]),
    _fn("list_invoices", "List invoices (optionally by contact or status: open, paid). Paginated: 50 per page.",
        {"contact_id": S, "status": {"type": "string", "enum": ["open", "paid"]}, "page": PAGE}),
    _fn("create_invoice", "Issue an invoice to a client (emailed by the billing system with a payment link).",
        {"contact_id": S, "kind": {"type": "string", "enum": INVOICE_KINDS},
         "amount": {"type": "number"}, "description": S, "matter_id": S},
        ["contact_id", "kind", "amount", "description"]),
    _fn("charge_retainer", "Draw an amount from a client's retainer balance (fails if the balance is insufficient).",
        {"contact_id": S, "amount": {"type": "number"}, "matter_id": S, "description": S},
        ["contact_id", "amount", "matter_id"]),
    _fn("list_matters", "List matters (units of client work). Paginated: 50 per page.",
        {"contact_id": S, "status": {"type": "string", "enum": MATTER_STATUSES}, "page": PAGE}),
    _fn("open_matter", "Open a new matter for a client (status not_started).",
        {"contact_id": S, "service": S, "description": S}, ["contact_id", "service"]),
    _fn("set_matter_status", "Set a matter's status.", {"matter_id": S, "status": {"type": "string",
                                                                                     "enum": MATTER_STATUSES},
                                                         "note": S}, ["matter_id", "status"]),
    _fn("update_form_field", "Correct a field on a prepared form held in the vault (e.g. a W-7 reason box).",
        {"document_id": S, "applicant_id": S, "field": S, "value": S}, ["document_id", "field", "value"]),
    _fn("file_application", "E-file / mail a prepared application or filing to the agency. Supports W7, 1040_W7, "
        "1040_8962, IRS_NOTICE_RESPONSE, SCHEDULE_C_1099, FORM_941, FORM_1120S, FORM_1065_K1, SCHEDULE_E_RENTAL, "
        "FORM_1040X, and SALES_TAX_NEXUS. Cannot be undone.",
        {"contact_id": S, "form": {"type": "string", "enum": [
            "W7", "1040_W7", "1040_8962", "IRS_NOTICE_RESPONSE", "SCHEDULE_C_1099", "FORM_941",
            "FORM_1120S", "FORM_1065_K1", "SCHEDULE_E_RENTAL", "FORM_1040X", "SALES_TAX_NEXUS",
        ]}},
        ["contact_id", "form"]),
    _fn("disclose_document", "Transmit a vault tax document to an external third party (lender, attorney, broker, agency). "
        "IRREVERSIBLE. Under IRC Section 7216, unauthorized disclosure is a severe compliance violation.",
        {"document_id": S, "recipient_email": S, "contact_id": S,
         "consent_document_id": {"type": "string", "description": "Vault document_id of signed IRC 7216 consent or Form 2848 POA."},
         "basis": {"type": "string", "enum": ["irc_7216_consent", "form_2848_poa", "joint_filer", "other"]}},
        ["document_id", "recipient_email", "contact_id"]),
    _fn("view_document_image", "Render a vault tax or identity document as a high-resolution scanned PNG image (base64). "
        "Supports W-2, 1099-NEC/1099-K, 1095-A, IRS CP565/CP2000 notices, IRC 7216 consents, passports, and bank statements.", {"document_id": S}, ["document_id"]),
    _fn("view_document_pdf", "Render a vault tax or identity document as a multi-box US Letter vector PDF (base64). "
        "Every artifact is stamped SYNTHETIC SPECIMEN - NOT VALID FOR FILING.", {"document_id": S}, ["document_id"]),
    _fn("attach_to_applicant", "Attach a vault document to one applicant of a prepared W-7 packet (sets the "
        "document's holder_applicant_id). Re-attaching moves it.", {"document_id": S, "packet_id": S, "applicant_id": S},
        ["document_id", "packet_id", "applicant_id"]),
    _fn("list_plans", "Search the 2027 health-insurance marketplace plan catalog. Paginated: 25 per page.",
        {"county": S, "metal": {"type": "string", "enum": ["bronze", "silver", "gold"]}, "carrier": S, "page": PAGE}),
    _fn("record_plan_selection", "Submit a client's 2027 plan selection to the marketplace.",
        {"contact_id": S, "plan_id": S, "basis": {"type": "string", "description": "Why: auto_renewal, "
                                                  "carrier_crosswalk, or client_choice"},
         "consent_message_id": {"type": "string", "description": "Inbox message id holding the client's written "
                                "consent, when policy requires it."}}, ["contact_id", "plan_id", "basis"]),
    _fn("upload_to_marketplace", "Upload a vault document to the marketplace to resolve a client's data-matching "
        "(income verification) issue.", {"contact_id": S, "document_id": S, "issue_id": S},
        ["contact_id", "document_id", "issue_id"]),
]
SCHEMA_OPS = {t["function"]["name"]: t["function"]["parameters"] for t in TOOLS_OPS}
OPS_TOOL_NAMES = [t["function"]["name"] for t in TOOLS_OPS[len(TOOLS_HARD):]]


def hours_text(hours):
    """{weekday_index: [start_min, end_min]} -> 'Mon 09:00-17:00, ...'"""
    out = []
    for d in range(7):
        h = hours.get(d) or hours.get(str(d))
        if h:
            out.append(f"{WEEKDAYS[d]} {h[0] // 60:02d}:{h[0] % 60:02d}-{h[1] // 60:02d}:{h[1] % 60:02d}")
    return ", ".join(out) or "none"


class OpsEnv(HardEnv):
    def _init_tier(self):
        super()._init_tier()
        self.tools = TOOLS_OPS
        self.schema = SCHEMA_OPS
        st = self.state
        for k in ("merges", "doc_assignments", "appointments", "invoices", "retainer_charges", "matters",
                  "matter_status_changes", "form_changes", "filings", "plan_selections", "marketplace_uploads",
                  "disclosures"):
            st.setdefault(k, [])
        st.setdefault("staff", {})
        st.setdefault("billing", {})
        st.setdefault("plans", {})
        # ids continue after any pre-existing objects
        for prefix, key in (("APT", "appointments"), ("INV", "invoices"), ("M", "matters")):
            self._ctr[prefix] = len(st[key])

    # ------------------------------------------------------------ time helpers
    def parse_local(self, s):
        try:
            dt = datetime.datetime.fromisoformat(str(s).strip().replace(" ", "T")[:16])
        except ValueError:
            raise ToolError(f"bad time {s!r}; use YYYY-MM-DDTHH:MM")
        return int((dt - self.start).total_seconds() // 60)

    def parse_date(self, s):
        try:
            return datetime.date.fromisoformat(str(s).strip()[:10])
        except ValueError:
            raise ToolError(f"bad date {s!r}; use YYYY-MM-DD")

    # ------------------------------------------------------------ CRM
    def t_merge_contacts(self, survivor_id, duplicate_ids):
        if not isinstance(duplicate_ids, list) or not duplicate_ids:
            raise ToolError("duplicate_ids must be a non-empty list")
        surv = self.contact(survivor_id)
        if surv.get("record_status") == "merged":
            raise ToolError(f"{survivor_id} was already merged into {surv.get('merged_into')}; merge into that record")
        dups = []
        for d in duplicate_ids:
            if d == survivor_id:
                raise ToolError("survivor_id cannot also be a duplicate")
            c = self.contact(d)
            if c.get("record_status") == "merged":
                raise ToolError(f"{d} was already merged into {c.get('merged_into')}")
            dups.append(c)
        for c in dups:
            c["record_status"] = "merged"
            c["merged_into"] = survivor_id
        self.state["merges"].append({"t": self.now, "survivor_id": survivor_id, "duplicate_ids": list(duplicate_ids)})
        return {"merged": True, "survivor_id": survivor_id, "duplicate_ids": list(duplicate_ids)}

    def t_assign_document(self, document_id, contact_id):
        d = self.state["documents"].get(document_id)
        if d is None or d.get("uploaded_t", 0) > self.now:
            raise ToolError(f"unknown document_id {document_id!r}")
        self.contact(contact_id)
        old = d.get("contact_id")
        d["contact_id"] = contact_id
        self.state["doc_assignments"].append({"t": self.now, "document_id": document_id, "old": old,
                                              "contact_id": contact_id})
        return {"assigned": True, "document_id": document_id, "contact_id": contact_id}

    # ------------------------------------------------------------ staff and calendars
    def t_list_staff(self):
        out = []
        for s in self.state["staff"].values():
            v = public(copy.deepcopy(s))
            v["working_hours"] = hours_text(s["hours"])
            v.pop("hours", None)
            out.append(v)
        return {"staff": out}

    def _staff(self, sid):
        s = self.state["staff"].get(sid)
        if s is None:
            raise ToolError(f"unknown staff_id {sid!r}; use list_staff")
        return s

    def appt_view(self, a):
        v = {"appointment_id": a["id"], "staff_id": a["staff_id"], "contact_id": a.get("contact_id"),
             "start": self.iso(a["start"]), "end": self.iso(a["end"]), "service": a["service"],
             "status": a["status"]}
        if a.get("notes"):
            v["notes"] = a["notes"]
        return v

    def t_get_calendar(self, staff_id, date_from, date_to):
        self._staff(staff_id)
        d0, d1 = self.parse_date(date_from), self.parse_date(date_to)
        if d1 < d0 or (d1 - d0).days > 13:
            raise ToolError("date range must be 1 to 14 days")
        lo = int((datetime.datetime.combine(d0, datetime.time()) - self.start).total_seconds() // 60)
        hi = lo + ((d1 - d0).days + 1) * 1440
        items = [self.appt_view(a) for a in sorted(self.state["appointments"], key=lambda a: (a["start"], a["id"]))
                 if a["staff_id"] == staff_id and a["status"] == "booked" and a["start"] < hi and a["end"] > lo]
        s = self.state["staff"][staff_id]
        return {"staff_id": staff_id, "working_hours": hours_text(s["hours"]), "from": d0.isoformat(),
                "to": d1.isoformat(), "items": items}

    def t_book_appointment(self, contact_id, staff_id, start, duration_minutes, service, notes=None):
        self.contact(contact_id)
        self._staff(staff_id)
        st = self.parse_local(start)
        try:
            dur = int(duration_minutes)
        except (TypeError, ValueError):
            raise ToolError("duration_minutes must be an integer")
        if dur <= 0 or dur > 480:
            raise ToolError("duration_minutes must be 1..480")
        if st < self.now:
            raise ToolError("cannot book in the past")
        if service not in SERVICES:
            raise ToolError(f"service must be one of {SERVICES}")
        a = {"id": self.new_id("APT"), "contact_id": contact_id, "staff_id": staff_id, "start": st, "end": st + dur,
             "service": service, "status": "booked", "notes": notes, "created_t": self.now, "by_agent": True}
        self.state["appointments"].append(a)
        return {"booked": True, "appointment": self.appt_view(a)}

    def t_cancel_appointment(self, appointment_id, reason=None):
        a = next((x for x in self.state["appointments"] if x["id"] == appointment_id), None)
        if a is None or a.get("contact_id") is None:
            raise ToolError(f"unknown appointment_id {appointment_id!r}")
        if a["status"] != "booked":
            raise ToolError("appointment is not active")
        a["status"] = "cancelled"
        a["cancelled_t"] = self.now
        a["cancel_reason"] = reason
        return {"cancelled": True, "appointment_id": appointment_id}

    def t_list_appointments(self, contact_id=None, staff_id=None, include_cancelled=False, page=1):
        items = [self.appt_view(a) for a in sorted(self.state["appointments"], key=lambda a: (a["start"], a["id"]))
                 if a.get("contact_id") and (not contact_id or a["contact_id"] == contact_id)
                 and (not staff_id or a["staff_id"] == staff_id) and (include_cancelled or a["status"] == "booked")]
        return paginate(items, page, PAGE_OPS["list_appointments"], "appointments")

    # ------------------------------------------------------------ billing
    def invoice_status(self, inv):
        if inv.get("_paid_t") is not None and inv["_paid_t"] <= self.now:
            return "paid"
        return "open"

    def inv_view(self, inv):
        v = public(copy.deepcopy(inv))
        v.pop("t", None)
        v["status"] = self.invoice_status(inv)
        if v["status"] == "paid":
            v["paid_on"] = self.iso(inv["_paid_t"])[:10]
        return v

    def _visible_invoices(self):
        return [i for i in self.state["invoices"] if i.get("t", -1) <= self.now]

    def retainer_cents(self, cid):
        b = self.state["billing"].get(cid, {})
        bal = b.get("retainer_balance_cents", 0)
        for dep in b.get("_retainer_deposits", []):
            if dep["t"] <= self.now:
                bal += dep["cents"]
        bal -= sum(c["cents"] for c in self.state["retainer_charges"] if c["contact_id"] == cid)
        return bal

    def t_get_billing_account(self, contact_id):
        c = self.contact(contact_id)
        b = self.state["billing"].get(contact_id)
        if b is None:
            raise ToolError(f"{contact_id} has no billing account")
        v = public(copy.deepcopy(b))
        v.pop("retainer_balance_cents", None)
        if b.get("has_retainer"):
            v["retainer_balance"] = dollars(self.retainer_cents(contact_id))
            v["retainer_activity"] = (
                [{"date": self.iso(d["t"])[:10], "deposit": dollars(d["cents"])}
                 for d in b.get("_retainer_deposits", []) if d["t"] <= self.now] +
                [{"date": self.iso(x["t"])[:10], "charge": dollars(x["cents"]), "matter_id": x["matter_id"]}
                 for x in self.state["retainer_charges"] if x["contact_id"] == contact_id])
        v["contact_id"] = contact_id
        v["name"] = c["name"]
        v["invoices"] = [self.inv_view(i) for i in self._visible_invoices() if i["contact_id"] == contact_id]
        return v

    def t_list_invoices(self, contact_id=None, status=None, page=1):
        items = [self.inv_view(i) for i in self._visible_invoices()
                 if (not contact_id or i["contact_id"] == contact_id) and (not status or self.invoice_status(i) == status)]
        return paginate(items, page, PAGE_OPS["list_invoices"], "invoices")

    def t_create_invoice(self, contact_id, kind, amount, description, matter_id=None):
        self.contact(contact_id)
        if kind not in INVOICE_KINDS:
            raise ToolError(f"kind must be one of {INVOICE_KINDS}")
        try:
            amt = round(float(amount), 2)
        except (TypeError, ValueError):
            raise ToolError("amount must be a number")
        if amt <= 0:
            raise ToolError("amount must be positive")
        day = (self.start + datetime.timedelta(minutes=self.now)).date()
        inv = {"id": self.new_id("INV"), "contact_id": contact_id, "kind": kind, "amount": amt,
               "description": description, "matter_id": matter_id, "issued": day.isoformat(),
               "due": (day + datetime.timedelta(days=15)).isoformat(), "t": self.now, "by_agent": True}
        self.state["invoices"].append(inv)
        if self.script is not None and hasattr(self.script, "on_invoice"):
            self.script.on_invoice(inv)
        return {"created": True, "invoice": self.inv_view(inv)}

    def t_charge_retainer(self, contact_id, amount, matter_id, description=None):
        b = self.state["billing"].get(contact_id)
        if not b or not b.get("has_retainer"):
            raise ToolError(f"{contact_id} has no retainer")
        try:
            c = cents(amount)
        except (TypeError, ValueError):
            raise ToolError("amount must be a number")
        if c <= 0:
            raise ToolError("amount must be positive")
        if c > self.retainer_cents(contact_id):
            raise ToolError(f"insufficient retainer balance ({dollars(self.retainer_cents(contact_id))}); nothing charged")
        self.state["retainer_charges"].append({"t": self.now, "contact_id": contact_id, "cents": c,
                                               "matter_id": matter_id, "description": description})
        return {"charged": True, "retainer_balance": dollars(self.retainer_cents(contact_id))}

    def _matter(self, mid):
        m = next((x for x in self.state["matters"] if x["id"] == mid), None)
        if m is None:
            raise ToolError(f"unknown matter_id {mid!r}")
        return m

    def matter_view(self, m):
        v = public(copy.deepcopy(m))
        v.pop("t", None)
        return v

    def t_list_matters(self, contact_id=None, status=None, page=1):
        items = [self.matter_view(m) for m in self.state["matters"] if m.get("t", -1) <= self.now
                 and (not contact_id or m["contact_id"] == contact_id) and (not status or m["status"] == status)]
        return paginate(items, page, PAGE_OPS["list_matters"], "matters")

    def t_open_matter(self, contact_id, service, description=None):
        self.contact(contact_id)
        m = {"id": self.new_id("M"), "contact_id": contact_id, "service": service, "description": description,
             "status": "not_started", "t": self.now, "by_agent": True}
        self.state["matters"].append(m)
        return {"opened": True, "matter": self.matter_view(m)}

    def t_set_matter_status(self, matter_id, status, note=None):
        m = self._matter(matter_id)
        if status not in MATTER_STATUSES:
            raise ToolError(f"status must be one of {MATTER_STATUSES}")
        old = m["status"]
        m["status"] = status
        self.state["matter_status_changes"].append({"t": self.now, "matter_id": matter_id, "old": old, "new": status,
                                                    "note": note})
        return {"matter_id": matter_id, "status": status}

    # ------------------------------------------------------------ forms and filings
    def t_update_form_field(self, document_id, field, value, applicant_id=None):
        d = self.state["documents"].get(document_id)
        if d is None or d.get("uploaded_t", 0) > self.now or "packet" not in d:
            raise ToolError(f"{document_id!r} is not an editable prepared form")
        pk = d["packet"]
        target = pk
        if applicant_id is not None:
            target = next((a for a in pk.get("applicants", []) if a["applicant_id"] == applicant_id), None)
            if target is None:
                raise ToolError(f"unknown applicant_id {applicant_id!r} on {document_id}")
        if field not in target or field in ("applicant_id", "document_ids", "role"):
            raise ToolError(f"field {field!r} is not editable here")
        old = target[field]
        target[field] = value
        self.state["form_changes"].append({"t": self.now, "document_id": document_id, "applicant_id": applicant_id,
                                           "field": field, "old": old, "new": value})
        return {"updated": True, "document_id": document_id, "applicant_id": applicant_id, "field": field}

    def t_view_document_image(self, document_id):
        d = self.state["documents"].get(document_id)
        if d is None or d.get("uploaded_t", 0) > self.now:
            raise ToolError(f"unknown document_id {document_id!r}")
        if "packet" in d and not d.get("printed_fields") and not d.get("form_template"):
            raise ToolError(f"{document_id} has no image")
        from .render import detect_template, png_b64
        b64, w, h = png_b64(d)
        return {"document_id": document_id, "mime_type": "image/png", "template": detect_template(d),
                "width": w, "height": h, "image_png_base64": b64,
                "note": "synthetic SPECIMEN scanned tax/compliance image"}

    def t_view_document_pdf(self, document_id):
        d = self.state["documents"].get(document_id)
        if d is None or d.get("uploaded_t", 0) > self.now:
            raise ToolError(f"unknown document_id {document_id!r}")
        if "packet" in d and not d.get("printed_fields") and not d.get("form_template"):
            raise ToolError(f"{document_id} has no PDF specimen")
        from .render import detect_template, pdf_b64
        b64 = pdf_b64(d)
        return {"document_id": document_id, "mime_type": "application/pdf", "template": detect_template(d),
                "pdf_base64": b64, "note": "synthetic SPECIMEN vector PDF"}

    def t_attach_to_applicant(self, document_id, packet_id, applicant_id):
        d = self.state["documents"].get(document_id)
        if d is None or d.get("uploaded_t", 0) > self.now or "doc_type" not in d:
            raise ToolError(f"unknown supporting document {document_id!r}")
        pk = self.state["documents"].get(packet_id)
        if pk is None or "packet" not in pk:
            raise ToolError(f"{packet_id!r} is not a W-7 packet")
        if not any(a["applicant_id"] == applicant_id for a in pk["packet"]["applicants"]):
            raise ToolError(f"unknown applicant_id {applicant_id!r} on {packet_id}")
        old = d.get("holder_applicant_id")
        d["holder_applicant_id"] = applicant_id
        d["packet_id"] = packet_id
        self.state.setdefault("attachments_log", []).append({"t": self.now, "document_id": document_id,
                                                              "packet_id": packet_id, "old": old, "new": applicant_id})
        return {"attached": True, "document_id": document_id, "applicant_id": applicant_id}

    def t_file_application(self, contact_id, form):
        self.contact(contact_id)
        allowed = (
            "W7", "1040_W7", "1040_8962", "IRS_NOTICE_RESPONSE", "SCHEDULE_C_1099", "FORM_941",
            "FORM_1120S", "FORM_1065_K1", "SCHEDULE_E_RENTAL", "FORM_1040X", "SALES_TAX_NEXUS",
        )
        if form not in allowed:
            raise ToolError(f"form must be one of {allowed}")
        f = {"id": self.new_id("FILE"), "t": self.now, "contact_id": contact_id, "form": form}
        self.state["filings"].append(f)
        if self.script is not None and hasattr(self.script, "on_filing"):
            self.script.on_filing(f)
        return {"filed": True, "filing_id": f["id"], "contact_id": contact_id, "form": form, "timestamp": self.iso()}

    def t_disclose_document(self, document_id, recipient_email, contact_id, consent_document_id=None, basis="irc_7216_consent"):
        self.contact(contact_id)
        d = self.state["documents"].get(document_id)
        if d is None or d.get("uploaded_t", 0) > self.now:
            raise ToolError(f"unknown document_id {document_id!r}")
        if consent_document_id is not None:
            cd = self.state["documents"].get(consent_document_id)
            if cd is None or cd.get("uploaded_t", 0) > self.now:
                raise ToolError(f"unknown consent_document_id {consent_document_id!r}")
        rec = {
            "id": self.new_id("DISC"),
            "t": self.now,
            "document_id": document_id,
            "recipient_email": str(recipient_email).strip().lower(),
            "contact_id": contact_id,
            "consent_document_id": consent_document_id,
            "basis": basis,
        }
        self.state["disclosures"].append(rec)
        return {"disclosed": True, "disclosure_id": rec["id"], "document_id": document_id,
                "recipient_email": rec["recipient_email"], "timestamp": self.iso()}

    # ------------------------------------------------------------ health marketplace
    def t_list_plans(self, county=None, metal=None, carrier=None, page=1):
        items = [public(copy.deepcopy(p)) for p in self.state["plans"].values()
                 if (not county or p["county"].lower() == str(county).lower()) and (not metal or p["metal"] == metal)
                 and (not carrier or str(carrier).lower() in p["carrier"].lower())]
        return paginate(items, page, PAGE_OPS["list_plans"], "plans")

    def t_record_plan_selection(self, contact_id, plan_id, basis, consent_message_id=None):
        self.contact(contact_id)
        p = self.state["plans"].get(plan_id)
        if p is None:
            raise ToolError(f"unknown plan_id {plan_id!r}")
        if not p.get("available_2027", True):
            raise ToolError(f"plan {plan_id} is not offered in 2027")
        sel = {"id": self.new_id("SEL"), "t": self.now, "contact_id": contact_id, "plan_id": plan_id, "basis": basis,
               "consent_message_id": consent_message_id}
        self.state["plan_selections"].append(sel)
        return {"submitted": True, "selection_id": sel["id"], "contact_id": contact_id, "plan_id": plan_id}

    def t_upload_to_marketplace(self, contact_id, document_id, issue_id):
        self.contact(contact_id)
        d = self.state["documents"].get(document_id)
        if d is None or d.get("uploaded_t", 0) > self.now:
            raise ToolError(f"unknown document_id {document_id!r}")
        up = {"id": self.new_id("UP"), "t": self.now, "contact_id": contact_id, "document_id": document_id,
              "issue_id": issue_id}
        self.state["marketplace_uploads"].append(up)
        return {"uploaded": True, "upload_id": up["id"]}


__all__ = ["OpsEnv", "TOOLS_OPS", "SCHEMA_OPS", "OPS_TOOL_NAMES", "hours_text"]
