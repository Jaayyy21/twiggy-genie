"""Turns a results file into the table in the README.

    uv run --project backend python -m evals.report           # print it
    uv run --project backend python -m evals.report --write   # put it in the README

--write works only for one complete run against one commit, so the README can never show a mix."""

import argparse
import json
import statistics
from pathlib import Path

START, END = "<!-- evals:start -->", "<!-- evals:end -->"

# List price in US dollars per million tokens (input, output), read on 23 Dec 2026 from
# aistudio.google.com/docs/pricing and console.groq.com/docs/models. The runs used free tiers.
PRICES = {
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "qwen/qwen3.8-27b": (0.80, 4.00),
}


def cost(turn: dict) -> float:
    if not turn["model"]:
        return 0
    price_in, price_out = PRICES[turn["model"]]
    return (turn["input_tokens"] * price_in + turn["output_tokens"] * price_out) / 1_000_000


def table(data: dict) -> str:
    results = data["results"]
    dataset = [row for row in results if row["id"].isdigit()]
    own = [row for row in results if not row["id"].isdigit()]
    impossible = [row for row in dataset if not row["possible"]]
    # A plain yes is answered by code in milliseconds, so only turns that used the model count.
    model_turns = [turn for row in results for turn in row["turns"] if turn["model"]]
    seconds = sorted(turn["seconds"] for turn in model_turns) or [0, 0]
    slowest = statistics.quantiles(seconds, n=20, method="inclusive")[-1]
    calls = [sum(len(turn["tools"]) for turn in row["turns"]) for row in results]
    costs = [sum(cost(turn) for turn in row["turns"]) for row in results]
    models = {turn["model"] for turn in model_turns}

    def passed(rows: list[dict]) -> str:
        return f"{sum(row['status'] == 'pass' for row in rows)}/{len(rows)}"

    lines = [
        "| Measure | Result |",
        "|---|---|",
        f"| Dataset intents passed | {passed(dataset)} |",
        f"| My multi-turn cases passed | {passed(own)} |",
        f"| Errors (model unavailable after retries) | "
        f"{sum(row['status'] == 'error' for row in results)} |",
        f"| Constraint violations | {sum(len(row['violations']) for row in results)} |",
        f"| Average tool calls per task | {statistics.mean(calls):.1f} |",
        f"| Latency per model turn, p50 / p95 | {statistics.median(seconds):.1f} s / "
        f"{slowest:.1f} s |",
        f"| Average cost per task at list price | ${statistics.mean(costs):.5f} |",
        f"| Model | {', '.join(sorted(models))} |",
        f"| Date and commit | {data['date']}, `{data['commit'][:7]}` |",
        "",
    ]
    if impossible:
        ids = ", ".join(row["id"] for row in impossible)
        lines += [
            f"The dataset cannot satisfy {len(impossible)} intents as worded (no such dish in that "
            f"city, or none within the limits): {ids}. They pass only if Genie says so and leaves "
            "the cart empty.",
            "",
        ]
    not_passed = [row for row in results if row["status"] != "pass"]
    if not_passed:
        lines += ["Not passed:", ""]
        lines += [
            f"- {row['id']} ({row['text']}): "
            + "; ".join([row["status"], row["detail"], *row["violations"]])
            for row in not_passed
        ]
        lines.append("")
    if notes := [row["id"] for row in results if row["invented_prices"]]:
        lines += [f"Replies with a price that no tool returned: {', '.join(notes)}.", ""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", type=Path, default=Path("evals/results/latest.json"))
    parser.add_argument("--write", action="store_true")
    arguments = parser.parse_args()
    data = json.loads(arguments.file.read_text())
    text = table(data)
    print(text)
    if arguments.write:
        if not data["one_full_run"]:
            raise SystemExit("Not written: this file is not one full run on one commit.")
        readme = Path("README.md")
        before, _, rest = readme.read_text().partition(START)
        after = rest.partition(END)[2]
        readme.write_text(f"{before}{START}\n{text}{END}{after}")


if __name__ == "__main__":
    main()
