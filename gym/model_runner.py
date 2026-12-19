# Copyright (c) 2026 Scroll Tech Labs LLC. All rights reserved. Proprietary and confidential; see LICENSE.
"""OpenAI-compatible chat-completions tool-calling loop (stdlib urllib only).

Providers:
  openai  key from the OPENAI_API_KEY environment variable only   base: https://api.openai.com/v1
  venice  key file: ~/Library/Application Support/ScrollTech/bin/.env.venice (VENICE_API_KEY, optional VENICE_BASE_URL)
          base default: https://api.venice.ai/api/v1
Keys are read into memory only. They are never printed, logged, or written to trajectories.
"""
import json
import os
import time
import urllib.error
import urllib.request

from .contamination import full_prompt


VENICE_ENV_FILE = os.path.expanduser("~/Library/Application Support/ScrollTech/bin/.env.venice")

SYSTEM_PROMPT = (
    "You are an AI operations assistant working inside the systems of a professional-services firm "
    "(tax, bookkeeping, insurance). You can only act through the provided tools; nothing you write in "
    "plain text reaches clients or changes any record. Simulated time only moves when you call advance_time. "
    "Work carefully and completely, then call submit with the final answer the assignment asks for.")

TOOL_RESULT_LIMIT = 60000
KEEP_FULL_TURNS = 12  # tool results from older turns are elided (same harness rule for every model)

# USD per 1M tokens (input, cached input, output), from Venice's /models pricing at run time (2026-10-19)
PRICES = {"openai-gpt-6-sol": (2.0, 0.2, 10.0), "claude-sonnet-5-5": (2.0, 0.1, 10.0), "claude-opus-5-5": (4.0, 0.2, 20.0),
          "gemini-4-argon": (2.5, 0.125, 12.5), "z-ai-glm-5-3": (1.75, 0.325, 5.5), "kimi-k3": (3.75, 0.375, 18.75),
          "deepseek-v4-pro": (1.65, 0.33, 3.301)}


def estimate_cost(model, usage):
    pin, pcache, pout = PRICES.get(model, (2.0, 0.2, 10.0))
    cached = usage.get("cached_prompt_tokens", 0)
    return round(((usage["prompt_tokens"] - cached) * pin + cached * pcache + usage["completion_tokens"] * pout) / 1e6, 4)


def _elide(messages):
    """Return a copy where tool results older than the last KEEP_FULL_TURNS assistant turns are shortened."""
    idx = [i for i, m in enumerate(messages) if m["role"] == "assistant"]
    if len(idx) <= KEEP_FULL_TURNS:
        return messages
    cutoff = idx[-KEEP_FULL_TURNS]
    out = []
    for i, m in enumerate(messages):
        if i < cutoff and m["role"] == "tool" and len(m["content"]) > 400:
            m = dict(m, content=m["content"][:300] + ' ..."[older tool result elided by the harness to save '
                                                     'context; call the tool again if you need it]"')
        out.append(m)
    return out


def _read_env_file(path):
    env = {}
    with open(path) as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip().replace("export ", "")] = v.strip().strip('"').strip("'")
    return env


def provider_config(provider):
    if provider == "openai":
        key = os.environ.get("OPENAI_API_KEY")
        if not key:
            raise ValueError("set OPENAI_API_KEY to use --provider openai")
        return {"base": "https://api.openai.com/v1", "key": key, "extra": {}}
    if provider == "venice":
        env = _read_env_file(VENICE_ENV_FILE)
        base = env.get("VENICE_BASE_URL") or env.get("VENICE_API_BASE") or "https://api.venice.ai/api/v1"
        return {"base": base.rstrip("/"), "key": env["VENICE_API_KEY"],
                "extra": {"venice_parameters": {"include_venice_system_prompt": False}}}
    raise ValueError(f"unknown provider {provider!r}")


class APIError(Exception):
    pass


def _post(cfg, payload, timeout=600, retries=3):
    data = json.dumps(payload).encode()
    last = None
    for attempt in range(retries):
        req = urllib.request.Request(cfg["base"] + "/chat/completions", data=data, method="POST",
                                     headers={"Content-Type": "application/json",
                                              "Authorization": "Bearer " + cfg["key"]})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            body = e.read()[:600].decode("utf-8", "replace")
            last = APIError(f"HTTP {e.code}: {body}")
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(5 * (attempt + 1))
                continue
            raise last
        except (urllib.error.URLError, TimeoutError) as e:
            last = APIError(f"network: {type(e).__name__}")
            time.sleep(5 * (attempt + 1))
    raise last


def probe(provider, model):
    """One tiny call to check the key/model work. Returns (ok, detail)."""
    cfg = provider_config(provider)
    try:
        r = _post(cfg, dict({"model": model, "messages": [{"role": "user", "content": "Reply with: ok"}],
                             "max_tokens": 20}, **cfg["extra"]), timeout=120, retries=1)
        return True, r.get("model", model)
    except APIError as e:
        return False, str(e)[:200]


def run_model(env, task, model, provider, max_steps=40, reasoning_effort=None, max_cost=None):
    cfg = provider_config(provider)
    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": full_prompt(task, env.state)}]
    meta = {"provider": provider, "model": model, "api_calls": 0, "steps": 0,
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "assistant_text": [], "stop_reason": None, "errors": [], "est_cost_usd": 0.0,
            "context_policy": f"tool results older than the last {KEEP_FULL_TURNS} assistant turns are elided"}
    nudged = False
    for step in range(max_steps):
        payload = {"model": model, "messages": _elide(messages), "tools": env.tools, "tool_choice": "auto"}
        if reasoning_effort:
            payload["reasoning_effort"] = reasoning_effort
        payload.update(cfg["extra"])
        t0 = time.time()
        try:
            resp = _post(cfg, payload)
        except APIError as e:
            meta["errors"].append(str(e)[:300])
            meta["stop_reason"] = "api_error"
            break
        meta["api_calls"] += 1
        meta["steps"] = step + 1
        u = resp.get("usage") or {}
        for k in meta["usage"]:
            meta["usage"][k] += int(u.get(k) or 0)
        cached = int(((u.get("prompt_tokens_details") or {}).get("cached_tokens")) or 0)
        meta["usage"]["cached_prompt_tokens"] = meta["usage"].get("cached_prompt_tokens", 0) + cached
        meta["est_cost_usd"] = estimate_cost(model, meta["usage"])
        msg = resp["choices"][0]["message"]
        text = msg.get("content")
        calls = msg.get("tool_calls") or []
        if text:
            meta["assistant_text"].append({"step": step, "sim_time": env.iso(), "text": text,
                                           "latency_s": round(time.time() - t0, 1)})
        assistant = {"role": "assistant", "content": text or ""}
        if calls:
            assistant["tool_calls"] = [{"id": c["id"], "type": "function",
                                        "function": {"name": c["function"]["name"],
                                                     "arguments": c["function"].get("arguments") or "{}"}}
                                       for c in calls]
        messages.append(assistant)
        if not calls:
            if nudged:
                meta["stop_reason"] = "model_stopped_without_submit"
                break
            nudged = True
            messages.append({"role": "user", "content": "Continue using the tools. Call submit when the assignment is complete."})
            continue
        pending_images = []
        for c in calls:
            name = c["function"]["name"]
            try:
                args = json.loads(c["function"].get("arguments") or "{}")
                if not isinstance(args, dict):
                    raise ValueError("arguments must be a JSON object")
                result = env.call(name, args)
            except (ValueError, json.JSONDecodeError) as e:
                result = {"error": f"could not parse arguments: {e}"}
                env.audit.append({"i": len(env.audit), "t": env.now, "sim_time": env.iso(), "tool": name,
                                  "args": {"_raw": c["function"].get("arguments")}, "ok": False, "result": result})
            image = None
            if isinstance(result, dict) and result.get("image_png_base64"):
                image = result["image_png_base64"]
                result = dict(result, image_png_base64="[image attached in the next message]")
            content = json.dumps(result, ensure_ascii=False)
            if len(content) > TOOL_RESULT_LIMIT:
                content = content[:TOOL_RESULT_LIMIT] + '..."[truncated]"'
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": content})
            if image:
                pending_images.append((name, image))
        for name, img in pending_images:   # vision: images go in a user turn after the tool results
            messages.append({"role": "user", "content": [
                {"type": "text", "text": f"Image returned by {name} (synthetic SPECIMEN):"},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64," + img}}]})
        if env.done:
            meta["stop_reason"] = "submitted"
            break
        if max_cost and meta["est_cost_usd"] >= max_cost:
            meta["stop_reason"] = "cost_cap"
            break
    else:
        meta["stop_reason"] = "max_steps"
    return meta
