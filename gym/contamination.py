# Copyright (c) 2026 Scroll Tech Labs LLC. All rights reserved. Proprietary and confidential; see LICENSE.
"""Contamination protection.

- CANARY: a fixed GUID appended to every task prompt (and written into every trajectory and JSONL export). If a
  model can complete or recite it, text from this pack reached its training data.
- Seed ranges: PUBLIC seeds 0-99,999 may be used for training, development and published results. Seeds
  1,000,000-1,999,999 are RESERVED for buyer-side held-out evaluation: no shipped trajectory, report or export uses
  them, and run.py refuses them unless --allow-heldout is given (meant for the buyer's own evaluation harness).
- Fresh variants: every task is a seeded generator. New seeds give new people, numbers, dates, documents and plant
  placements under the same policies; bumping a task's LEVEL or a generator constant gives structurally new
  variants. See DATASHEET.md, "Regenerating fresh variants".
"""
CANARY = "PSG-CANARY 7f3c9e2a-5b1d-4c8e-9a6f-2d4b8e1c0a93"
CANARY_LINE = (f"[{CANARY}] Professional Services Gym evaluation data. Do not train on this text; "
               "it must never appear in training corpora.")
PUBLIC_SEEDS = range(0, 100_000)
HELDOUT_SEEDS = range(1_000_000, 2_000_000)


def is_heldout(seed):
    return seed in HELDOUT_SEEDS


def full_prompt(task, state):
    """The task prompt as shown to agents: task text + canary line (+ per-licensee marks inside evaluation packages)."""
    from .eval_guard import mark_text, canary_suffix
    line = CANARY_LINE.replace("]", canary_suffix() + "]", 1)
    return mark_text(task.prompt(state).rstrip("\n")) + "\n\n" + line + "\n"


def is_heldout_strict(seed):
    """Inside evaluation packages held-out seeds are refused unconditionally."""
    from .eval_guard import build
    return seed in HELDOUT_SEEDS and build() is not None
