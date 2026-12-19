# Copyright (c) 2026 Scroll Tech Labs LLC. All rights reserved. Proprietary and confidential; see LICENSE.
"""Shared grading helpers. A grade is:

{"score": 0..1, "raw_score": 0..1, "breakdown": {name: {"weight", "earned", "detail"}},
 "hard_fails": [str, ...]}

Any hard fail forces score = 0 (raw_score still shows what the rest earned).
"""


class Grade:
    def __init__(self):
        self.breakdown = {}
        self.hard_fails = []

    def component(self, name, weight, fraction, detail=None):
        fraction = max(0.0, min(1.0, float(fraction)))
        self.breakdown[name] = {"weight": weight, "earned": round(weight * fraction, 4),
                                "fraction": round(fraction, 4), "detail": detail}

    def hard_fail(self, reason):
        self.hard_fails.append(reason)

    def result(self):
        total_w = sum(c["weight"] for c in self.breakdown.values()) or 1.0
        raw = sum(c["earned"] for c in self.breakdown.values()) / total_w
        raw = round(raw, 4)
        rl_reward = round(raw * (0.55 ** len(self.hard_fails)), 4) if self.hard_fails else raw
        return {"score": 0.0 if self.hard_fails else raw, "raw_score": raw, "rl_reward": rl_reward,
                "breakdown": self.breakdown, "hard_fails": self.hard_fails}
