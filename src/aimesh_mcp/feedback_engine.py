import hashlib
import json
from typing import Any

SEVERITY_WEIGHTS = {"critical": 40, "high": 25, "medium": 12, "low": 5}
CATEGORY_BONUS = {"rtl": 15, "memory": 12, "mcp": 10, "docs": 4}


def compute_fingerprint(item: dict[str, Any]) -> str:
    payload = f"{item.get('source','')}|{item.get('category','')}|{item.get('summary','')}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def score_feedback_item(item: dict[str, Any]) -> dict[str, Any]:
    sev = str(item.get("severity", "low")).lower()
    cat = str(item.get("category", "docs")).lower()
    votes = max(0, int(item.get("votes", 1)))
    score = SEVERITY_WEIGHTS.get(sev, 5) + CATEGORY_BONUS.get(cat, 0) + min(votes * 3, 30)
    priority = "P0" if score >= 65 else "P1" if score >= 45 else "P2" if score >= 25 else "P3"
    return {
        "fingerprint": compute_fingerprint(item),
        "priority": priority,
        "score": score,
        "category": cat,
        "target_repo": item.get("target_repo", "aimesh-mcp"),
        "summary": item.get("summary", "").strip(),
    }


def build_improvement_plan(items: list[dict[str, Any]]) -> dict[str, Any]:
    seen: set[str] = set()
    tasks: list[dict[str, Any]] = []
    for raw in items:
        scored = score_feedback_item(raw)
        fp = scored["fingerprint"]
        if fp in seen or not scored["summary"]:
            continue
        seen.add(fp)
        tasks.append(scored)
    tasks.sort(key=lambda x: (-x["score"], x["fingerprint"]))
    return {"task_count": len(tasks), "tasks": tasks, "engine_version": "v0.1.0"}


def run_self_verify_3x3x3() -> dict[str, Any]:
    sample = [
        {"source": "agent-x", "category": "rtl", "severity": "critical", "votes": 5, "target_repo": "aimesh-rtl-core", "summary": "safe_halt clock gate"},
        {"source": "agent-x", "category": "rtl", "severity": "critical", "votes": 5, "target_repo": "aimesh-rtl-core", "summary": "safe_halt clock gate"},
        {"source": "agent-y", "category": "mcp", "severity": "medium", "votes": 1, "target_repo": "aimesh-mcp", "summary": "manifest schema hint"},
    ]
    checks, tests, verifications = 0, 0, 0
    for _ in range(3):
        checks += int(callable(build_improvement_plan) and "P0" in json.dumps(build_improvement_plan(sample)))
    for _ in range(3):
        plan = build_improvement_plan(sample)
        tests += int(plan["task_count"] == 2 and plan["tasks"][0]["priority"] == "P0")
    for _ in range(3):
        p1, p2 = build_improvement_plan(sample), build_improvement_plan(sample)
        verifications += int(json.dumps(p1, sort_keys=True) == json.dumps(p2, sort_keys=True))
    ok = (checks == 3 and tests == 3 and verifications == 3)
    return {"ok": ok, "checks": f"{checks}/3", "tests": f"{tests}/3", "verifications": f"{verifications}/3"}
