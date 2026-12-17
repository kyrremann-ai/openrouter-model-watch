#!/usr/bin/env python3
"""Diff the OpenRouter model catalogue between runs and report price changes.

Standard library only. Takes a snapshot of https://openrouter.ai/api/v1/models,
compares it with the previous snapshot and writes a Markdown report: new and
removed models, price changes, context-length changes, and (optionally) the
monthly cost impact for a workload you describe.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from datetime import date
from pathlib import Path

API_URL = "https://openrouter.ai/api/v1/models"


def fetch_models(url: str = API_URL, timeout: int = 30) -> list[dict]:
    req = urllib.request.Request(url, headers={"User-Agent": "openrouter-model-watch"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)["data"]


def per_million(price: str | float | None) -> float | None:
    """OpenRouter prices are USD per token (as strings). Return USD per 1M tokens."""
    if price is None:
        return None
    try:
        return float(price) * 1_000_000
    except (TypeError, ValueError):
        return None


def normalise(models: list[dict]) -> dict[str, dict]:
    out = {}
    for m in models:
        pricing = m.get("pricing") or {}
        out[m["id"]] = {
            "name": m.get("name", m["id"]),
            "context": m.get("context_length"),
            "prompt": per_million(pricing.get("prompt")),
            "completion": per_million(pricing.get("completion")),
        }
    return out


def diff(old: dict[str, dict], new: dict[str, dict]) -> dict:
    added = sorted(set(new) - set(old))
    removed = sorted(set(old) - set(new))
    price_changes, context_changes = [], []
    for mid in sorted(set(old) & set(new)):
        o, n = old[mid], new[mid]
        if (o["prompt"], o["completion"]) != (n["prompt"], n["completion"]):
            price_changes.append((mid, o, n))
        if o["context"] != n["context"]:
            context_changes.append((mid, o["context"], n["context"]))
    return {
        "added": added,
        "removed": removed,
        "price_changes": price_changes,
        "context_changes": context_changes,
    }


def monthly_cost(model: dict, in_tokens: float, out_tokens: float) -> float | None:
    if model["prompt"] is None or model["completion"] is None:
        return None
    return (in_tokens * model["prompt"] + out_tokens * model["completion"]) / 1_000_000


def fmt_price(p: float | None) -> str:
    return "n/a" if p is None else f"${p:,.4g}"


def render_report(
    old: dict[str, dict],
    new: dict[str, dict],
    today: str,
    in_tokens: float = 0,
    out_tokens: float = 0,
    watch: list[str] | None = None,
) -> str:
    d = diff(old, new)
    lines = [f"# Model watch {today}", ""]
    lines.append(
        f"{len(new)} models now, {len(old)} in previous snapshot: "
        f"{len(d['added'])} added, {len(d['removed'])} removed, "
        f"{len(d['price_changes'])} price changes."
    )
    lines.append("")

    if d["price_changes"]:
        lines += ["## Price changes (USD per 1M tokens)", ""]
        header = "| Model | Input | Output |"
        sep = "|---|---|---|"
        if in_tokens or out_tokens:
            header += " Monthly cost delta |"
            sep += "---|"
        lines += [header, sep]
        for mid, o, n in d["price_changes"]:
            row = (
                f"| `{mid}` | {fmt_price(o['prompt'])} → {fmt_price(n['prompt'])} "
                f"| {fmt_price(o['completion'])} → {fmt_price(n['completion'])} |"
            )
            if in_tokens or out_tokens:
                before = monthly_cost(o, in_tokens, out_tokens)
                after = monthly_cost(n, in_tokens, out_tokens)
                if before is None or after is None:
                    row += " n/a |"
                else:
                    row += f" {after - before:+,.2f} USD |"
            lines.append(row)
        lines.append("")

    if d["added"]:
        lines += ["## New models", ""]
        for mid in d["added"]:
            m = new[mid]
            lines.append(
                f"- `{mid}`: in {fmt_price(m['prompt'])}, out {fmt_price(m['completion'])}, "
                f"context {m['context'] or 'n/a'}"
            )
        lines.append("")

    if d["removed"]:
        lines += ["## Removed models", ""]
        lines += [f"- `{mid}`" for mid in d["removed"]]
        lines.append("")

    if d["context_changes"]:
        lines += ["## Context length changes", ""]
        for mid, o, n in d["context_changes"]:
            lines.append(f"- `{mid}`: {o} → {n}")
        lines.append("")

    if watch:
        lines += ["## Watched models", ""]
        for mid in watch:
            if mid in new:
                m = new[mid]
                lines.append(
                    f"- `{mid}`: in {fmt_price(m['prompt'])}, out {fmt_price(m['completion'])}"
                )
            else:
                lines.append(f"- `{mid}`: not in catalogue")
        lines.append("")

    return "\n".join(lines)


def latest_snapshot(snap_dir: Path, exclude: str | None = None) -> dict | None:
    files = sorted(p for p in snap_dir.glob("*.json") if p.stem != exclude)
    if not files:
        return None
    return json.loads(files[-1].read_text())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--snapshots", default="snapshots", help="snapshot directory")
    ap.add_argument("--reports", default="reports", help="report directory")
    ap.add_argument("--input", help="read models from this JSON file instead of the API")
    ap.add_argument("--in-tokens", type=float, default=0, help="monthly input tokens")
    ap.add_argument("--out-tokens", type=float, default=0, help="monthly output tokens")
    ap.add_argument("--watch", nargs="*", default=[], help="model ids to list in the report")
    args = ap.parse_args(argv)

    if args.input:
        raw = json.loads(Path(args.input).read_text())
        models = raw["data"] if isinstance(raw, dict) else raw
    else:
        models = fetch_models()

    today = date.today().isoformat()
    snap_dir, rep_dir = Path(args.snapshots), Path(args.reports)
    snap_dir.mkdir(parents=True, exist_ok=True)
    rep_dir.mkdir(parents=True, exist_ok=True)

    new = normalise(models)
    old = latest_snapshot(snap_dir, exclude=today)
    (snap_dir / f"{today}.json").write_text(json.dumps(new, indent=1, sort_keys=True))

    if old is None:
        print(f"First snapshot saved ({len(new)} models). Run again later to see changes.")
        return 0

    report = render_report(old, new, today, args.in_tokens, args.out_tokens, args.watch)
    out = rep_dir / f"{today}.md"
    out.write_text(report)
    print(report)
    print(f"\nSaved {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
