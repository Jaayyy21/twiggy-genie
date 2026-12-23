"""Runs the 40 dataset intents and my own conversations end to end through the live agent.

    uv run --project backend python -m evals.run --target https://twiggy-genie-api-d0x6.onrender.com

Every case gets a fresh user. A case the model could not answer (rate limit, outage) is tried again
after a pause and, if that fails too, counted as an error, never as a pass.

--resume keeps earlier passes from the results file and repeats only the rest, or cases whose
definition changed. Numbers for the README need a full run without it: see evals/report.py."""

import argparse
import asyncio
import hashlib
import inspect
import json
from datetime import UTC, datetime
from pathlib import Path

import httpx

from evals import report
from evals.genie import ModelUnavailable, User
from evals.judge import (
    INTENTS,
    Failed,
    invented_prices,
    judge_intent,
    possible,
    reply_problems,
    violations,
)
from evals.multi_turn import CASES

PAUSES = [30, 60]  # seconds before trying a rate-limited case again


def all_cases() -> list[dict]:
    dataset = [
        {
            "id": str(intent["id"]),
            "text": intent["text"],
            "profile": intent["profile"],
            "possible": possible(intent),
            "max_total": intent["expect"].get("max_total"),
            "definition": json.dumps(intent) + inspect.getsource(judge_intent),
            "run": lambda user, intent=intent: judge_intent(intent, user),
        }
        for intent in INTENTS
    ]
    own = [
        {
            "id": case.__name__,
            "text": case.__name__.replace("_", " "),
            "profile": profile,
            "possible": True,
            "max_total": None,
            "definition": json.dumps(profile) + inspect.getsource(case),
            "run": case,
        }
        for case, profile in CASES
    ]
    return dataset + own


async def run_case(http: httpx.AsyncClient, case: dict) -> dict:
    result = {
        "id": case["id"],
        "text": case["text"],
        "possible": case["possible"],
        "hash": hashlib.sha256(case["definition"].encode()).hexdigest()[:12],
        "retries": 0,
    }
    for pause in [*PAUSES, None]:
        user = User(http, case["profile"])
        try:
            await user.start()
            try:
                result |= {"status": "pass", "detail": await case["run"](user)}
            except Failed as failure:
                result |= {"status": "fail", "detail": str(failure)}
            result["violations"] = await violations(user, case["max_total"])
            if result["violations"]:
                result["status"] = "fail"
            break
        except (ModelUnavailable, httpx.HTTPError) as error:
            problem = f"{type(error).__name__}: {error}"
            result |= {"status": "error", "detail": problem, "violations": []}
            if pause:
                result["retries"] += 1
                await asyncio.sleep(pause)
    result["invented_prices"] = invented_prices(user)
    result["turns"] = [
        {
            "said": turn.said,
            "reply": turn.text,
            "tools": [
                {key: step[key] for key in ("tool", "arguments", "ok", "result")}
                for step in turn.tools
            ],
            "model": turn.model,
            "input_tokens": turn.input_tokens,
            "output_tokens": turn.output_tokens,
            "seconds": round(turn.seconds, 2),
        }
        for turn in user.turns
    ]
    problems = [f"price ₹{price} is from no tool" for price in result["invented_prices"]]
    if problems := problems + reply_problems(result["turns"]):
        result["detail"] += "; " + "; ".join(problems)
        if result["status"] == "pass":
            result["status"] = "fail"
    return result


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True)
    parser.add_argument("--out", type=Path, default=Path("evals/results/latest.json"))
    parser.add_argument("--resume", action="store_true", help="repeat only what did not pass")
    parser.add_argument("--only", help="case ids, separated by commas")
    parser.add_argument("--parallel", type=int, default=2)
    arguments = parser.parse_args()

    cases = all_cases()
    if arguments.only:
        cases = [case for case in cases if case["id"] in arguments.only.split(",")]
    async with httpx.AsyncClient(base_url=arguments.target.rstrip("/"), timeout=120) as http:
        server = (await http.get("/health")).json()
        kept = {}
        if arguments.resume and arguments.out.exists():
            kept = {
                row["id"]: row | {"kept": True}
                for row in json.loads(arguments.out.read_text())["results"]
                if row["status"] == "pass"
            }
        slots = asyncio.Semaphore(arguments.parallel)

        async def one(case: dict) -> dict:
            old = kept.get(case["id"])
            definition = hashlib.sha256(case["definition"].encode()).hexdigest()[:12]
            if old and old["hash"] == definition:
                return old
            async with slots:
                result = await run_case(http, case)
            print(f"{result['status']:5}  {case['id']:>32}  {result['detail']}", flush=True)
            return result

        results = await asyncio.gather(*(one(case) for case in cases))
        after = (await http.get("/health")).json()
    data = {
        "target": arguments.target,
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "commit": server["commit"],
        "one_full_run": not arguments.resume and not arguments.only and server == after,
        "results": results,
    }
    arguments.out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
    print("\n" + report.table(data))


if __name__ == "__main__":
    asyncio.run(main())
