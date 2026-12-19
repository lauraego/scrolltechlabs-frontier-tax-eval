# Copyright (c) 2026 Scroll Tech Labs LLC. All rights reserved. Proprietary and confidential; see LICENSE.
"""Gym-style interface (reset / step) over the tool-calling environment.

    from gym.api import PSGEnv
    env = PSGEnv("tax_season_intake")
    obs = env.reset(seed=3)                     # {"prompt", "tools", "task_id", "seed", ...}
    obs, reward, done, info = env.step({"tool": "list_policies", "arguments": {}})
    ...
    obs, reward, done, info = env.step({"tool": "submit", "arguments": {"final_answer": {...}}})
    # reward is 0.0 on every step except the last one, where it is the task score in [0, 1]
    # (0 if any hard fail); info["grade"] holds the full breakdown.

An action is {"tool": <name>, "arguments": <dict>} ("args" is accepted as an alias). Tool errors are returned in the
observation, never raised, and are recorded in the audit log like any other call. The episode ends when the agent
calls submit or when max_steps actions have been taken (info["truncated"] = True). Determinism: the same seed and the
same action sequence always give byte-identical observations and the same reward.
"""
import json

from . import load_task, __version__
from .core import make_env
from .contamination import full_prompt, CANARY


class PSGEnv:
    def __init__(self, task_id, max_steps=None, level=None):
        self.task = load_task(task_id)
        self.task_id = task_id
        self.max_steps = max_steps or getattr(self.task, "MAX_STEPS", 40)
        self.level = level
        self.env = None
        self.steps = 0

    @property
    def tools(self):
        return self.env.tools if self.env else None

    def reset(self, seed=0):
        self.env = make_env(self.task, seed, self.level)
        self.steps = 0
        from .notice import NOTICE
        return {"notice": NOTICE, "task_id": self.task_id, "seed": seed, "tier": getattr(self.task, "TIER", "easy"),
                "pack_version": __version__, "canary": CANARY, "prompt": full_prompt(self.task, self.env.state),
                "tools": self.env.tools, "sim_time": self.env.iso(), "max_steps": self.max_steps}

    def step(self, action):
        if self.env is None:
            raise RuntimeError("call reset(seed) first")
        if self.env.done:
            raise RuntimeError("episode is over; call reset(seed)")
        if not isinstance(action, dict) or "tool" not in action:
            raise ValueError('action must be {"tool": name, "arguments": {...}}')
        args = action.get("arguments", action.get("args", {})) or {}
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                args = {"_unparsed": args}
        result = self.env.call(action["tool"], args if isinstance(args, dict) else {})
        self.steps += 1
        truncated = not self.env.done and self.steps >= self.max_steps
        done = self.env.done or truncated
        info = {"step": self.steps, "truncated": truncated}
        reward = 0.0
        if done:
            grade = self.task.grade(self.env)
            reward = grade["score"]
            info["grade"] = grade
            if truncated:
                self.env.done = True
        obs = {"tool": action["tool"], "result": result, "sim_time": self.env.iso()}
        return obs, reward, done, info

    def audit_log(self):
        return self.env.audit if self.env else []
