"""Run the deterministic S0 goal/task contract baseline without external services."""
from __future__ import annotations

from dataclasses import asdict
import json

from yaa_lite.agent.task_baseline import run_task_contract_baseline


def main() -> int:
    report = run_task_contract_baseline()
    output = asdict(report) | {"pass_rate": report.pass_rate}
    print(json.dumps(output, ensure_ascii=False, sort_keys=True))
    return 0 if report.failed_cases == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
