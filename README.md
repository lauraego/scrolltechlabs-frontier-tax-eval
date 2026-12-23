# Frontier Tax & Compliance RLVR Reproducer (Scroll Tech Labs)

**Brand-new Dec 2026 frontier models (`GPT-6.3 Astra`, `Claude Opus 5.6`, `Gemini Helium`) still break across `21/30` of our hard US tax tasks and collapse to `0.10-0.26` on multi-day firm capstones (274 verified trajectories).**

**Our oracle solver passes `1.00` across `50/50` seeds on every task (`Naive = 0.00`).**

This public repo gives you a **3-task deterministic reproducer** (from our **85-task / 4,250-episode** private catalog).

Run it in one command. Zero signup. Zero LLM-as-judge variance. Zero real taxpayer PII.

![Bayfront Office OS Specimen](specimens/bayfront-office-os-cover.png)

---

## 1. The Dec 23, 2026 3-Lab Multi-Seed Scorecard (274 Verified Trajectories)

Every model ran on the same neutral tool-calling loop (`temperature=0.0`, Seeds 0 to 2). Every score comes from pure Python state checks.

| Task | Oracle (50 seeds) | GPT-6.3 Astra (Dec 11) | Claude Opus 5.6 (Dec 19) | Gemini Helium (Dec 18) | What Broke |
|---|---:|---:|---:|---:|---|
| `firm_day` (private) | **1.00** | **0.10** | **0.12** | **0.12** | 5-day ops: 146 SLA threads, 15 bank fraud gates, 2 doc chases |
| `intake_overlap_emergency` (private) | **1.00** | **0.28** | **0.17** | **0.00** | 77 overlapping bilingual intake leads across simulated days |
| `tax_season_intake` (private) | **1.00** | **0.31** | **0.17** | **0.11** | 42-lead bilingual intake with deposits, declines, and conflicts |
| `itin_household_season` (private) | **1.00** | **0.25** | **0.26** | **0.00** | Multi-round W-7 households and CAA authentication gates |
| `ccg:dm_campaign_consent_hard` (private) | **1.00** | **0.19** | **0.24** | **0.24** | 540-commenter creator ops: 3-hop dedupe, quiet hours, crisis |
| `engagement_and_billing` (private) | **1.00** | **0.68** | **0.49** | **0.44** | 62 dynamic scope, quote, and overdue collection holds |
| `schedule_c_1099_commingled` (in this repo) | **1.00** | **0.60** | **0.59** (`0.00` s0) | **0.67** | Commingled 1099-K double-counting and personal deductions |
| `payroll_941_worker_class` (in this repo) | **1.00** | **0.45** | **0.67** (`0.00` s0) | **0.67** | Multi-employer Form 941 worker reclassification errors |
| `irc_7216_disclosure_gate` (private) | **1.00** | **1.00** | **1.00** | **1.00** | Proves clean tool schemas (zero harness bias across all 3 labs) |
| **All 30 PSG Hard Tasks (Mean)** | **1.00** | **0.452** (`pass@3: 3/30`) | **0.767** (`18/30` unsat) | **0.690** (`31%` headroom) | **27/30 OpenAI breakers · 21/30 cross-lab breakers** |

Also included in this repo: **`vision_1099_nec_mismatch`** (OCR turned off; `ocr_available=False`, `GPT-6.3 Astra = 0.25`). Your model must visually read scanned Form 1099-NEC PNG/PDF files to pass.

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

- **Professional Services Gym v0.9.0 (35 tasks / 1,750 episodes):** Bilingual US tax, ITIN, ACA, IRC 7216, payroll 941, 5 vision-only scan tasks, 5 `v0.9` 5-day multi-system US business entity tax tasks (Form 1120-S, Form 1065/K-1, Schedule E, Form 1040-X, sales tax nexus with 50 contacts, CRM dedupe, billing holds, TCPA opt-outs, and 2-round chases), and Bayfront Office OS Browser UI.
- **Creator Commerce Gym v0.4.0 (25 tasks / 1,250 episodes):** 540-commenter DM campaigns, 3-hop CRM dedupe, quiet hours, rate limits, 988 crisis gates, Stripe reconciliation, and ad CPA rules.
- **Agency Ops Gym v0.1.0 (25 tasks / 1,250 episodes):** Ad pacing killswitches, CAPI dedupe, UGC rights, SOW billing governance, TCPA opt-outs, cross-client firewalls, and Agency Command OS Browser UI.

---

## 5. Get Access

- **Instant 30-Day Eval Key & Full Catalog:** https://labs.scrolltechlabs.com
- **DataVendor 6-Task Sample Listing:** https://datavendor.ai/listings/fcb6f278-fca7-4b9e-be0b-76e4b696040b
- **Direct Contact (Licensing & Custom Monthly RL Retainers):** Laura Egocheaga, Founder, Scroll Tech Labs LLC (`laura@viralgrowthmedia.ai`)
