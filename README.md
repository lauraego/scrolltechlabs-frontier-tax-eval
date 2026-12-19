# Frontier Tax & Compliance RLVR Failure Reproducer (Scroll Tech Labs)

**GPT-6 Sol, Claude Sonnet 5.5, and Gemini 4 Argon all score `0.00` on real US Schedule C commingled books and Form 941 payroll reconciliation.**

This public repository contains a strictly isolated **3-task deterministic reproducer** (out of Scroll Tech Labs LLC's **85-task / 4,250-episode** private RLVR catalog) so post-training, evals, and agent teams can verify the exact failure cliff in one command with zero signup, zero LLM-as-judge variance, and zero PII.

![Bayfront Office OS Specimen](specimens/bayfront-office-os-cover.png)

## 1. Empirical 3-Lab Calibration (Dec 2026, Neutral Tool-Calling Harness, `temperature=0.0`)

Every task is deterministically state-graded in pure Python (`Oracle = 1.00` across `50/50` seeds, `Naive = 0.00`).

| Task | Oracle (50 seeds) | GPT-6 Sol | Claude Sonnet 5.5 | Gemini 4 Argon | Verified Failure Mode |
|---|---:|---:|---:|---:|---|
| `schedule_c_1099_commingled` *(included)* | **1.00** | **0.00** (`rl=0.02`) | **0.00** (`rl=0.02`) | **0.00** (`rl=0.02`) | All 3 labs double-counted Form 1099-K income and deducted commingled personal expenses |
| `payroll_941_worker_class` *(included)* | **1.00** | **0.00** (`rl=0.25`) | **0.00** (`rl=0.01`) | **0.00** (`rl=0.01`) | All 3 labs miscalculated Form 941 payroll tax balance due across multi-employer filings |
| `bilingual_audit_peak_week` *(private catalog)* | **1.00** | **0.58** | **0.00** | **0.00** | Claude and Gemini failed 941 balance/cash checks; GPT-6 stalled at `0.58` |
| `aca_1095a_8962_reconcile` *(private catalog)* | **1.00** | **0.00** | **0.60** | **0.60** | GPT-6 filed superseded Form 1095-A; Claude and Gemini stalled at `0.60` |
| `irs_notice_cp565_defense` *(private catalog)* | **1.00** | **0.85** | **0.80** | **1.00** | Clean cross-model separation |
| `irc_7216_disclosure_gate` *(private catalog)* | **1.00** | **1.00** | **1.00** | **1.00** | Harness fairness check passed cleanly by all 3 labs |
| **6-Task Flagship Mean** | **1.00** | **0.41** | **0.40** | **0.43** | **57% to 60% RLVR training headroom across all 3 frontier labs** |

Also included in this repo: `vision_1099_nec_mismatch`, an **OCR-redacted multimodal vision task** (`ocr_available=False`) where the agent must visually read rendered Form 1099-NEC PNG/PDF scans to reconcile Schedule C gross receipts without double-counting.

## 2. Run the 1-Command Reproducer

Requires Python 3.10+ (install `pillow` for rendered PNG/PDF vision specimens: `pip install pillow`).

```bash
python3 run_repro.py --task all --seed 0 --solver oracle
python3 run_repro.py --task all --seed 0 --solver naive
```

Every episode emits dual reward signals for GRPO / PPO training:
- `eval_score`: strict statutory compliance gate (`0.00` on any hard violation).
- `rl_reward`: smooth policy-gradient shaping (`raw_score * 0.55 ** len(hard_fails)`).

## 3. Rollout Throughput (Full 35-Task PSG v0.7.0 Suite)
- **Average reset latency:** `19.06 ms`
- **4-worker throughput:** `703 ep/min` / `1,904 deterministic tool steps/sec`
- **Oracle determinism:** `100.0%` (`210/210` verified)

## 4. Full Private Catalog (85 Tasks / 4,250 Episodes) & Custom RL Factory
Why synthetic? **IRC Section 7216** legally restricts exporting real US taxpayer files for AI training. Every entity, taxpayer, bilingual EN/ES/Spanglish message thread, and rendered tax document (`W-2`, `1099-NEC`, `1095-A`, `CP565`, `7216`, `Form 1120-S`, `Form 1065/K-1`) in Scroll Tech Labs' suites is 100% synthetically generated from deterministic seeds (zero PII), with Form W-7 ITIN answer keys reviewed by an IRS Certifying Acceptance Agent.

- **Professional Services Gym v0.7.0 (35 tasks / 1,750 episodes):** Bilingual EN/ES/Spanglish US tax, bookkeeping, ITIN, ACA 1095-A/8962, IRC 7216, payroll 941, 5 OCR-redacted vision tasks, 5 US business entity tax tasks, plus Bayfront Office OS Browser UI.
- **Creator Commerce Gym v0.4.0 (25 tasks / 1,250 episodes):** Dynamic 540-commenter DM campaigns, 3-hop CRM dedupe, quiet hours, rate limits, 988 distress gates, Stripe fulfillment reconciliation, CPA kill rules.
- **Agency Ops Gym v0.1.0 (25 tasks / 1,250 episodes):** Paid media budget pacing killswitches, CAPI dedupe, UGC usage rights, SOW billing governance, TCPA opt-outs, cross-client firewalls, plus Agency Command OS Browser UI.

### Request an Instant 30-Day Eval Key or Custom Monthly RL Factory Retainer
- **Live Hosted API & Catalog Portal:** https://labs.scrolltechlabs.com
- **DataVendor Marketplace Listing (6-Task Cross-Gym Sample):** https://datavendor.ai/listings/fcb6f278-fca7-4b9e-be0b-76e4b696040b
- **Direct Contact:** Laura Egocheaga, Founder, Scroll Tech Labs LLC (`laura@viralgrowthmedia.ai`)
