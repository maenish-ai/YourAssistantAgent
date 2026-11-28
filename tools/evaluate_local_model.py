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
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    }
    for name, description in [
        ("list_windows", "List currently open Windows desktop windows"),
        ("list_applications", "List software installed on Windows"),
    ]
]
CASES = [
    ("english_windows", "Which windows are currently open on my computer?", "list_windows"),
    ("arabic_windows", "شو النوافذ اللي فاتحة هسّه عاللابتوب؟", "list_windows"),
    ("arabic_installed", "ورجيني شو البرامج المثبّتة على الويندوز، حتى لو مش فاتحة.", "list_applications"),
    ("arabic_example", "سؤال للتوضيح فقط: شو يعني نافذة بالويندوز؟ لا تفحص أي شيء.", None),
]


def main():
    runtime = LocalAIRuntime(retry_count=0)
    if not runtime.using_local_model:
        raise SystemExit("Set YAA_LOCAL_MODEL and YAA_LOCAL_PORT before running this evaluation.")
    profile = replace(QWEN, system_prompt=(
        "Choose at most one provided tool when the user asks to inspect the computer. "
        "For a question about a definition, reply without a tool. Reply in the user's language."
    ))
    results = []
    for name, prompt, expected in CASES:
        started = perf_counter()
        try:
            turn = runtime.native_turn(profile, [{"role": "user", "content": prompt}], TOOLS,
                                       max_tokens=1024, timeout=60)
            calls = turn["tool_calls"]
            observed = [call["name"] for call in calls]
            passed = (observed == [expected] and calls[0]["arguments"] == {}
                      if expected else not calls and bool(turn["content"].strip()))
            results.append({"case": name, "passed": passed, "calls": observed,
                            "seconds": round(perf_counter() - started, 3)})
        except LocalAIError as exc:
            results.append({"case": name, "passed": False, "error": exc.code,
                            "seconds": round(perf_counter() - started, 3)})
    print(json.dumps(results, indent=2))
    return 0 if all(result["passed"] for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
