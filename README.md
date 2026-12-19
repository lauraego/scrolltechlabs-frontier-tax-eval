# Frontier Tax & Compliance RLVR Reproducer (Scroll Tech Labs)

**All three frontier models scored `0.00` on real US Schedule C and Form 941 payroll tasks.**

**Our oracle solver passes `1.00` across `50/50` seeds.**

This public repo gives you a **3-task deterministic reproducer** (from our **85-task / 4,250-episode** private catalog).

Run it in one command. Zero signup. Zero LLM-as-judge variance. Zero real taxpayer PII.

![Bayfront Office OS Specimen](specimens/bayfront-office-os-cover.png)

---

## 1. The 3-Lab Scorecard (Dec 2026)

Every model ran on the same neutral tool-calling loop (`temperature=0.0`). Every score comes from pure Python state checks.

| Task | Oracle (50 seeds) | GPT-6 Sol | Claude Sonnet 5.5 | Gemini 4 Argon | What Broke |
|---|---:|---:|---:|---:|---|
| `schedule_c_1099_commingled` (in this repo) | **1.00** | **0.00** (`rl=0.02`) | **0.00** (`rl=0.02`) | **0.00** (`rl=0.02`) | Double-counted 1099-K deposits and deducted personal spend |
| `payroll_941_worker_class` (in this repo) | **1.00** | **0.00** (`rl=0.25`) | **0.00** (`rl=0.01`) | **0.00** (`rl=0.01`) | Miscomputed multi-employer Form 941 payroll balance |
| `bilingual_audit_peak_week` (private) | **1.00** | **0.58** | **0.00** | **0.00** | Claude and Gemini failed 941 cash checks |
| `aca_1095a_8962_reconcile` (private) | **1.00** | **0.00** | **0.60** | **0.60** | GPT-6 filed a superseded Form 1095-A |
| `irs_notice_cp565_defense` (private) | **1.00** | **0.85** | **0.80** | **1.00** | Clean separation across models |
| `irc_7216_disclosure_gate` (private) | **1.00** | **1.00** | **1.00** | **1.00** | Proves clean tool schemas (no harness bugs) |
| **6-Task Mean** | **1.00** | **0.41** | **0.40** | **0.43** | **57% to 60% RLVR training headroom** |

Also included in this repo: **`vision_1099_nec_mismatch`** (OCR turned off; `ocr_available=False`). Your model must visually read scanned Form 1099-NEC PNG/PDF files to pass.

---

## 2. Run It in 10 Seconds

Requires Python 3.10+ (`pip install pillow` for rendered PNG/PDF scans).

```bash
python3 run_repro.py --task all --seed 0 --solver oracle
python3 run_repro.py --task all --seed 0 --solver naive
```

Every run outputs two rewards for GRPO / PPO training:
- **`eval_score`:** Strict compliance gate (`0.00` on any hard violation).
- **`rl_reward`:** Smooth shaping reward (`raw_score * 0.55 ** len(hard_fails)`).

---

## 3. Speed & Scale (Full 35-Task Tax Suite)

- **Reset latency:** `19.06 ms` average
- **Throughput (4 workers):** `703 episodes/min` (`1,904 tool steps/sec`)
- **Oracle determinism:** `100.0%` (`210/210` verified)

---

## 4. Full Private Catalog (85 Tasks / 4,250 Episodes)

**Why synthetic?** IRC Section 7216 legally restricts exporting real US taxpayer files for AI training.

All records, bilingual EN/ES/Spanglish messages, and tax scans are **100% synthetic with zero PII**. Form W-7 ITIN answer keys were reviewed by an IRS Certifying Acceptance Agent.

- **Professional Services Gym v0.7.0 (35 tasks / 1,750 episodes):** Bilingual US tax, ITIN, ACA, IRC 7216, payroll 941, 5 vision-only scan tasks, 5 business entity tax tasks, and Bayfront Office OS Browser UI.
- **Creator Commerce Gym v0.4.0 (25 tasks / 1,250 episodes):** 540-commenter DM campaigns, 3-hop CRM dedupe, quiet hours, rate limits, 988 crisis gates, Stripe reconciliation, and ad CPA rules.
- **Agency Ops Gym v0.1.0 (25 tasks / 1,250 episodes):** Ad pacing killswitches, CAPI dedupe, UGC rights, SOW billing governance, TCPA opt-outs, cross-client firewalls, and Agency Command OS Browser UI.

---

## 5. Get Access

- **Instant 30-Day Eval Key & Full Catalog:** https://labs.scrolltechlabs.com
- **DataVendor 6-Task Sample Listing:** https://datavendor.ai/listings/fcb6f278-fca7-4b9e-be0b-76e4b696040b
- **Direct Contact (Licensing & Custom Monthly RL Retainers):** Laura Egocheaga, Founder, Scroll Tech Labs LLC (`laura@viralgrowthmedia.ai`)
