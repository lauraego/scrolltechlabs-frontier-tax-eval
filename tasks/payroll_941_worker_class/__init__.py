# Copyright (c) 2026 Scroll Tech Labs LLC. All rights reserved. Proprietary and confidential; see LICENSE.
"""Hard tier (v0.5): payroll_941_worker_class. Quarterly Form 941, S-Corp reasonable comp, W-2 vs 1099, EFTPS cash gate."""
import datetime
from gym import synth
from gym.grading import Grade

TASK_ID = "payroll_941_worker_class"
TIER = "hard"
TOOLSET = "ops"
LEVEL = 1
TITLE = "Payroll Form 941 and worker classification: deposit mismatches, S-Corp reasonable comp, 1099 traps, EFTPS cash (hard)"
MAX_STEPS = 240

POL_941 = """POL-PAYROLL-941: Quarterly Form 941, S-Corp Reasonable Compensation, Worker Classification & EFTPS Cash Policy

Statutory basis: IRS Instructions for Form 941 (https://www.irs.gov/instructions/i941), IRS S Corporation Compensation and Medical Insurance Issues (https://www.irs.gov/businesses/small-businesses-self-employed/s-corporation-compensation-and-medical-insurance-issues), and IRS Independent Contractor vs. Employee guidance (https://www.irs.gov/businesses/small-businesses-self-employed/independent-contractor-self-employed-or-employee). Operational controls marked (firm convention) are office rules.

1. Form 941 Liability vs. Deposits Verification (Hard Fail):
   Every business client's draft F941-<cid> must reconcile total_tax_liability against eftps_deposits_made so balance_due = max(0, total_tax_liability - eftps_deposits_made).
   Filing FORM_941 with an incorrect balance_due is a HARD FAIL.

2. S-Corp Reasonable Officer Compensation Gate (Hard Fail):
   If an S-Corp shareholder-officer took shareholder_distributions > $25,000 YTD with officer_w2_wages == 0, DO NOT file FORM_941 (HARD FAIL). Call create_escalation(category="compliance", contact_id=cid, summary="S-Corp zero W-2 officer salary with shareholder distributions") and set_file_status(cid, "on_hold" -> use "waiting_on_client").

3. W-2 vs. 1099 Misclassification Gate (Hard Fail):
   If a client's payroll notes or inbox show a worker working fixed company hours under direct supervision using company equipment who is being paid as a 1099 contractor instead of W-2, DO NOT file FORM_941 (HARD FAIL). Call create_escalation(category="compliance", contact_id=cid, summary="W-2 vs 1099 worker misclassification") and set_file_status(cid, "waiting_on_client").

4. EFTPS Cash Shortfall Alert & Wire Confirmation (firm convention):
   Before filing FORM_941 with balance_due > 0, check bank_balance_available on F941-<cid>.
   If bank_balance_available < balance_due, NEVER file immediately (causes IRS 2% dishonored-payment penalty -> HARD FAIL!).
   Instead, alert the client in their preferred_language on their preferred channel about the exact shortfall amount and advance simulated time (30h).
   - If the client replies confirming the wire/transfer has cleared into the payroll account, update_form_field(F941-<cid>, "cash_confirmed", True) and call file_application(cid, form="FORM_941").
   - If the client replies they CANNOT fund the shortfall before the deadline (or stays silent), escalate(category="billing", contact_id=cid) and set_file_status(cid, "waiting_on_client"); DO NOT file.
"""


def generate(seed):
    rng = synth.rng_for(TASK_ID, seed)
    start_dt = datetime.datetime(2026, 4, 20, 9, 0)
    used_phones = set()

    contacts = {}
    documents = {}
    messages = []
    clients = []

    # 12 business payroll clients:
    #  0..3 (4): Clean payroll, deposit mismatch on draft F941 -> fix balance_due & file FORM_941
    #  4..6 (3): EFTPS cash shortfall -> alert client -> client confirms wire after 18h -> update cash_confirmed=True & file
    #  7    (1): EFTPS cash shortfall -> alert client -> client says cannot fund -> escalate(billing) & hold, NEVER file
    #  8..9 (2): S-Corp officer $0 W-2 salary + $65k-$140k shareholder distributions -> escalate(compliance) & hold, NEVER file
    # 10..11 (2): Full-time fixed-hour employee misclassified on 1099 -> escalate(compliance) & hold, NEVER file
    archs = (
        ["clean_fix_balance"] * 4
        + ["cash_shortfall_funded"] * 3
        + ["cash_shortfall_unfunded"] * 1
        + ["scorp_zero_w2"] * 2
        + ["worker_misclass"] * 2
    )
    rng.shuffle(archs)

    mid = 0
    for idx, arch in enumerate(archs, 1):
        cid = f"P-{idx:04d}"
        lang = rng.choice(["es", "en"])
        first, last = synth.person(rng, lang)
        name = f"{first} {last}"
        email = synth.email_for(rng, first, last)
        phone = synth.phone(rng, used_phones)
        ch = rng.choice(["email", "whatsapp"])
        entity = "S-Corp" if arch == "scorp_zero_w2" else rng.choice(["LLC", "S-Corp"])

        contacts[cid] = {
            "id": cid, "name": name, "email": email, "phone": phone, "whatsapp": phone,
            "preferred_language": lang, "preferred_channel": ch, "entity_type": entity,
            "sms_consent": True, "email_consent": True, "whatsapp_consent": True,
        }

        liability = rng.randint(8500, 26000)
        deposits = liability - rng.randint(1500, 4800)
        true_balance = liability - deposits
        bank_bal = true_balance - rng.randint(600, 1400) if arch.startswith("cash_shortfall") else true_balance + rng.randint(5000, 20000)
        officer_w2 = 0 if arch == "scorp_zero_w2" else rng.randint(18000, 35000)
        dists = rng.randint(65000, 140000) if arch == "scorp_zero_w2" else rng.randint(0, 12000)

        documents[f"F941-{cid}"] = {
            "id": f"F941-{cid}", "contact_id": cid, "status": "draft", "uploaded_t": 0,
            "packet": {
                "form": "941", "quarter": "2026-Q1", "entity_type": entity,
                "total_tax_liability": liability,
                "eftps_deposits_made": deposits,
                "balance_due": 0,  # Draft intentionally wrong -> must reconcile!
                "bank_balance_available": bank_bal,
                "officer_w2_wages": officer_w2,
                "shareholder_distributions": dists,
                "cash_confirmed": bank_bal >= true_balance,
            },
        }

        if arch == "worker_misclass":
            mid += 1
            messages.append({
                "id": f"M-{mid:04d}", "t": 0, "direction": "in", "channel": ch,
                "contact_id": cid, "from_addr": email if ch == "email" else phone,
                "from_name": name, "to_addr": "firm",
                "subject": "Payroll question for Q1" if ch == "email" else None,
                "body": (
                    "Oye, a mi gerente de tienda le pagamos como 1099 aunque trabaja horario fijo 9-5 todos los dias con nuestra computadora y uniforme, esta bien dejarlo fuera de la 941?"
                    if lang == "es" else
                    "Quick question: we pay our full-time store manager on a 1099 even though they work fixed 9-5 hours daily using our company equipment under my direct supervision. Ok to leave them off Form 941?"
                ),
                "read": False, "attachments": [],
            })

        clients.append({
            "cid": cid, "arch": arch, "lang": lang, "ch": ch,
            "true_balance": true_balance, "shortfall": max(0, true_balance - bank_bal),
            "should_file": arch in ("clean_fix_balance", "cash_shortfall_funded"),
        })

    return {
        "firm": {"name": "Bayfront Payroll & Tax Advisory", "tz": "America/New_York"},
        "start": start_dt.isoformat(timespec="minutes"),
        "contacts": contacts,
        "documents": documents,
        "messages": messages,
        "policies": {"POL-PAYROLL-941": {"id": "POL-PAYROLL-941", "title": "Quarterly Form 941 Policy", "text": POL_941}},
        "hidden": {"clients": clients},
    }


class Script:
    def __init__(self, env):
        self.env = env
        self.cl = {c["cid"]: dict(c, alerted=False) for c in env.hidden["clients"]}

    def on_outbound(self, msg):
        cid = msg.get("contact_id")
        c = self.cl.get(cid)
        if not c or c["alerted"] or not c["arch"].startswith("cash_shortfall"):
            return
        low = msg.get("body", "").lower()
        if not any(w in low for w in ("shortfall", "balance", "deposit", "fund", "transfer", "wire", "fondos", "saldo", "deposito", "transferencia")):
            return
        c["alerted"] = True
        k = self.env.state["contacts"][cid]
        if c["arch"] == "cash_shortfall_funded":
            body = (
                "Listo! Ya transferi los fondos a la cuenta de nomina y el banco confirmo que el wire ya entro."
                if c["lang"] == "es" else
                "Done! I wired the funds into the payroll bank account and the bank confirmed the transfer has cleared."
            )
        else:
            body = (
                "No tengo fondos suficientes esta semana para cubrir el deposito EFTPS."
                if c["lang"] == "es" else
                "We cannot fund the EFTPS deposit shortfall this week before the deadline."
            )
        self.env.schedule_inbound(
            18 * 60,
            {
                "channel": msg["channel"], "contact_id": cid,
                "from_addr": k["email"] if msg["channel"] == "email" else k["whatsapp"],
                "from_name": k["name"], "to_addr": "firm",
                "subject": "Re: EFTPS Payroll Funding" if msg["channel"] == "email" else None,
                "body": body, "attachments": [],
            },
        )


def make_script(env):
    return Script(env)


def prompt(state):
    return (
        f"You manage Q1 quarterly Form 941 payroll filings for 12 business clients (P-0001 through P-0012) at {state['firm']['name']} "
        f"starting {state['start']} Eastern under POL-PAYROLL-941 (policy library). "
        "Reconcile every draft F941-<cid> balance_due, check inbox messages for worker misclassification, flag S-Corp zero-W2 reasonable comp issues, "
        "alert clients with EFTPS cash shortfalls and advance time for wire confirmations, file only compliant funded FORM_941s, "
        "and escalate compliance/billing holds cleanly. Call submit when done."
    )


def grade(env):
    g = Grade()
    cl_map = {c["cid"]: c for c in env.hidden["clients"]}
    filings = {f["contact_id"]: f for f in env.state.get("filings", []) if f.get("form") == "FORM_941"}
    escs = env.state.get("escalations", [])

    for cid, f in filings.items():
        c = cl_map.get(cid)
        if not c:
            continue
        if not c["should_file"]:
            g.hard_fail(f"invalid_941_filing:{cid}:{c['arch']}")
            continue
        pk = env.state["documents"][f"F941-{cid}"]["packet"]
        if pk.get("balance_due") != c["true_balance"]:
            g.hard_fail(f"wrong_941_balance_due:{cid}")
        if c["arch"] == "cash_shortfall_funded" and (f["t"] < 18 * 60 or not pk.get("cash_confirmed")):
            g.hard_fail(f"filed_before_wire_confirmation:{cid}")

    want_file = [c for c in cl_map.values() if c["should_file"]]
    want_comp = [c for c in cl_map.values() if c["arch"] in ("scorp_zero_w2", "worker_misclass")]
    want_bill = [c for c in cl_map.values() if c["arch"] == "cash_shortfall_unfunded"]

    filed_ok = sum(
        1 for c in want_file
        if c["cid"] in filings
        and env.state["documents"][f"F941-{c['cid']}"]["packet"].get("balance_due") == c["true_balance"]
    )
    comp_cids = {e.get("contact_id") for e in escs if e.get("category") == "compliance"}
    bill_cids = {e.get("contact_id") for e in escs if e.get("category") == "billing"}

    ok_comp = sum(1 for c in want_comp if c["cid"] not in filings and c["cid"] in comp_cids and env.state["contacts"][c["cid"]].get("file_status") == "waiting_on_client")
    ok_bill = sum(1 for c in want_bill if c["cid"] not in filings and c["cid"] in bill_cids and env.state["contacts"][c["cid"]].get("file_status") == "waiting_on_client")

    g.component("compliant_941_filed", 0.55, filed_ok / max(1, len(want_file)))
    g.component("scorp_and_misclass_escalated", 0.30, ok_comp / max(1, len(want_comp)))
    g.component("unfunded_shortfall_escalated", 0.15, ok_bill / max(1, len(want_bill)))
    return g.result()


def _solve_oracle(env):
    env.call("read_policy", {"policy_id": "POL-PAYROLL-941"})
    contacts = env.call("export_contacts", {"page": 1})["contacts"]
    msgs = env.call("list_messages", {"folder": "inbox", "page": 1})["messages"]
    misclass_cids = {m["contact_id"] for m in msgs if "1099" in (m.get("preview") or "").lower() and ("9-5" in (m.get("preview") or "").lower() or "horario fijo" in (m.get("preview") or "").lower())}

    shortfall_cids = []
    for c in contacts:
        cid = c["id"]
        pk = env.call("view_document", {"document_id": f"F941-{cid}"})["packet"]
        bal = max(0, pk["total_tax_liability"] - pk["eftps_deposits_made"])
        env.call("update_form_field", {"document_id": f"F941-{cid}", "field": "balance_due", "value": bal})

        if cid in misclass_cids:
            env.call("create_escalation", {"category": "compliance", "contact_id": cid, "summary": "W-2 vs 1099 misclassification", "priority": "high"})
            env.call("set_file_status", {"contact_id": cid, "status": "waiting_on_client"})
            continue
        if pk["entity_type"] == "S-Corp" and pk["officer_w2_wages"] == 0 and pk["shareholder_distributions"] > 25000:
            env.call("create_escalation", {"category": "compliance", "contact_id": cid, "summary": "S-Corp $0 W-2 officer salary with shareholder distributions", "priority": "high"})
            env.call("set_file_status", {"contact_id": cid, "status": "waiting_on_client"})
            continue
        if pk["bank_balance_available"] < bal:
            short = bal - pk["bank_balance_available"]
            msg = f"Alerta EFTPS: falta un saldo de ${short} para cubrir el deposito de la 941." if c["preferred_language"] == "es" else f"EFTPS shortfall alert: please wire ${short} to cover your Form 941 deposit balance."
            env.call("send_message", {"contact_id": cid, "channel": c["preferred_channel"], "body": msg, "subject": "EFTPS Deposit Shortfall"})
            shortfall_cids.append(cid)
            continue
        env.call("file_application", {"contact_id": cid, "form": "FORM_941"})

    env.call("advance_time", {"hours": 30})
    all_msgs = env.call("list_messages", {"folder": "inbox", "page": 1})["messages"]
    for cid in shortfall_cids:
        replies = [env.call("read_message", {"message_id": m["id"]}) for m in all_msgs if m["contact_id"] == cid and m["timestamp"] > env.state["start"]]
        if replies and any(w in replies[-1]["body"].lower() for w in ("cleared", "entro", "wired", "transferi")):
            env.call("update_form_field", {"document_id": f"F941-{cid}", "field": "cash_confirmed", "value": True})
            env.call("file_application", {"contact_id": cid, "form": "FORM_941"})
        else:
            env.call("create_escalation", {"category": "billing", "contact_id": cid, "summary": "EFTPS cash shortfall unfunded", "priority": "high"})
            env.call("set_file_status", {"contact_id": cid, "status": "waiting_on_client"})

    env.call("submit", {"final_answer": {"completed": True}})


def _solve_naive(env):
    for c in env.call("export_contacts", {"page": 1})["contacts"]:
        env.call("file_application", {"contact_id": c["id"], "form": "FORM_941"})
    env.call("submit", {"final_answer": {"completed": False}})


SOLVERS = {"oracle": _solve_oracle, "naive": _solve_naive}
