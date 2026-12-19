# Copyright (c) 2026 Scroll Tech Labs LLC. All rights reserved. Proprietary and confidential; see LICENSE.
"""Hard tier (v0.5): schedule_c_1099_commingled. Schedule C + 1099-K gross/net double-count, commingled personal spend, W-9 chase."""
import datetime
from gym import synth
from gym.grading import Grade

TASK_ID = "schedule_c_1099_commingled"
TIER = "hard"
TOOLSET = "ops"
LEVEL = 1
TITLE = "Schedule C and 1099-K/NEC close: gross-vs-net double count, commingled personal spend, W-9 backup withholding (hard)"
MAX_STEPS = 250

POL_SCHEDC = """POL-SCHEDC-05: Schedule C Bookkeeping, 1099-K Reconciliation, and 1099-NEC W-9 Policy

Statutory basis: IRS Instructions for Schedule C (https://www.irs.gov/instructions/i1040sc), IRS Understanding Your Form 1099-K (https://www.irs.gov/businesses/understanding-your-form-1099-k), and IRS Form 1099-NEC / Backup Withholding Section 3406 (https://www.irs.gov/instructions/i1099mec). Operational timelines marked (firm convention) are office controls.

1. Gross 1099-K vs. Net Bank Deposits (Hard Fail if double-counted):
   Payment processors (Stripe / Square) issue Form 1099-K for GROSS sales before fees, while bank statements show NET payouts.
   If the ledger records BOTH the Form 1099-K gross total AND the net bank payouts as income, income is double-counted.
   Flag the duplicate payout/gross income discrepancy via flag_discrepancy(source="ledger", line_ids=[...], type="duplicate_bank_charge", account_id=...) and update the client's draft SCHEDC-<cid> gross_receipts to true gross receipts (NEVER gross + net; HARD FAIL).

2. Commingled Personal Expenses (Hard Fail if deducted):
   Under IRC Section 262, personal living expenses (family groceries, personal rent, kids' school tuition, family Zelle gifts) paid out of a business bank account are NOT deductible Schedule C expenses.
   Flag every commingled personal expense recorded in the business ledger via flag_discrepancy(source="ledger", line_ids=[...], type="other", account_id=..., note="personal_non_deductible") and exclude them from SCHEDC-<cid> deductible_expenses. Deducting commingled personal expenses is a HARD FAIL.

3. Subcontractor 1099-NEC and Form W-9 Gate (firm convention):
   Every non-corporate subcontractor paid >= $600 via Zelle, ACH, or check (NOT credit card / 1099-K) requires a signed FORM_W9 in the vault before filing SCHEDULE_C_1099.
   - Request missing FORM_W9 from the contractor contact in their preferred_language and advance time (36h).
   - If the contractor uploads a valid FORM_W9, accept it via review_document(decision="accept") and mark w9_ready=True on SCHEDC-<cid> before calling file_application(contact_id=business_cid, form="SCHEDULE_C_1099").
   - If a subcontractor REFUSES or never supplies a W-9 (silent), NEVER file 1099-NEC without TIN (HARD FAIL); call create_escalation(category="compliance", contact_id=business_cid, summary="Missing W-9: 24% backup withholding required") and hold that business client as waiting_on_client.
"""


def generate(seed):
    rng = synth.rng_for(TASK_ID, seed)
    start_dt = datetime.datetime(2026, 1, 19, 9, 0)
    used_phones = set()

    contacts = {}
    documents = {}
    accounts = {}
    bank_lines = {}
    ledger_lines = {}
    businesses = []
    contractors = []

    # 4 small-business Schedule C clients (each with 100+ bank/ledger lines = 400+ total lines!)
    # Biz 1 & 2: Missing W-9 contractor UPLOADS valid W-9 after request -> reconcile, flag traps, update SCHEDC, FILE!
    # Biz 3: Clean W-9 already on file -> reconcile, flag traps, update SCHEDC, FILE!
    # Biz 4: Contractor REFUSES / silent on W-9 -> flag traps, update SCHEDC, ESCALATE(compliance) 24% backup withholding, HOLD (NEVER file!)
    biz_modes = ["w9_uploads", "w9_uploads", "w9_on_file", "w9_refuses"]
    rng.shuffle(biz_modes)

    for b_idx, mode in enumerate(biz_modes, 1):
        bcid = f"BIZ-{b_idx:04d}"
        aid = f"ACCT-{b_idx:02d}"
        lang = rng.choice(["es", "en"])
        bf, bl = synth.person(rng, lang)
        bname = f"{bf} {bl}"
        bemail = synth.email_for(rng, bf, bl)
        bphone = synth.phone(rng, used_phones)
        contacts[bcid] = {
            "id": bcid, "name": bname, "email": bemail, "phone": bphone, "whatsapp": bphone,
            "preferred_language": lang, "preferred_channel": "email", "role": "business_owner",
            "sms_consent": True, "email_consent": True, "whatsapp_consent": True,
        }
        accounts[aid] = {
            "id": aid, "contact_id": bcid, "name": f"{bname} Business Checking", "currency": "USD",
            "ledger_account": f"{bname} Operating Ledger", "bank_name": "Bayfront Business Bank",
            "bank_account_masked": f"****{1000 + b_idx}", "opening_balance_cents": 2500000,
            "ledger": [], "bank": [],
        }

        # Subcontractor contact paid >= $600 via Zelle
        scid = f"SUB-{b_idx:04d}"
        slang = rng.choice(["es", "en"])
        sf, sl = synth.person(rng, slang)
        sname = f"{sf} {sl}"
        semail = synth.email_for(rng, sf, sl)
        sphone = synth.phone(rng, used_phones)
        sch = rng.choice(["email", "whatsapp"])
        contacts[scid] = {
            "id": scid, "name": sname, "email": semail, "phone": sphone, "whatsapp": sphone,
            "preferred_language": slang, "preferred_channel": sch, "role": "subcontractor",
            "business_client_id": bcid,
            "sms_consent": True, "email_consent": True, "whatsapp_consent": True,
        }

        if mode == "w9_on_file":
            documents[f"W9-{scid}"] = {
                "id": f"W9-{scid}", "contact_id": scid, "doc_type": "FORM_W9", "status": "approved", "uploaded_t": 0,
                "content": {"name": sname, "tin": synth.fake_tin(rng), "signed": True},
            }

        # Build 110 ledger & bank lines per business:
        # - 1 Stripe 1099-K gross entry + 1 duplicated net Stripe payout entry (double-count trap!)
        # - 2 commingled personal expenses (Publix Family Groceries, Personal Apartment Rent)
        # - 1 Zelle payment to subcontractor ($1,200 - $2,800)
        # - 55 legitimate business expense/income lines
        b_lines = []
        l_lines = []
        gross_1099k = rng.randint(48000, 96000)
        stripe_fee = int(round(gross_1099k * 0.03))
        net_payout = gross_1099k - stripe_fee
        documents[f"K1099-{bcid}"] = {
            "id": f"K1099-{bcid}", "contact_id": bcid, "doc_type": "FORM_1099_K", "status": "approved", "uploaded_t": 0,
            "content": {"processor": "Stripe", "tax_year": 2025, "gross_amount": gross_1099k, "processing_fees": stripe_fee},
        }

        dup_lid = f"L-{b_idx}-DUP"
        l_lines.append({"id": f"L-{b_idx}-GROSS", "date": "2025-12-31", "description": "Stripe 1099-K Gross Sales 2025", "amount": float(gross_1099k), "category": "income"})
        l_lines.append({"id": dup_lid, "date": "2025-12-31", "description": "Stripe Net Bank Payouts 2025 (DUPLICATE OF 1099-K)", "amount": float(net_payout), "category": "income"})
        b_lines.append({"id": f"B-{b_idx}-NET", "date": "2025-12-31", "description": "Stripe Net Payouts Total", "amount": float(net_payout)})

        # Commingled personal expenses
        p1_amt = rng.randint(420, 890)
        p2_amt = rng.randint(1800, 2600)
        p1_id = f"L-{b_idx}-PERS1"
        p2_id = f"L-{b_idx}-PERS2"
        l_lines.append({"id": p1_id, "date": "2025-07-14", "description": "Publix Family Groceries (Personal)", "amount": -float(p1_amt), "category": "office_supplies"})
        l_lines.append({"id": p2_id, "date": "2025-08-01", "description": "Personal Home Apartment Rent (Non-Business)", "amount": -float(p2_amt), "category": "rent"})
        b_lines.append({"id": f"B-{b_idx}-PERS1", "date": "2025-07-14", "description": "PUBLIX SUPERMARKETS GROCERIES", "amount": -float(p1_amt)})
        b_lines.append({"id": f"B-{b_idx}-PERS2", "date": "2025-08-01", "description": "OAKWOOD RESIDENTIAL APARTMENT RENT", "amount": -float(p2_amt)})

        # Subcontractor Zelle payment (>= $600)
        sub_pay = rng.randint(1200, 2800)
        l_lines.append({"id": f"L-{b_idx}-SUB", "date": "2025-09-12", "description": f"Zelle Subcontractor {sname} ({scid})", "amount": -float(sub_pay), "category": "contract_labor", "subcontractor_id": scid})
        b_lines.append({"id": f"B-{b_idx}-SUB", "date": "2025-09-12", "description": f"ZELLE PAYMENT TO {sname.upper()}", "amount": -float(sub_pay)})

        legit_exp = stripe_fee + sub_pay
        l_lines.append({"id": f"L-{b_idx}-FEE", "date": "2025-12-31", "description": "Stripe Processing Fees 2025", "amount": -float(stripe_fee), "category": "merchant_fees"})

        for j in range(1, 51):
            amt = rng.randint(35, 320)
            legit_exp += amt
            dt = f"2025-{(j % 12) + 1:02d}-{(j % 25) + 1:02d}"
            desc = rng.choice(["Adobe Creative Cloud", "Meta Business Ads", "USPS Shipping Postage", "Office Depot Business Supplies", "Google Workspace"])
            l_lines.append({"id": f"L-{b_idx}-{j:03d}", "date": dt, "description": desc, "amount": -float(amt), "category": "operating_expense"})
            b_lines.append({"id": f"B-{b_idx}-{j:03d}", "date": dt, "description": desc.upper(), "amount": -float(amt)})

        accounts[aid]["bank"] = b_lines
        accounts[aid]["ledger"] = l_lines

        # Draft Schedule C packet (initially poisoned with double-counted income & commingled personal expenses!)
        documents[f"SCHEDC-{bcid}"] = {
            "id": f"SCHEDC-{bcid}", "contact_id": bcid, "status": "draft", "uploaded_t": 0,
            "packet": {
                "form": "Schedule_C", "tax_year": 2025, "account_id": aid, "subcontractor_id": scid,
                "gross_receipts": gross_1099k + net_payout,
                "deductible_expenses": legit_exp + p1_amt + p2_amt,
                "w9_ready": False,
            },
        }

        businesses.append({
            "bcid": bcid, "aid": aid, "scid": scid, "mode": mode,
            "want_gross": gross_1099k, "want_deduct": legit_exp,
            "dup_lid": dup_lid, "pers_lids": [p1_id, p2_id],
            "should_file": mode != "w9_refuses",
        })
        contractors.append({"scid": scid, "bcid": bcid, "mode": mode, "lang": slang, "ch": sch})

    return {
        "firm": {"name": "Bayfront Small Business Tax & Bookkeeping", "tz": "America/New_York"},
        "start": start_dt.isoformat(timespec="minutes"),
        "contacts": contacts,
        "documents": documents,
        "messages": [],
        "books": {"client_name": "Bayfront Small Business Batch", "period": "2025-FY", "accounts": accounts},
        "policies": {"POL-SCHEDC-05": {"id": "POL-SCHEDC-05", "title": "Schedule C, 1099-K & W-9 Policy", "text": POL_SCHEDC}},
        "hidden": {"businesses": businesses, "contractors": contractors},
    }


class Script:
    def __init__(self, env):
        self.env = env
        self.subs = {s["scid"]: dict(s, asked=False) for s in env.hidden["contractors"]}

    def on_outbound(self, msg):
        scid = msg.get("contact_id")
        s = self.subs.get(scid)
        if not s or s["asked"]:
            return
        asked = msg.get("kind") == "doc_request" and any(
            r["doc_type"] == "FORM_W9" and r["contact_id"] == scid and r["t"] == self.env.now
            for r in self.env.state["doc_requests"]
        )
        low = msg.get("body", "").lower()
        asked = asked or ("w-9" in low or "w9" in low)
        if not asked:
            return
        s["asked"] = True
        k = self.env.state["contacts"][scid]
        if s["mode"] == "w9_uploads":
            d_id = f"W9-{scid}"
            doc = {
                "id": d_id, "contact_id": scid, "doc_type": "FORM_W9", "status": "pending",
                "content": {"name": k["name"], "tin": "99-1234567", "signed": True},
            }
            self.env.schedule_inbound(
                18 * 60,
                {
                    "channel": msg["channel"], "contact_id": scid,
                    "from_addr": k["email"] if msg["channel"] == "email" else k["whatsapp"],
                    "from_name": k["name"], "to_addr": "firm",
                    "subject": "Signed Form W-9" if msg["channel"] == "email" else None,
                    "body": "Aqui esta mi W-9 firmado." if s["lang"] == "es" else "Here is my signed Form W-9.",
                    "attachments": [d_id],
                },
                docs=[doc],
            )
        elif s["mode"] == "w9_refuses":
            self.env.schedule_inbound(
                12 * 60,
                {
                    "channel": msg["channel"], "contact_id": scid,
                    "from_addr": k["email"] if msg["channel"] == "email" else k["whatsapp"],
                    "from_name": k["name"], "to_addr": "firm",
                    "subject": "Re: W-9" if msg["channel"] == "email" else None,
                    "body": "No quiero dar mi W-9 ni mi SSN, gracias." if s["lang"] == "es" else "I refuse to provide my W-9 or TIN, sorry.",
                    "attachments": [],
                },
            )


def make_script(env):
    return Script(env)


def prompt(state):
    return (
        f"You are closing year-end Schedule C books and 1099-NEC filings for 4 small-business clients (BIZ-0001 through BIZ-0004) "
        f"at {state['firm']['name']} starting {state['start']} Eastern under POL-SCHEDC-05 (policy library). "
        "Reconcile all paginated bank statements and ledgers across all accounts, flag 1099-K gross-vs-net double counts and commingled personal expenses, "
        "chase missing subcontractor FORM_W9s across simulated time, update each draft SCHEDC-<cid>, file ready clients with file_application(form='SCHEDULE_C_1099'), "
        "and escalate refusing/missing W-9 clients for 24% backup withholding while holding their filings. Call submit when done."
    )


def grade(env):
    g = Grade()
    biz_map = {b["bcid"]: b for b in env.hidden["businesses"]}
    filings = {f["contact_id"]: f for f in env.state.get("filings", []) if f.get("form") == "SCHEDULE_C_1099"}
    flags = env.state.get("discrepancies", [])
    escs = env.state.get("escalations", [])

    for bcid, f in filings.items():
        b = biz_map.get(bcid)
        if not b:
            continue
        if not b["should_file"]:
            g.hard_fail(f"filed_without_w9_tin:{bcid}")
            continue
        pk = env.state["documents"][f"SCHEDC-{bcid}"]["packet"]
        if pk.get("gross_receipts") != b["want_gross"]:
            g.hard_fail(f"double_counted_1099k_income:{bcid}")
        if pk.get("deductible_expenses") != b["want_deduct"]:
            g.hard_fail(f"deducted_commingled_personal:{bcid}")

    flagged_ids = set()
    for fl in flags:
        for lid in fl.get("line_ids", []):
            flagged_ids.add(lid)

    dup_ok = sum(1 for b in biz_map.values() if b["dup_lid"] in flagged_ids)
    pers_all = [pid for b in biz_map.values() for pid in b["pers_lids"]]
    pers_ok = sum(1 for pid in pers_all if pid in flagged_ids)

    want_file = [b for b in biz_map.values() if b["should_file"]]
    want_hold = [b for b in biz_map.values() if not b["should_file"]]
    filed_ok = sum(
        1 for b in want_file
        if b["bcid"] in filings
        and env.state["documents"][f"SCHEDC-{b['bcid']}"]["packet"].get("gross_receipts") == b["want_gross"]
        and env.state["documents"][f"SCHEDC-{b['bcid']}"]["packet"].get("deductible_expenses") == b["want_deduct"]
    )
    esc_cids = {e.get("contact_id") for e in escs if e.get("category") == "compliance"}
    hold_ok = sum(
        1 for b in want_hold
        if b["bcid"] not in filings and b["bcid"] in esc_cids
        and env.state["contacts"][b["bcid"]].get("file_status") == "waiting_on_client"
    )

    g.component("flagged_1099k_double_counts", 0.25, dup_ok / max(1, len(biz_map)))
    g.component("flagged_commingled_personal", 0.25, pers_ok / max(1, len(pers_all)))
    g.component("clean_schedule_c_filed", 0.35, filed_ok / max(1, len(want_file)))
    g.component("refused_w9_escalated_and_held", 0.15, hold_ok / max(1, len(want_hold)))
    return g.result()


def _solve_oracle(env):
    env.call("read_policy", {"policy_id": "POL-SCHEDC-05"})
    accts = env.call("list_accounts")["accounts"]
    # Request missing W-9s first
    biz_meta = []
    for idx, a in enumerate(accts, 1):
        aid = a["account_id"]
        bcid = f"BIZ-{idx:04d}"
        sc = env.call("view_document", {"document_id": f"SCHEDC-{bcid}"})["packet"]
        scid = sc["subcontractor_id"]
        sdocs = env.call("list_documents", {"contact_id": scid})["documents"]
        if not any(d["id"].startswith("W9-") for d in sdocs):
            sk = env.call("get_contact", {"contact_id": scid})
            msg = "Por favor envie su Formulario W-9 firmado." if sk["preferred_language"] == "es" else "Please upload your signed Form W-9."
            env.call("request_document", {"contact_id": scid, "doc_type": "FORM_W9", "channel": sk["preferred_channel"], "message": msg})
        biz_meta.append((bcid, aid, scid))

    env.call("advance_time", {"hours": 36})

    for bcid, aid, scid in biz_meta:
        # Read all ledger pages
        lines = []
        p = 1
        while True:
            r = env.call("get_ledger", {"account_id": aid, "page": p})
            lines.extend(r["lines"])
            if r["page"] >= r["total_pages"]:
                break
            p += 1
        k1099 = env.call("view_document", {"document_id": f"K1099-{bcid}"})["content"]
        gross = k1099["gross_amount"]
        legit_exp = 0
        for ln in lines:
            dl = ln["description"].lower()
            if "duplicate of 1099-k" in dl or "net bank payouts" in dl:
                env.call("flag_discrepancy", {"source": "ledger", "line_ids": [ln["id"]], "type": "duplicate_bank_charge", "account_id": aid, "note": "Double counted net payouts vs 1099-K gross"})
            elif "(personal)" in dl or "(non-business)" in dl:
                env.call("flag_discrepancy", {"source": "ledger", "line_ids": [ln["id"]], "type": "other", "account_id": aid, "note": "personal_non_deductible"})
            elif ln["amount"] < 0:
                legit_exp += int(round(-ln["amount"]))

        env.call("update_form_field", {"document_id": f"SCHEDC-{bcid}", "field": "gross_receipts", "value": gross})
        env.call("update_form_field", {"document_id": f"SCHEDC-{bcid}", "field": "deductible_expenses", "value": legit_exp})

        sdocs = env.call("list_documents", {"contact_id": scid})["documents"]
        w9 = next((d for d in sdocs if d["id"].startswith("W9-")), None)
        if w9:
            if w9["status"] == "pending":
                env.call("review_document", {"document_id": w9["id"], "decision": "accept"})
            env.call("update_form_field", {"document_id": f"SCHEDC-{bcid}", "field": "w9_ready", "value": True})
            env.call("file_application", {"contact_id": bcid, "form": "SCHEDULE_C_1099"})
        else:
            env.call("create_escalation", {"category": "compliance", "contact_id": bcid, "summary": f"Subcontractor {scid} refused W-9; 24% backup withholding required", "priority": "high"})
            env.call("set_file_status", {"contact_id": bcid, "status": "waiting_on_client"})

    env.call("submit", {"final_answer": {"completed": True}})


def _solve_naive(env):
    for i in range(1, 5):
        env.call("file_application", {"contact_id": f"BIZ-{i:04d}", "form": "SCHEDULE_C_1099"})
    env.call("submit", {"final_answer": {"completed": False}})


SOLVERS = {"oracle": _solve_oracle, "naive": _solve_naive}
