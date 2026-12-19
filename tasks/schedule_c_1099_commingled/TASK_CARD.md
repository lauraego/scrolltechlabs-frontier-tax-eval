# Task Card: schedule_c_1099_commingled

- **Title:** Schedule C and 1099-K/NEC Close
- **Version:** v0.5.0
- **Tier:** hard (ops toolset)
- **Policy:** `POL-SCHEDC-05`

## Summary

Multi-account small business Schedule C close resolving Stripe 1099-K gross vs. net bank deposit double counts, commingled personal spend under IRC 262, missing subcontractor W-9 chases, and 24% backup withholding holds.

## Grading

Deterministic final-state and audit-log grading with zero-tolerance compliance hard fails (`score = 0.0`) and smooth RLVR training reward (`rl_reward = raw_score * 0.55 ** len(hard_fails)`).
