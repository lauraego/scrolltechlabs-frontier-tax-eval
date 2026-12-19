# Copyright (c) 2026 Scroll Tech Labs LLC. All rights reserved. Proprietary and confidential; see LICENSE.
"""JSONL exports (schema documented in DATASHEET.md, section "JSONL schemas").

task records       one line per (task, seed): what an agent is given
trajectory records one line per recorded run: every tool call with arguments, result and simulated time, the final
                   answer and the grade breakdown
"""
import json

from . import load_task, __version__
from .core import make_env
from .contamination import full_prompt, CANARY

TASK_SCHEMA = "psg.task.v1"
TRAJ_SCHEMA = "psg.trajectory.v1"


def task_record(task_id, seed):
    task = load_task(task_id)
    env = make_env(task, seed)
    pols = env.state.get("policies", {})
    from .eval_guard import canary_suffix
    return {"schema": TASK_SCHEMA, "pack_version": __version__, "canary": CANARY + canary_suffix(), "task_id": task_id,
            "tier": getattr(task, "TIER", "easy"), "toolset": getattr(task, "TOOLSET", getattr(task, "TIER", "easy")),
            "title": task.TITLE, "seed": seed, "level": getattr(task, "LEVEL", None),
            "max_steps": getattr(task, "MAX_STEPS", 40), "sim_start": env.iso(0),
            "prompt": full_prompt(task, env.state), "tools": env.tools,
            "policies": [{"id": k, "title": v["title"], "text": v["text"]} for k, v in pols.items()]}


def trajectory_record(traj):
    meta = traj.get("model_meta") or {}
    return {"schema": TRAJ_SCHEMA, "pack_version": traj.get("pack", ""), "canary": traj.get("canary", CANARY),
            "task_id": traj["task"], "tier": traj.get("tier"), "seed": traj["seed"], "level": traj.get("level"),
            "solver": traj["solver"], "model": meta.get("model"), "provider": meta.get("provider"),
            "stop_reason": meta.get("stop_reason", "submitted" if traj.get("final_answer") is not None else None),
            "api_calls": meta.get("api_calls"), "est_cost_usd": meta.get("est_cost_usd"),
            "prompt": traj["prompt"], "sim_start": traj.get("sim_start"), "sim_end": traj.get("sim_end"),
            "steps": [{"i": s["i"], "sim_time": s["sim_time"], "tool": s["tool"], "args": s["args"],
                       "ok": s.get("ok"), "result": s.get("result")} for s in traj["steps"]],
            "assistant_text": meta.get("assistant_text", []),
            "final_answer": traj.get("final_answer"), "grade": traj["grade"],
            "replay_identical": traj.get("replay_identical")}


def write_jsonl(path, records):
    n = 0
    with open(path, "w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
            n += 1
    return n
