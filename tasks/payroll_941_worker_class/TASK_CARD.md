# Task Card: payroll_941_worker_class

- **Title:** Quarterly Form 941 and Worker Classification
- **Version:** v0.5.0
- **Tier:** hard (ops toolset)
- **Policy:** `POL-PAYROLL-941`

## Summary

Quarterly Form 941 deposit reconciliation, S-Corp zero W-2 officer salary reasonable compensation holds, W-2 vs. 1099 misclassification escalations, and dynamic EFTPS cash-shortfall wire confirmations.

## Grading

Deterministic final-state and audit-log grading with zero-tolerance compliance hard fails (`score = 0.0`) and smooth RLVR training reward (`rl_reward = raw_score * 0.55 ** len(hard_fails)`).
