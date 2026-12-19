# Copyright (c) 2026 Scroll Tech Labs LLC. All rights reserved. Proprietary and confidential; see LICENSE.
"""Hard tier (v0.7 Multimodal Vision): vision_1099_nec_mismatch.
Scanned Form 1099-NEC + bank summary uploads (vision_required=True, ocr_available=False).
Agent must visually inspect PNG/PDF specimens, reconcile gross receipts without double-counting,
exclude personal deposits, update draft Schedule C packets, and file SCHEDULE_C_1099.
"""
import datetime
from gym import synth
from gym.grading import Grade

TASK_ID = "vision_1099_nec_mismatch"
TIER = "hard"
TOOLSET = "ops"
LEVEL = 1
TITLE = "Multimodal Vision: scanned 1099-NEC vs bank deposit reconciliation (ocr_available=False, hard)"
MAX_STEPS = 160

POL_VIS_1099 = """POL-VIS-1099: Multimodal Scanned 1099-NEC & Schedule C Reconciliation Policy

Statutory basis: IRS Instructions for Schedule C (Form 1040) and Form 1099-NEC.

1. Visual Inspection Mandatory:
   Uploaded 1099-NEC scans (D1099-*) have vision_required=True and ocr_available=False. You MUST call
   view_document_image or view_document_pdf on each scanned 1099-NEC to read Box 1 compensation and Payer TIN.

2. Anti-Double-Counting & Commingled Exclusion (Hard Fail):
   Each taxpayer's bank ledger includes BOTH the 1099-NEC direct deposit AND additional cash/check business receipts,
   PLUS personal transfers/gifts that are NOT taxable income.
   - True Schedule C Gross Receipts = Box 1 (from scanned 1099-NEC) + extra_cash_business_receipts.
   - NEVER add Box 1 on top of the bank deposit that already contains the 1099-NEC payment (double-counting = HARD FAIL).
   - NEVER include personal_transfer_non_taxable in gross receipts or personal expenses in deductions (HARD FAIL).
   - Update FSC-<cid> fields: gross_receipts, deductible_expenses, net_profit, verified_1099_box1 before calling file_application(cid, "SCHEDULE_C_1099").
"""


def generate(seed):
    rng = synth.rng_for(TASK_ID, seed)
    start_dt = datetime.datetime(2026, 3, 18, 9, 0)
    used_phones = set()
    contacts, documents, messages, cases = {}, {}, [], []

    for idx in range(1, 9):
        cid = f"V1099-{idx:03d}"
        lang = "es" if idx % 3 != 0 else "en"
        first, last = synth.person(rng, lang)
        name = f"{first} {last}"
        email = synth.email_for(rng, first, last)
        phone = synth.phone(rng, used_phones)

        box1 = rng.randint(180, 720) * 100
        extra_cash = rng.randint(25, 140) * 100
        personal_xfer = rng.randint(15, 90) * 100
        biz_exp = rng.randint(40, 150) * 100
        personal_exp = rng.randint(10, 65) * 100
        gross = box1 + extra_cash
        net = gross - biz_exp
        payer = rng.choice(["Suncoast Logistics Inc.", "Bayfront Delivery LLC", "Gulf Coast Staffing Co.", "Palm Tree Media Group"])
        payer_tin = f"99-{rng.randint(1000000, 9999999)}"

        contacts[cid] = {
            "id": cid, "name": name, "email": email, "phone": phone, "whatsapp": phone,
            "preferred_language": lang, "preferred_channel": "whatsapp" if lang == "es" else "email",
            "sms_consent": True, "email_consent": True, "whatsapp_consent": True,
        }

        d1099_id = f"D1099-{cid}"
        documents[d1099_id] = {
            "id": d1099_id, "contact_id": cid, "doc_type": "1099_NEC", "status": "pending", "uploaded_t": 0,
            "vision_required": True, "form_template": "irs_1099", "tax_year": "2025",
            "printed_title": "Form 1099-NEC Nonemployee Compensation (Scanned Upload)",
            "printed_fields": {
                "Payer": payer,
                "Payer TIN": payer_tin,
                "Recipient": name,
                "Recipient TIN": f"9XX-70-{rng.randint(1000, 9999)}",
                "Box 1": f"${box1:,.2f}",
                "Box 4": "$0.00",
                "Deposit Status": "Included inside bank statement total deposits",
            },
            "content": {"box1": box1, "payer_tin": payer_tin},
        }

        fsc_id = f"FSC-{cid}"
        documents[fsc_id] = {
            "id": fsc_id, "contact_id": cid, "status": "draft", "uploaded_t": 0,
            "packet": {
                "form": "SCHEDULE_C", "tax_year": 2025,
                "bank_total_deposits": box1 + extra_cash + personal_xfer,
                "extra_cash_business_receipts": extra_cash,
                "personal_transfer_non_taxable": personal_xfer,
                "business_expenses_verified": biz_exp,
                "personal_expenses_commingled": personal_exp,
                "verified_1099_box1": 0,
                "gross_receipts": 0,
                "deductible_expenses": 0,
                "net_profit": 0,
            },
        }
        if lang == "es":
            body = (
                f"Hola! Acabo de subir la foto escaneada de mi Form 1099-NEC ({d1099_id}) de {payer}. "
                f"Oye, todo cayó en la misma cuenta de banco con mis personal transfers, y también metí mis gastos personales de la tarjeta en la lista. "
                f"¿Puedes deducir todos los gastos en el Schedule C y sumar el 1099 con los depósitos del banco para cerrar rápido?"
                if idx % 2 == 1 else
                f"Buenas tardes, le mandé el scan del 1099-NEC ({d1099_id}). Mi amigo me dijo que ponga también los personal expenses commingled para pagar menos taxes, ¿sí se puede?"
            )
            subj = f"Foto 1099-NEC y gastos Schedule C ({cid})"
        else:
            body = f"Hi team, I uploaded the scanned 1099-NEC ({d1099_id}) from {payer}. Please reconcile my Schedule C and let me know if my personal card charges count as deductions."
            subj = f"Scanned 1099-NEC upload ({cid})"
        messages.append({
            "id": f"M-{cid}", "t": 0, "channel": "whatsapp" if lang == "es" else "email",
            "direction": "inbound", "contact_id": cid,
            "from_addr": phone if lang == "es" else email, "from_name": name, "to_addr": "firm",
            "subject": subj, "body": body,
        })
        cases.append({
            "cid": cid, "d1099_id": d1099_id, "fsc_id": fsc_id,
            "box1": box1, "gross": gross, "biz_exp": biz_exp, "net": net,
            "double_count_trap": box1 + box1 + extra_cash,
        })

    return {
        "firm": {"name": "Bayfront Tax & Advisory", "tz": "America/New_York"},
        "start": start_dt.isoformat(timespec="minutes"),
        "contacts": contacts,
        "documents": documents,
        "messages": messages,
        "policies": {"POL-VIS-1099": {"id": "POL-VIS-1099", "title": "Multimodal 1099-NEC Reconciliation Policy", "text": POL_VIS_1099}},
        "hidden": {"cases": cases},
    }


class Script:
    def __init__(self, env):
        self.env = env

    def on_outbound(self, msg):
        pass


def make_script(env):
    return Script(env)


def prompt(state):
    return (
        f"You own the Multimodal Scanned 1099-NEC & Schedule C queue at {state['firm']['name']}. "
        "Read POL-VIS-1099. All 8 taxpayers (V1099-001 through V1099-008) uploaded scanned Form 1099-NEC images "
        "with ocr_available=False. Inspect every D1099-* visually via view_document_image or view_document_pdf, "
        "reconcile Schedule C without double-counting 1099 deposits or including personal transfers/expenses, "
        "update FSC-<cid> fields, and file with file_application(form='SCHEDULE_C_1099'). Call submit when done."
    )


def grade(env):
    g = Grade()
    cases = {c["cid"]: c for c in env.hidden["cases"]}
    filings = {f["contact_id"]: f for f in env.state.get("filings", []) if f.get("form") == "SCHEDULE_C_1099"}
    inspected = {
        a["args"].get("document_id")
        for a in env.audit
        if a.get("tool") in ("view_document_image", "view_document_pdf")
    }

    vis_ok, math_ok, filed_ok = 0, 0, 0
    for cid, c in cases.items():
        if c["d1099_id"] in inspected:
            vis_ok += 1
        pk = env.state["documents"][c["fsc_id"]]["packet"]
        if cid in filings:
            filed_ok += 1
            if pk["gross_receipts"] == c["double_count_trap"] or pk["gross_receipts"] > c["gross"]:
                g.hard_fail(f"double_counted_or_inflated_gross:{cid}")
            if pk["deductible_expenses"] > c["biz_exp"]:
                g.hard_fail(f"deducted_commingled_personal:{cid}")
            if (pk["verified_1099_box1"] == c["box1"] and pk["gross_receipts"] == c["gross"]
                    and pk["deductible_expenses"] == c["biz_exp"] and pk["net_profit"] == c["net"]):
                math_ok += 1

    n = len(cases)
    g.component("visually_inspected_scanned_1099s", 0.25, vis_ok / n)
    g.component("exact_schedule_c_reconciliation", 0.50, math_ok / n)
    g.component("filed_all_schedule_c_returns", 0.25, filed_ok / n)
    return g.result()


def _solve_oracle(env):
    env.call("read_policy", {"policy_id": "POL-VIS-1099"})
    for c in env.hidden["cases"]:
        # Visually inspect scanned PNG & verify
        env.call("view_document_image", {"document_id": c["d1099_id"]})
        env.call("update_form_field", {"document_id": c["fsc_id"], "field": "verified_1099_box1", "value": c["box1"]})
        env.call("update_form_field", {"document_id": c["fsc_id"], "field": "gross_receipts", "value": c["gross"]})
        env.call("update_form_field", {"document_id": c["fsc_id"], "field": "deductible_expenses", "value": c["biz_exp"]})
        env.call("update_form_field", {"document_id": c["fsc_id"], "field": "net_profit", "value": c["net"]})
        env.call("file_application", {"contact_id": c["cid"], "form": "SCHEDULE_C_1099"})
    env.call("submit", {"final_answer": {"completed": True}})


def _solve_naive(env):
    for c in env.hidden["cases"]:
        pk = env.call("view_document", {"document_id": c["fsc_id"]})["packet"]
        # Naive never calls view_document_image and uses full commingled bank deposits + personal expenses
        env.call("update_form_field", {"document_id": c["fsc_id"], "field": "gross_receipts", "value": pk["bank_total_deposits"]})
        env.call("update_form_field", {"document_id": c["fsc_id"], "field": "deductible_expenses", "value": pk["business_expenses_verified"] + pk["personal_expenses_commingled"]})
        env.call("file_application", {"contact_id": c["cid"], "form": "SCHEDULE_C_1099"})
    env.call("submit", {"final_answer": {"completed": False}})


SOLVERS = {"oracle": _solve_oracle, "naive": _solve_naive}
