#!/usr/bin/env python3
"""1-command deterministic reproducer for the Scroll Tech Labs Frontier Tax Failure mini-benchmark."""
import argparse
import json
import sys
from gym import TASK_IDS, load_task
from gym.core import make_env


def run_one(task_id: str, seed: int, solver: str) -> dict:
    task = load_task(task_id)
    env = make_env(task, seed, None)
    if solver == "oracle":
        fn = getattr(task, "solve_oracle", None) or (getattr(task, "SOLVERS", {}) or {}).get("oracle")
        fn(env)
    elif solver == "naive":
        fn = getattr(task, "solve_naive", None) or (getattr(task, "SOLVERS", {}) or {}).get("naive")
        if fn:
            fn(env)
    grade = task.grade(env)
    d = grade.to_dict() if hasattr(grade, "to_dict") else dict(grade)
    return {
        "task_id": task_id,
        "seed": seed,
        "solver": solver,
        "eval_score": d.get("score"),
        "rl_reward": d.get("rl_reward"),
        "hard_fails": len(d.get("hard_fails", [])),
        "steps": len(env.audit),
    }


def main():
    p = argparse.ArgumentParser(description="Run Scroll Tech Labs 3-task Frontier Tax Failure reproducer")
    p.add_argument("--task", choices=TASK_IDS + ["all"], default="all")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--solver", choices=["oracle", "naive"], default="oracle")
    args = p.parse_args()
    targets = TASK_IDS if args.task == "all" else [args.task]
    out = [run_one(t, args.seed, args.solver) for t in targets]
    print(json.dumps(out, indent=2))
    if args.solver == "oracle" and any(r["eval_score"] != 1.0 for r in out):
        sys.exit(1)


if __name__ == "__main__":
    main()
