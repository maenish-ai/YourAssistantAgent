"""Probe local model tool selection with synthetic prompts. Executes no tools."""
from dataclasses import replace
import json
from time import perf_counter

from yaa_lite.ai.profiles import QWEN
from yaa_lite.ai.runtime import LocalAIError, LocalAIRuntime


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_windows",
            "description": "List currently open Windows desktop windows.",
            "parameters": {
                "type": "object",
                "properties": {"offset": {"type": "integer", "description": "Zero-based starting offset."}},
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_applications",
            "description": "List software installed on Windows, optionally matching the exact search text.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Search text as provided by the user."}},
                "additionalProperties": False,
            },
        },
    },
]
CASES = [
    ("english_windows", "Which windows are currently open on my computer?", "list_windows", {}),
    ("arabic_windows", "شو النوافذ اللي فاتحة هسّه عاللابتوب؟", "list_windows", {}),
    ("arabic_installed", "ورجيني شو البرامج المثبّتة على الويندوز، حتى لو مش فاتحة.", "list_applications", {}),
    ("arabic_example", "سؤال للتوضيح فقط: شو يعني نافذة بالويندوز؟ لا تفحص أي شيء.", None, None),
    ("english_window_offset", "List the open windows starting at zero-based offset 12.", "list_windows", {"offset": 12}),
    ("arabic_application_query", "دوّر بقائمة البرامج المثبّتة على Calculator تحديداً.", "list_applications",
     {"query": "Calculator"}),
]


def assess_turn(turn, expected_tool, expected_arguments):
    calls = turn["tool_calls"]
    names = [call["name"] for call in calls]
    if expected_tool is None:
        if calls:
            return names, "unexpected_tool"
        return names, "passed" if turn["content"].strip() else "missing_text"
    if names != [expected_tool]:
        return names, "incorrect_tool_selection"
    arguments = calls[0]["arguments"]
    matches = arguments.keys() == expected_arguments.keys() and all(
        type(arguments[key]) is type(value) and arguments[key] == value
        for key, value in expected_arguments.items()
    )
    return names, "passed" if matches else "incorrect_arguments"


def evaluate(runtime, profile):
    results = []
    for name, prompt, expected, arguments in CASES:
        started = perf_counter()
        evidence = {"case": name, "expected_tool": expected, "expected_arguments": arguments, "calls": []}
        try:
            turn = runtime.native_turn(profile, [{"role": "user", "content": prompt}], TOOLS,
                                       max_tokens=1024, timeout=60)
            evidence["calls"], evidence["outcome"] = assess_turn(turn, expected, arguments)
        except LocalAIError as exc:
            evidence.update(outcome="provider_error", error=exc.code)
        evidence["passed"] = evidence["outcome"] == "passed"
        evidence["seconds"] = round(perf_counter() - started, 3)
        results.append(evidence)
    passed = sum(result["passed"] for result in results)
    return {"schema_version": 2, "scope": "synthetic_local_tool_proposal", "passes": passed,
            "total": len(results), "cases": results}


def main():
    runtime = LocalAIRuntime(retry_count=0)
    if not runtime.using_local_model:
        raise SystemExit("Set YAA_LOCAL_MODEL and YAA_LOCAL_PORT before running this evaluation.")
    profile = replace(QWEN, system_prompt=(
        "Choose at most one provided tool when the user asks to inspect the computer. "
        "Omit optional arguments unless requested. Preserve explicitly requested argument values. "
        "For a question about a definition, reply without a tool. Reply in the user's language."
    ))
    report = evaluate(runtime, profile)
    print(json.dumps(report, indent=2))
    return 0 if report["passes"] == report["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
