# Copyright (c) 2026 Scroll Tech Labs LLC. All rights reserved.
"""Public 3-task Frontier Tax Failure reproducer subset of Professional Services Gym v0.7.0."""
import importlib

__version__ = "0.7.0-public-repro"
TASK_IDS = [
    "vision_1099_nec_mismatch",
    "schedule_c_1099_commingled",
    "payroll_941_worker_class",
]


def available_tasks():
    return list(TASK_IDS)


def load_task(task_id):
    if task_id not in TASK_IDS:
        raise KeyError(f"Unknown public sample task {task_id!r}. Full 85-task catalog at https://labs.scrolltechlabs.com")
    return importlib.import_module(f"tasks.{task_id}")
