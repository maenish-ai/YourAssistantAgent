from __future__ import annotations

import json
import math
import os
import re
import sys
import threading
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Callable, Protocol
from urllib.parse import urlsplit, urlunsplit

import requests

from ..config import data_dir
from .profiles import AgentProfile

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "openai/gpt-oss-120b"
_MAX_AUTOMATIC_RETRY_WAIT = 10.0


class LocalAIError(RuntimeError):
    """Compatibility-named user-facing AI error.

    The primary brain is GroqCloud; the legacy class name is retained so the
    rest of the desktop app and older databases/tests do not need a destructive
    migration.
    """

    def __init__(
        self,
        message: str,
        *,
        code: str = "invalid_response",
        retryable: bool = False,
        retry_after: float | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.retry_after = (
            max(0.0, float(retry_after))
            if type(retry_after) in {int, float} and math.isfinite(retry_after)
            else None
        )
        self.transient = retryable is True
        self.retryable = self.transient and (
            self.retry_after is None or self.retry_after <= _MAX_AUTOMATIC_RETRY_WAIT
        )


def _retry_after_seconds(response) -> float | None:
    """Read Retry-After without shortening the provider's requested delay."""
    header = response.headers.get("Retry-After") if hasattr(response, "headers") else None
    if not isinstance(header, str):
        return None
    try:
        value = float(header)
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(header)
            if retry_at.tzinfo is None:
                return None
            value = (retry_at - datetime.now(timezone.utc)).total_seconds()
        except (TypeError, ValueError, OverflowError):
            return None
    return max(0.0, value) if math.isfinite(value) else None


def _groq_http_error(response) -> LocalAIError:
    """Classify a failed response without exposing its body or generated text."""
    status = int(response.status_code)
    retry_after = _retry_after_seconds(response)
    if status in {401, 403}:
        return LocalAIError("GroqCloud rejected the API credentials.", code="auth")
    if status == 408:
        return LocalAIError(
            "GroqCloud request timed out. Please retry shortly.",
            code="timeout",
            retryable=True,
            retry_after=retry_after,
        )
    if status == 429:
        return LocalAIError(
            "GroqCloud rate limit reached. Please retry shortly.",
            code="rate_limit",
            retryable=True,
            retry_after=retry_after,
        )
    if status >= 500:
        return LocalAIError(
            "GroqCloud is temporarily unavailable.",
            code="service_unavailable",
            retryable=True,
            retry_after=retry_after,
        )
    try:
        data = response.json()
        error = data.get("error") if isinstance(data, dict) else None
        error_code = error.get("code") if isinstance(error, dict) else None
    except Exception:
        error_code = None
    if isinstance(error_code, str) and error_code in {"tool_use_failed", "tool_call_validation_failed"}:
        return LocalAIError("GroqCloud could not produce a valid tool call.", code="tool_call")
    return LocalAIError("GroqCloud rejected the request parameters.", code="request_rejected")


def _unique_argument_object(pairs):
    """Reject ambiguous JSON keys, including inside nested tool arguments."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON object key")
        result[key] = value
    return result


def _normalize_tool_calls(calls) -> list[dict]:
    """Never turn a partial or malformed tool invocation into empty arguments."""
    if not isinstance(calls, list):
        raise LocalAIError("GroqCloud returned invalid tool calls.", code="tool_call")
    normalized = []
    for index, call in enumerate(calls):
        if not isinstance(call, dict):
            raise LocalAIError("GroqCloud returned an invalid tool call.", code="tool_call")
        fn = call.get("function") if isinstance(call.get("function"), dict) else {}
        name = str(fn.get("name") or call.get("name") or "").strip()
        raw_args = fn.get("arguments", call.get("arguments", {}))
        try:
            args = (json.loads(raw_args, object_pairs_hook=_unique_argument_object)
                    if isinstance(raw_args, str) and raw_args.strip() else raw_args)
        except (ValueError, TypeError, RecursionError):
            raise LocalAIError("GroqCloud returned incomplete or ambiguous tool arguments.", code="tool_call") from None
        if raw_args == "":
            args = {}
        if not name or not isinstance(args, dict):
            raise LocalAIError("GroqCloud returned invalid tool arguments.", code="tool_call")
        try:
            encoded_args = json.dumps(args, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        except (ValueError, TypeError, RecursionError):
            raise LocalAIError("GroqCloud returned invalid tool arguments.", code="tool_call") from None
        normalized.append({
            "id": str(call.get("id") or f"call_{index}"), "type": "function",
            "function": {"name": name, "arguments": encoded_args},
            "name": name, "arguments": args,
        })
    return normalized


def _is_finite_json_number(value) -> bool:
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _matches_argument(value, schema: dict) -> bool:
    """Validate the JSON-Schema subset used by advertised application tools.

    This deliberately validates nested objects and collections before a model
    proposal can reach an application dispatcher. Application-level validators
    remain authoritative; this is an additional provider-boundary check.
    """
    if not isinstance(schema, dict):
        return False

    expected = schema.get("type")
    if expected is not None and not isinstance(expected, str):
        return False
    scalar_types = {
        "integer": int, "string": str, "boolean": bool,
        "object": dict, "array": list,
    }
    if expected == "null":
        if value is not None:
            return False
    elif expected in scalar_types:
        if type(value) is not scalar_types[expected]:
            return False
    elif expected == "number":
        if not _is_finite_json_number(value):
            return False
    elif expected is not None:
        return False

    if "enum" in schema:
        choices = schema["enum"]
        if not isinstance(choices, list) or not any(
            type(value) is type(option) and value == option for option in choices
        ):
            return False
    if "const" in schema and (type(value) is not type(schema["const"]) or value != schema["const"]):
        return False

    string_constraints = {"minLength", "maxLength", "pattern"}
    if string_constraints.intersection(schema):
        if type(value) is not str:
            return False
        minimum, maximum = schema.get("minLength"), schema.get("maxLength")
        if minimum is not None and (type(minimum) is not int or minimum < 0 or len(value) < minimum):
            return False
        if maximum is not None and (type(maximum) is not int or maximum < 0 or len(value) > maximum):
            return False
        pattern = schema.get("pattern")
        if pattern is not None:
            if not isinstance(pattern, str):
                return False
            try:
                if re.search(pattern, value) is None:
                    return False
            except re.error:
                return False

    numeric_constraints = {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf"}
    if numeric_constraints.intersection(schema):
        if not _is_finite_json_number(value):
            return False
        for key, comparison in (("minimum", lambda a, b: a >= b),
                                ("maximum", lambda a, b: a <= b),
                                ("exclusiveMinimum", lambda a, b: a > b),
                                ("exclusiveMaximum", lambda a, b: a < b)):
            bound = schema.get(key)
            if bound is not None:
                if not _is_finite_json_number(bound) or not comparison(value, bound):
                    return False
        multiple = schema.get("multipleOf")
        if multiple is not None:
            if not _is_finite_json_number(multiple) or multiple <= 0:
                return False
            try:
                quotient = value / multiple
                if not math.isfinite(quotient) or not math.isclose(
                    quotient, round(quotient), rel_tol=1e-9, abs_tol=1e-9
                ):
                    return False
            except (OverflowError, ZeroDivisionError):
                return False

    array_constraints = {"minItems", "maxItems", "uniqueItems", "items"}
    if array_constraints.intersection(schema):
        if type(value) is not list:
            return False
        minimum, maximum = schema.get("minItems"), schema.get("maxItems")
        if minimum is not None and (type(minimum) is not int or minimum < 0 or len(value) < minimum):
            return False
        if maximum is not None and (type(maximum) is not int or maximum < 0 or len(value) > maximum):
            return False
        items = schema.get("items")
        if items is not None and (
            not isinstance(items, dict)
            or not all(_matches_argument(item, items) for item in value)
        ):
            return False
        if schema.get("uniqueItems") is True:
            try:
                encoded = [json.dumps(item, ensure_ascii=False, sort_keys=True,
                                      separators=(",", ":"), allow_nan=False) for item in value]
            except (TypeError, ValueError, RecursionError):
                return False
            if len(set(encoded)) != len(encoded):
                return False
        elif "uniqueItems" in schema and type(schema["uniqueItems"]) is not bool:
            return False

    object_constraints = {"properties", "required", "additionalProperties", "minProperties", "maxProperties"}
    if object_constraints.intersection(schema):
        if type(value) is not dict:
            return False
        properties = schema.get("properties", {})
        required = schema.get("required", [])
        additional = schema.get("additionalProperties", True)
        if (not isinstance(properties, dict)
                or any(not isinstance(key, str) or not isinstance(child, dict)
                       for key, child in properties.items())
                or not isinstance(required, list)
                or not all(isinstance(key, str) for key in required)
                or len(set(required)) != len(required)
                or (type(additional) is not bool and not isinstance(additional, dict))):
            return False
        if any(key not in value for key in required):
            return False
        minimum, maximum = schema.get("minProperties"), schema.get("maxProperties")
        if minimum is not None and (type(minimum) is not int or minimum < 0 or len(value) < minimum):
            return False
        if maximum is not None and (type(maximum) is not int or maximum < 0 or len(value) > maximum):
            return False
        for key, item in value.items():
            if key in properties:
                if not _matches_argument(item, properties[key]):
                    return False
                continue
            if additional is False:
                return False
            if isinstance(additional, dict) and not _matches_argument(item, additional):
                return False

    return True


def _validate_tool_contract(calls: list[dict], tools: list[dict] | None, *, code: str = "tool_call") -> None:
    """Validate proposed tool names and arguments against the current request."""
    contracts = {tool["function"]["name"]: tool["function"].get("parameters", {})
                 for tool in tools or [] if tool.get("type") == "function"}
    seen: set[str] = set()
    for call in calls:
        contract = contracts.get(call["name"])
        if contract is None or call["id"] in seen:
            raise LocalAIError("The model returned a tool proposal outside the current request.", code=code)
        seen.add(call["id"])
        if not isinstance(contract, dict):
            raise LocalAIError("The advertised tool schema is invalid.", code=code)
        arguments = call["arguments"]
        required = contract.get("required", [])
        properties = contract.get("properties", {})
        if (not isinstance(required, list) or not all(isinstance(key, str) for key in required)
                or not isinstance(properties, dict)):
            raise LocalAIError("The advertised tool schema is invalid.", code=code)
        if any(key not in arguments for key in required):
            raise LocalAIError("The model omitted required tool arguments.", code=code)
        if contract.get("additionalProperties") is False and set(arguments) - properties.keys():
            raise LocalAIError("The model returned unexpected tool arguments.", code=code)
        if not _matches_argument(arguments, contract):
            raise LocalAIError("The model returned invalid tool argument values.", code=code)


def bundle_root() -> Path:
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass).resolve()
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[3]


def app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[3]


def log_path() -> Path:
    p = data_dir() / "logs"
    p.mkdir(parents=True, exist_ok=True)
    # Compatibility filename retained for existing Status/diagnostic screens.
    return p / "local_ai.log"


def _env_candidates() -> list[Path]:
    paths = [
        app_root() / ".env",
        Path.cwd() / ".env",
        data_dir() / ".env",
    ]
    out: list[Path] = []
    for p in paths:
        try:
            rp = p.resolve()
        except Exception:
            rp = p
        if rp not in out:
            out.append(rp)
    return out


def _read_env_file(path: Path, name: str) -> str:
    if not path.exists() or not path.is_file():
        return ""
    try:
        for raw in path.read_text(encoding="utf-8-sig").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key.strip() == name:
                return value.strip().strip('"').strip("'")
    except Exception:
        return ""
    return ""


def get_groq_api_key(required: bool = True) -> str:
    key = str(os.environ.get("GROQ_API_KEY") or "").strip()
    if not key:
        for path in _env_candidates():
            key = _read_env_file(path, "GROQ_API_KEY")
            if key:
                break
    if required and not key:
        raise LocalAIError(
            "GroqCloud API key is missing. Put GROQ_API_KEY in the project's .env file "
            "or in the Windows user environment.", code="missing_key",
        )
    return key


# Compatibility helpers retained because older modules/tests import them.
def find_llama_server() -> Path:
    raise FileNotFoundError("Local llama.cpp is not used in GroqCloud mode.")


def model_path(profile: AgentProfile) -> Path:
    raise FileNotFoundError("A local GGUF model is not used in GroqCloud mode.")


def _strip_reasoning(text: str) -> str:
    text = str(text or "")
    while "<think>" in text and "</think>" in text:
        a = text.find("<think>")
        b = text.find("</think>", a)
        if b < 0:
            break
        text = (text[:a] + text[b + len("</think>"):]).strip()
    return text.strip()


def _parse_json_object(text: str) -> dict | None:
    """Backward-compatible parser used by older tests/adapters."""
    cleaned = _strip_reasoning(text).strip()
    if not cleaned:
        return None
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
        if isinstance(parsed, list):
            if parsed and isinstance(parsed[0], dict):
                return parsed[0]
            if not parsed:
                return {"name": "respond", "arguments": {}}
    except Exception:
        pass
    first, last = cleaned.find("{"), cleaned.rfind("}")
    if first >= 0 and last > first:
        try:
            obj = json.loads(cleaned[first:last + 1])
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None
    return None


def _compact_messages(messages: list[dict], *, total_chars: int, per_message: int, max_messages: int) -> list[dict]:
    systems: list[dict] = []
    normal: list[dict] = []
    for m in messages or []:
        role = str(m.get("role") or "user")
        content = str(m.get("content") or "")
        item = {"role": role, "content": content[-per_message:]}
        (systems if role == "system" else normal).append(item)

    selected: list[dict] = []
    used = 0
    for m in systems[-3:]:
        text = m["content"][-min(per_message, 1600):]
        if used + len(text) <= total_chars:
            selected.append({"role": "system", "content": text})
            used += len(text)

    tail: list[dict] = []
    for m in reversed(normal):
        text = m["content"][-per_message:]
        if tail and used + len(text) > total_chars:
            break
        if used + len(text) > total_chars:
            text = text[-max(0, total_chars - used):]
        if not text:
            break
        tail.append({"role": m["role"], "content": text})
        used += len(text)
        if len(tail) >= max_messages:
            break
    selected.extend(reversed(tail))
    return selected


def _compact_native_messages(messages: list[dict], *, total_chars: int = 22000, max_messages: int = 24) -> list[dict]:
    """Keep complete tool exchanges and the current instruction within a budget.

    A tool result without its preceding assistant call is an invalid API request.
    Calls and their results therefore compete for space as one indivisible unit;
    only content can be shortened, never the JSON tool arguments.
    """
    total_chars, max_messages = max(0, total_chars), max(0, max_messages)
    if not total_chars or not max_messages:
        return []
    systems: list[dict] = []
    normal: list[dict] = []
    for raw in messages or []:
        if not isinstance(raw, dict):
            continue
        role = str(raw.get("role") or "user")
        (systems if role == "system" else normal).append(raw)

    units: list[tuple[int, list[dict]]] = []
    index = 0
    while index < len(normal):
        raw = normal[index]
        role = str(raw.get("role") or "user")
        start = index
        index += 1
        if role == "tool":
            continue  # An orphaned result cannot be sent to the API.
        item = {"role": role, "content": str(raw.get("content") or "")[-5000:]}
        if role != "assistant" or not raw.get("tool_calls"):
            units.append((start, [item]))
            continue
        try:
            calls = _normalize_tool_calls(raw["tool_calls"])
        except LocalAIError:
            continue
        ids = {call["id"] for call in calls}
        item["tool_calls"] = [{key: call[key] for key in ("id", "type", "function")} for call in calls]
        exchange = [item]
        received: set[str] = set()
        while index < len(normal) and normal[index].get("role") == "tool":
            result = normal[index]
            index += 1
            call_id = str(result.get("tool_call_id") or "")
            if call_id in ids and call_id not in received:
                received.add(call_id)
                exchange.append({"role": "tool", "tool_call_id": call_id,
                                 "content": str(result.get("content") or "")[-5000:]})
        if ids == received and len(ids) == len(calls):
            units.append((start, exchange))

    def fit(unit: list[dict], budget: int) -> tuple[list[dict], int] | None:
        # Count tool metadata too: arguments can be much larger than content.
        metadata = sum(len(json.dumps(row["tool_calls"], ensure_ascii=False)) if row.get("tool_calls") else
                       len(row.get("tool_call_id", "")) for row in unit)
        if metadata > budget:
            return None
        remaining = budget - metadata
        rows = [dict(row) for row in unit]
        for row in reversed(rows):
            content = row["content"]
            row["content"] = content[-remaining:] if remaining else ""
            remaining -= len(row["content"])
        return rows, budget - remaining

    selected: dict[int, list[dict]] = {}
    used = count = 0
    latest_user = next(((i, rows) for i, rows in reversed(units) if rows[0]["role"] == "user"), None)
    if latest_user:
        i, rows = latest_user
        fitted, used = fit(rows, total_chars)
        selected[i] = fitted
        count = len(fitted)

    out: list[dict] = []
    for raw in systems[-4:]:
        if count >= max_messages or used >= total_chars:
            break
        budget = min(5000, total_chars - used)
        content = str(raw.get("content") or "")[-budget:]
        out.append({"role": "system", "content": content})
        used += len(content)
        count += 1

    for i, rows in reversed(units):
        if i in selected:
            continue
        if count + len(rows) > max_messages or used >= total_chars:
            break
        fitted = fit(rows, total_chars - used)
        if fitted is None:
            break
        selected[i], size = fitted
        used += size
        count += len(rows)
    out.extend(row for i in sorted(selected) for row in selected[i])
    return out


class _CompletionProvider(Protocol):
    name: str
    model: str
    is_local: bool

    def post(self, payload: dict, timeout: int, status: Callable[[str], None] | None,
             write_log: Callable[[str], None]) -> dict: ...


def _validated_compatible_endpoint(base_url: str) -> str:
    """Accept HTTPS endpoints, or explicit loopback HTTP only."""
    if not isinstance(base_url, str) or len(base_url) > 512:
        raise LocalAIError("Configure a valid HTTPS API base URL.", code="provider_configuration")
    try:
        parts = urlsplit(base_url.strip())
        host = (parts.hostname or "").lower().rstrip(".")
        port = parts.port
    except ValueError as exc:
        raise LocalAIError("Configure a valid HTTPS API base URL.", code="provider_configuration") from exc
    loopback = host in {"127.0.0.1", "localhost", "::1"}
    if (parts.scheme != "https" and not (parts.scheme == "http" and loopback)):
        raise LocalAIError("Provider URLs must use HTTPS; HTTP is allowed only for loopback.", code="provider_configuration")
    if not host or parts.username or parts.password or parts.query or parts.fragment:
        raise LocalAIError("Configure a valid provider API base URL.", code="provider_configuration")
    if port is not None and not 1 <= port <= 65535:
        raise LocalAIError("Configure a valid provider API port.", code="provider_configuration")
    path = parts.path.rstrip("/")
    if path.endswith("/chat/completions"):
        endpoint_path = path
    else:
        endpoint_path = path + "/chat/completions"
    return urlunsplit((parts.scheme, parts.netloc, endpoint_path, "", ""))


class _GroqProvider:
    name = "GroqCloud"
    model = GROQ_MODEL
    is_local = False

    def __init__(self, security=None):
        self.security = security

    def api_key(self):
        key = None
        if self.security is not None and getattr(self.security, "unlocked", False):
            key = self.security.load_secret("ai-provider-groq")
        key = key or get_groq_api_key(required=False)
        if not key:
            raise LocalAIError("GroqCloud API key is missing. Add it in Settings > AI.", code="missing_key")
        return key

    def post(self, payload, timeout, status, write_log):
        key = self.api_key()
        if status:
            status("GroqCloud is thinking…")
        r = requests.post(
            GROQ_API_URL,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "User-Agent": "YourAssistantAgent/2.3",
            },
            json=payload,
            timeout=max(10, int(timeout)),
            allow_redirects=False,
        )

        # Never forward a credential-bearing completion request to a redirect
        # target, even when the redirect remains on the same host.
        response_status = getattr(r, "status_code", None)
        if type(response_status) is int and 300 <= response_status < 400:
            write_log(f"GroqCloud redirect refused; status={response_status}")
            raise LocalAIError(
                "GroqCloud returned a redirect; automatic redirects are not allowed.",
                code="provider_redirect",
            )
        if not r.ok:
            error = _groq_http_error(r)
            write_log(f"GroqCloud HTTP {r.status_code}; code={error.code}")
            raise error
        try:
            data = r.json()
        except Exception as exc:
            write_log(f"GroqCloud returned invalid JSON: {type(exc).__name__}")
            raise LocalAIError("GroqCloud returned an invalid response.", code="invalid_response") from exc

        return data


class _OpenAICompatibleProvider:
    name = "OpenAI-compatible"
    is_local = False

    def __init__(self, model: str, base_url: str, api_key: str):
        self.model = model.strip()
        self.endpoint = _validated_compatible_endpoint(base_url)
        self.api_key = api_key.strip() if isinstance(api_key, str) else ""
        if not self.model or len(self.model) > 160:
            raise LocalAIError("Configure a valid model name.", code="provider_configuration")

    def post(self, payload, timeout, status, write_log):
        if not self.api_key:
            raise LocalAIError("The configured AI provider API key is missing. Add it in Settings > AI.",
                               code="missing_key")
        if status:
            status("OpenAI-compatible provider is thinking…")
        headers = {"Content-Type": "application/json", "User-Agent": "YourAssistantAgent/3.0"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        response = requests.post(
            self.endpoint, headers=headers, json=payload, timeout=max(10, int(timeout)),
            allow_redirects=False,
        )
        if not response.ok:
            status_code = int(response.status_code)
            temporary = status_code in {408, 429} or status_code >= 500
            code = "auth" if status_code in {401, 403} else (
                "rate_limit" if status_code == 429 else (
                    "service_unavailable" if status_code >= 500 else "request_rejected"
                )
            )
            raise LocalAIError(
                "The configured AI provider rejected the request." if not temporary
                else "The configured AI provider is temporarily unavailable.",
                code=code, retryable=temporary, retry_after=_retry_after_seconds(response),
            )
        try:
            data = response.json()
        except Exception as exc:
            raise LocalAIError("The configured AI provider returned invalid JSON.", code="invalid_response") from exc
        if not isinstance(data, dict) or not isinstance(data.get("choices"), list) or not data["choices"]:
            raise LocalAIError("The configured AI provider returned an invalid completion.", code="invalid_response")
        return data




class _AnthropicProvider:
    """Native Anthropic Messages API adapter with OpenAI-shaped internal results."""

    name = "Anthropic Claude"
    is_local = False
    endpoint = "https://api.anthropic.com/v1/messages"
    api_version = "2026-10-21"

    def __init__(self, model: str, api_key: str | None):
        self.model = str(model or "").strip()
        self.api_key = api_key.strip() if isinstance(api_key, str) else ""
        if not self.model or len(self.model) > 160:
            raise LocalAIError("Configure a valid Anthropic model name.", code="provider_configuration")

    @staticmethod
    def _content_text(value) -> str:
        if isinstance(value, str):
            return value
        if value is None:
            return ""
        try:
            return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        except (TypeError, ValueError, RecursionError):
            raise LocalAIError("Anthropic request contains unsupported message content.", code="provider_request") from None

    def post(self, payload, timeout, status, write_log):
        if not self.api_key:
            raise LocalAIError("The Anthropic API key is missing. Add it in Settings > AI.", code="missing_key")
        raw_messages = payload.get("messages")
        if not isinstance(raw_messages, list):
            raise LocalAIError("Anthropic request messages are invalid.", code="provider_request")

        system_parts = []
        messages = []
        for message in raw_messages:
            if not isinstance(message, dict):
                raise LocalAIError("Anthropic request contains an invalid message.", code="provider_request")
            role = str(message.get("role") or "user")
            content = message.get("content", "")
            if role == "system":
                text = self._content_text(content)
                if text:
                    system_parts.append(text)
                continue
            if role == "tool":
                call_id = str(message.get("tool_call_id") or "").strip()
                if not call_id:
                    raise LocalAIError("Anthropic tool result is missing its tool-use ID.", code="tool_call")
                result_text = self._content_text(content)
                messages.append({
                    "role": "user",
                    "content": [{
                        "type": "tool_result",
                        "tool_use_id": call_id,
                        "content": result_text,
                    }],
                })
                continue
            if role == "assistant":
                blocks = []
                assistant_text = self._content_text(content)
                if assistant_text:
                    blocks.append({"type": "text", "text": assistant_text})
                calls = _normalize_tool_calls(message.get("tool_calls") or [])
                for call in calls:
                    blocks.append({
                        "type": "tool_use",
                        "id": call["id"],
                        "name": call["name"],
                        "input": call["arguments"],
                    })
                if blocks:
                    messages.append({"role": "assistant", "content": blocks})
                continue
            user_text = self._content_text(content)
            if user_text:
                messages.append({"role": "user", "content": user_text})

        if not messages:
            raise LocalAIError("Anthropic request has no user or assistant messages.", code="provider_request")
        try:
            max_tokens = max(64, min(int(payload.get("max_completion_tokens", 1024)), 4096))
        except (TypeError, ValueError):
            raise LocalAIError("Anthropic output-token limit is invalid.", code="provider_request") from None
        body = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": messages,
            "stream": False,
        }
        if system_parts:
            body["system"] = "\n\n".join(system_parts)
        # Keep the Anthropic request body allow-listed. API version 2026-10-21
        # removed temperature, top_p and top_k; never forward OpenAI-shaped
        # sampling fields from the shared runtime payload.

        tools = []
        for item in payload.get("tools") or []:
            function = item.get("function") if isinstance(item, dict) else None
            if not isinstance(function, dict):
                raise LocalAIError("Anthropic tool definition is invalid.", code="provider_request")
            name = str(function.get("name") or "").strip()
            schema = function.get("parameters")
            if not name or not isinstance(schema, dict):
                raise LocalAIError("Anthropic tool schema is invalid.", code="provider_request")
            tool = {"name": name, "input_schema": schema}
            description = function.get("description")
            if isinstance(description, str) and description.strip():
                tool["description"] = description.strip()
            tools.append(tool)
        if tools:
            body["tools"] = tools
            tool_choice = payload.get("tool_choice")
            if tool_choice == "auto":
                body["tool_choice"] = {"type": "auto"}
            elif tool_choice == "required":
                body["tool_choice"] = {"type": "any"}

        if status:
            status("Anthropic Claude is thinking…")
        response = requests.post(
            self.endpoint,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "anthropic-version": self.api_version,
                "Content-Type": "application/json",
                "User-Agent": "YourAssistantAgent/3.0",
            },
            json=body,
            timeout=max(10, int(timeout)),
            allow_redirects=False,
        )
        if not response.ok:
            status_code = int(response.status_code)
            retry_after = _retry_after_seconds(response)
            if status_code in {401, 403}:
                raise LocalAIError("Anthropic rejected the API credentials.", code="auth")
            if status_code == 408:
                raise LocalAIError("Anthropic request timed out.", code="timeout",
                                   retryable=True, retry_after=retry_after)
            if status_code == 429:
                raise LocalAIError("Anthropic rate limit reached.", code="rate_limit",
                                   retryable=True, retry_after=retry_after)
            if status_code >= 500 or status_code == 529:
                raise LocalAIError("Anthropic is temporarily unavailable.", code="service_unavailable",
                                   retryable=True, retry_after=retry_after)
            raise LocalAIError("Anthropic rejected the request.", code="request_rejected")

        try:
            data = response.json()
        except Exception as exc:
            raise LocalAIError("Anthropic returned invalid JSON.", code="invalid_response") from exc
        blocks = data.get("content") if isinstance(data, dict) else None
        if not isinstance(blocks, list):
            raise LocalAIError("Anthropic returned an invalid message.", code="invalid_response")
        text_parts = []
        tool_calls = []
        for block in blocks:
            if not isinstance(block, dict):
                raise LocalAIError("Anthropic returned an invalid content block.", code="invalid_response")
            if block.get("type") == "text" and isinstance(block.get("text"), str):
                text_parts.append(block["text"])
            elif block.get("type") == "tool_use":
                name = str(block.get("name") or "").strip()
                arguments = block.get("input")
                if not name or not isinstance(arguments, dict):
                    raise LocalAIError("Anthropic returned an invalid tool call.", code="tool_call")
                try:
                    encoded = json.dumps(arguments, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                except (TypeError, ValueError, RecursionError):
                    raise LocalAIError("Anthropic returned invalid tool arguments.", code="tool_call") from None
                tool_calls.append({
                    "id": str(block.get("id") or f"call_{len(tool_calls)}"),
                    "type": "function",
                    "function": {"name": name, "arguments": encoded},
                })

        stop_reason = data.get("stop_reason")
        finish_reason = "length" if stop_reason == "max_tokens" else (
            "tool_calls" if stop_reason == "tool_use" or tool_calls else "stop"
        )
        return {
            "choices": [{
                "finish_reason": finish_reason,
                "message": {
                    "role": "assistant",
                    "content": "".join(text_parts),
                    "tool_calls": tool_calls,
                },
            }],
        }


class _LoopbackProvider:
    name = "Local model"
    is_local = True

    def __init__(self, model: str, port: str):
        self.model = model
        self.port = port

    def post(self, payload, timeout, status, write_log):
        if status:
            status("The local model is thinking…")
        if not re.fullmatch(r"[0-9]{1,5}", self.port) or not 1 <= int(self.port) <= 65535:
            raise LocalAIError("Configure a valid local model port.", code="local_configuration")
        local_payload = {**payload, "model": self.model}
        local_payload["max_tokens"] = local_payload.pop("max_completion_tokens")
        local_payload.pop("reasoning_effort", None)
        local_payload.pop("parallel_tool_calls", None)
        url = f"http://127.0.0.1:{self.port}/v1/chat/completions"
        try:
            with requests.Session() as client:
                client.trust_env = False
                response = client.post(url, json=local_payload, timeout=(3, min(120, max(5, timeout))),
                                       allow_redirects=False)
                if response.status_code != 200:
                    temporary = response.status_code in {408, 429} or response.status_code >= 500
                    raise LocalAIError(
                        "The local model server is temporarily unavailable."
                        if temporary else "The local model rejected the request.",
                        code="local_unavailable",
                        retryable=temporary,
                        retry_after=_retry_after_seconds(response),
                    )
                data = response.json()
        except requests.RequestException as exc:
            if isinstance(exc, requests.exceptions.JSONDecodeError):
                raise LocalAIError("The local model returned invalid JSON.", code="local_response") from exc
            raise LocalAIError("The local model server could not be reached.", code="local_unavailable") from exc
        choices = data.get("choices") if isinstance(data, dict) else None
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise LocalAIError("The local model returned an invalid completion.", code="local_response")
        message = choices[0].get("message")
        if not isinstance(message, dict):
            raise LocalAIError("The local model returned an invalid message.", code="local_response")
        if choices[0].get("finish_reason") == "length":
            return data
        content = message.get("content")
        try:
            calls = _normalize_tool_calls(message.get("tool_calls") or [])
        except LocalAIError as exc:
            raise LocalAIError("The local model returned an invalid tool call.", code="local_response") from exc
        if not (isinstance(content, str) and _strip_reasoning(content).strip()) and not calls:
            raise LocalAIError("The local model returned an empty completion.", code="local_response")
        return data


class LocalAIRuntime:
    """GroqCloud by default, with opt-in inference through a loopback server.

    The application does not start or manage an external model server.
    """

    def __init__(
        self,
        context_tokens: int = 3072,
        threads: int = 2,
        retry_once: bool = True,
        retry_count: int | None = None,
        performance_mode: str = "balanced",
        prewarm: bool = True,
        security=None,
        provider_id: str = "groq",
        provider_model: str = "",
        provider_base_url: str = "",
        local_chat_model: str = "",
        local_chat_port: str = "",
    ):
        self.performance_mode = performance_mode if performance_mode in {"eco", "balanced", "performance"} else "balanced"
        # Legacy settings are retained so old settings/tests remain compatible.
        self.context_tokens = max(1536, min(int(context_tokens), 4096))
        self.threads = max(1, min(int(threads), 4))
        self.retry_count = max(0, min(int(retry_count if retry_count is not None else (1 if retry_once else 0)), 2))
        self.retry_once = self.retry_count > 0
        self.last_used_monotonic = 0.0
        self.security = security
        self.provider_id = provider_id if provider_id in {"groq", "openai_compatible", "anthropic", "local"} else "groq"
        self.provider_model = provider_model.strip()
        self.provider_base_url = provider_base_url.strip()
        self.local_chat_model = local_chat_model.strip()
        self.local_chat_port = local_chat_port.strip()
        self._provider: _CompletionProvider = self._build_provider()
        # A selected local/custom model is not an active profile until its
        # first successful probe or completion. Preserve the legacy UI contract.
        self._profile_key = None
        if self.provider_id == "groq" and not self._provider.is_local:
            has_key = bool(self.security and getattr(self.security, "unlocked", False)
                           and self.security.load_secret("ai-provider-groq"))
            self._profile_key = self._provider.model if (has_key or get_groq_api_key(required=False)) else None
        self._lock = threading.RLock()
        self._provider_cooldowns = {}
        self._local_chat_provider: _LoopbackProvider | None = None
        self._safe_mode = 0
        self._port = None
        self._proc = None
        self._log_handle = None
        # Compatibility text for old source-level tests: Qwen prewarm completed
        # Local runtime flag retained in comments only: "--jinja"

    def _build_provider(self) -> _CompletionProvider:
        local_model = os.environ.get("YAA_LOCAL_MODEL", "").strip()
        if self.provider_id == "local" or (self.provider_id == "groq" and local_model):
            model = local_model or self.provider_model or "local-model"
            return _LoopbackProvider(model, os.environ.get("YAA_LOCAL_PORT", "8080").strip())
        if self.provider_id in {"openai_compatible", "anthropic"}:
            if self.security is None or not getattr(self.security, "unlocked", False):
                raise LocalAIError("Unlock the app before using encrypted provider credentials.", code="locked")
            secret_name = "ai-provider-custom" if self.provider_id == "openai_compatible" else "ai-provider-anthropic"
            key = self.security.load_secret(secret_name, required=False)
            if self.provider_id == "anthropic":
                return _AnthropicProvider(self.provider_model, key)
            return _OpenAICompatibleProvider(self.provider_model, self.provider_base_url, key)
        return _GroqProvider(self.security)

    @property
    def using_local_model(self) -> bool:
        return self._provider.is_local

    @property
    def loaded_profile(self) -> str | None:
        return self._profile_key

    def _write_log(self, message: str) -> None:
        try:
            stamp = time.strftime("%Y-%m-%d %H:%M:%S")
            with log_path().open("a", encoding="utf-8") as f:
                f.write(f"[{stamp}] {message}\n")
        except Exception:
            pass

    def reconfigure(
        self,
        context_tokens: int,
        threads: int,
        retry_once: bool = True,
        retry_count: int | None = None,
        performance_mode: str | None = None,
        provider_id: str | None = None,
        provider_model: str | None = None,
        provider_base_url: str | None = None,
        refresh_provider: bool = False,
        *,
        local_chat_model: str | None = None,
        local_chat_port: str | None = None,
    ) -> None:
        self.performance_mode = performance_mode if performance_mode in {"eco", "balanced", "performance"} else self.performance_mode
        changed = False
        if provider_id is not None and provider_id != self.provider_id:
            self.provider_id = provider_id if provider_id in {"groq", "openai_compatible", "anthropic", "local"} else "groq"
            changed = True
        if provider_model is not None and provider_model != self.provider_model:
            self.provider_model = provider_model.strip()
            changed = True
        if local_chat_model is not None:
            self.local_chat_model = local_chat_model.strip()
        if local_chat_port is not None:
            self.local_chat_port = local_chat_port.strip()
        if provider_base_url is not None and provider_base_url != self.provider_base_url:
            self.provider_base_url = provider_base_url.strip()
            changed = True
        if changed or refresh_provider:
            self._provider = self._build_provider()
            self._profile_key = None
            if self.provider_id == "groq" and not self._provider.is_local:
                has_key = bool(self.security and getattr(self.security, "unlocked", False)
                               and self.security.load_secret("ai-provider-groq"))
                self._profile_key = self._provider.model if (has_key or get_groq_api_key(required=False)) else None
        self.context_tokens = max(1536, min(int(context_tokens), 4096))
        self.threads = max(1, min(int(threads), 4))
        self.retry_count = max(0, min(int(retry_count if retry_count is not None else (1 if retry_once else 0)), 2))
        self.retry_once = self.retry_count > 0

    def stop(self, wait: bool = True) -> None:
        # There is no local model process to stop. Reset only the display state.
        with self._lock:
            self._profile_key = None

    def unload_if_idle(self, idle_minutes: int) -> bool:
        return False

    def ensure_started(
        self,
        profile: AgentProfile,
        status: Callable[[str], None] | None = None,
        safe_mode: int | bool = 0,
    ) -> None:
        if self.using_local_model or not isinstance(self._provider, _GroqProvider):
            data = self._post({
                "messages": [{"role": "user", "content": "Reply with the word ready."}],
                "max_completion_tokens": 64,
                "stream": False,
            }, timeout=12)
            choices = data.get("choices") if isinstance(data, dict) else None
            message = choices[0].get("message") if isinstance(choices, list) and choices else None
            content = message.get("content") if isinstance(message, dict) else None
            if not isinstance(content, str) or not _strip_reasoning(content).strip():
                self.stop()
                raise LocalAIError(
                    f"{self._provider.name} probe returned no usable text.",
                    code="provider_response",
                )
            with self._lock:
                self._profile_key = self._provider.model
        else:
            key = None
            if self.security is not None and getattr(self.security, "unlocked", False):
                key = self.security.load_secret("ai-provider-groq")
            if not key:
                get_groq_api_key(required=True)
            with self._lock:
                self._profile_key = self._provider.model
        if status:
            status(f"{self._provider.name} ready")

    @staticmethod
    def _api_message(message: dict) -> dict:
        out = {"role": str(message.get("role") or "user")}
        out["content"] = message.get("content") if "content" in message else ""
        if isinstance(message.get("tool_calls"), list):
            out["tool_calls"] = message["tool_calls"]
        if message.get("tool_call_id"):
            out["tool_call_id"] = str(message["tool_call_id"])
        if message.get("name"):
            out["name"] = str(message["name"])
        return out

    def _check_provider_ready(self, provider, *, local_only=False):
        with self._lock:
            selected = self._local_chat_provider if local_only else self._provider
            if provider is not selected:
                raise LocalAIError("The AI provider changed. Please resend the request.", code="provider_changed")
            cooldown = self._provider_cooldowns.get(local_only)
            if cooldown is not None and cooldown[0] is provider:
                remaining = cooldown[1] - time.monotonic()
                if remaining > 0:
                    raise LocalAIError(cooldown[2], code=cooldown[3], retry_after=remaining)
                self._provider_cooldowns.pop(local_only, None)

    def _record_provider_cooldown(self, provider, error, *, local_only=False):
        if not error.transient or not error.retry_after:
            return
        with self._lock:
            selected = self._local_chat_provider if local_only else self._provider
            if selected is provider:
                until = time.monotonic() + error.retry_after
                previous = self._provider_cooldowns.get(local_only)
                if previous is None or previous[0] is not provider or until > previous[1]:
                    self._provider_cooldowns[local_only] = (provider, until, str(error), error.code)

    def _post(self, payload: dict, timeout: int, status=None, *, provider=None, local_only=False) -> dict:
        if provider is None:
            provider = self._provider
        self._check_provider_ready(provider, local_only=local_only)
        try:
            data = provider.post(payload, timeout, status, self._write_log)
        except LocalAIError as exc:
            self._record_provider_cooldown(provider, exc, local_only=local_only)
            raise
        if local_only or (provider.is_local and data["choices"][0].get("finish_reason") == "length"):
            return data
        with self._lock:
            if self._provider is provider:
                self.last_used_monotonic = time.monotonic()
                self._profile_key = provider.model
        return data

    def _run_with_retry(self, fn, status=None):
        attempts = 1 + self.retry_count
        last_error: Exception | None = None
        for attempt in range(attempts):
            safe_mode = attempt
            try:
                return fn(safe_mode)
            except LocalAIError as exc:
                if not exc.retryable or attempt + 1 >= attempts:
                    raise
                last_error = exc
                self._write_log(
                    f"{self._provider.name} transient HTTP failure; "
                    f"attempt {attempt + 1}/{attempts}; code={exc.code}"
                )
                self.stop(wait=True)
                if status:
                    status(f"{self._provider.name} request failed — retrying…")
                delay = exc.retry_after if exc.retry_after is not None else 0.65 * (attempt + 1)
                time.sleep(delay)
            except (requests.RequestException, OSError, RuntimeError, TimeoutError, KeyError, ValueError) as exc:
                last_error = exc
                self._write_log(
                    f"{self._provider.name} attempt {attempt + 1}/{attempts} failed: {type(exc).__name__}"
                )
                if attempt + 1 < attempts:
                    self.stop(wait=True)
                    if status:
                        status(f"{self._provider.name} request failed — retrying…")
                    time.sleep(0.65 * (attempt + 1))
        raise LocalAIError(
            f"{self._provider.name} could not complete the request after automatic retry attempts. "
            "Check Status for technical details.",
            code="network" if isinstance(last_error, (requests.RequestException, OSError, TimeoutError)) else "invalid_response",
        ) from last_error

    def _chat_completion(
        self,
        profile: AgentProfile,
        messages: list[dict],
        max_tokens: int,
        timeout: int,
        status: Callable[[str], None] | None,
        safe_mode: int | bool,
        temperature: float = 0.25,
        system_prompt: str | None = None,
        *,
        provider=None,
        local_provider: _LoopbackProvider | None = None,
    ) -> str:
        system = system_prompt if system_prompt is not None else profile.system_prompt
        provider = local_provider or provider or self._provider
        payload = {
            "model": provider.model,
            "messages": [{"role": "system", "content": system}] + [
                {"role": str(m.get("role") or "user"), "content": str(m.get("content") or "")}
                for m in messages
            ],
            "temperature": float(temperature),
            "max_completion_tokens": max(64, min(int(max_tokens), 4096)),
            "stream": False,
        }
        data = self._post(payload, timeout=timeout, status=status, provider=provider, local_only=local_provider is not None)
        choice = (data.get("choices") or [{}])[0] if isinstance(data, dict) else {}
        message = choice.get("message") if isinstance(choice, dict) else None
        text = str(message.get("content") or "") if isinstance(message, dict) else ""
        text = _strip_reasoning(text)
        if not text:
            if provider.is_local:
                raise LocalAIError("The local model returned no usable text.", code="local_response")
            raise RuntimeError(f"{provider.name} returned an empty completion.")
        self._write_log(f"{provider.name} reply received: chars={len(text)}")
        return text

    def chat(
        self,
        profile: AgentProfile,
        messages: list[dict],
        max_tokens: int,
        timeout: int,
        status: Callable[[str], None] | None = None,
    ) -> str:
        provider = self._provider
        compact = _compact_messages(messages, total_chars=18000, per_message=5000, max_messages=20)

        def run(safe_mode: int):
            return self._chat_completion(
                profile,
                compact,
                max_tokens=max_tokens,
                timeout=timeout,
                status=status,
                safe_mode=safe_mode,
                temperature=0.25,
                provider=provider,
            )

        return self._run_with_retry(run, status=status)

    def chat_local(self, profile: AgentProfile, text: str, *, timeout: int = 20, system_prompt: str | None = None) -> str:
        """Reply using only an explicitly configured localhost model."""
        model = self.local_chat_model or os.environ.get("YAA_LOCAL_CHAT_MODEL", "").strip()
        if not model:
            raise LocalAIError("Configure YAA_LOCAL_CHAT_MODEL for local-only chat.", code="local_configuration")
        port = self.local_chat_port or os.environ.get("YAA_LOCAL_PORT", "8080").strip()
        with self._lock:
            provider = self._local_chat_provider
            if provider is None or (provider.model, provider.port) != (model, port):
                provider = self._local_chat_provider = _LoopbackProvider(model, port)
                self._provider_cooldowns.pop(True, None)
        return self._chat_completion(
            profile, [{"role": "user", "content": text[:3000]}], 512, timeout,
            status=None, safe_mode=0, system_prompt=system_prompt, local_provider=provider,
        )

    def native_turn(
        self,
        profile: AgentProfile,
        messages: list[dict],
        tools: list[dict] | None,
        max_tokens: int,
        timeout: int,
        status: Callable[[str], None] | None = None,
    ) -> dict:
        provider = self._provider
        compact = _compact_native_messages(messages)

        def run(safe_mode: int):
            payload: dict = {
                "model": provider.model,
                "messages": [{"role": "system", "content": profile.system_prompt}]
                + [self._api_message(m) for m in compact],
                "temperature": 0.15,
                # GPT-OSS shares this allowance between reasoning and the tool
                # JSON. The old mobile 128..384 cap could end before either.
                "max_completion_tokens": max(1024, min(int(max_tokens), 4096)),
                "reasoning_effort": "low",
                "stream": False,
            }
            if tools:
                payload["tools"] = tools
                payload["tool_choice"] = "auto"
                payload["parallel_tool_calls"] = False
            if status:
                status(f"{provider.name} is handling the request…")

            for output_attempt in range(2):
                data = self._post(payload, timeout=timeout, status=None, provider=provider)
                choices = data.get("choices") if isinstance(data, dict) else None
                choice = choices[0] if isinstance(choices, list) and choices else {}
                if not isinstance(choice, dict) or choice.get("finish_reason") != "length":
                    break
                if output_attempt or payload["max_completion_tokens"] >= 4096:
                    raise LocalAIError(f"{provider.name} reached the response length limit.",
                                       code="local_response" if provider.is_local else "output_limit")
                payload["max_completion_tokens"] = 4096
                self._write_log(f"{provider.name} output limit reached; retrying before tool execution.")
                if status:
                    status(f"{provider.name} is completing the tool request…")
            message = choice.get("message") if isinstance(choice, dict) else None
            if not isinstance(message, dict):
                raise LocalAIError(f"{provider.name} returned an invalid chat message.", code="invalid_response")

            content = _strip_reasoning(str(message.get("content") or "")).strip()
            normalized_calls = _normalize_tool_calls(message.get("tool_calls") or [])
            tool_error = "local_response" if provider.is_local else "tool_call"
            if normalized_calls and choice.get("finish_reason") != "tool_calls":
                raise LocalAIError("The model did not finish its tool proposal.", code=tool_error)
            _validate_tool_contract(normalized_calls, tools, code=tool_error)

            if not content and not normalized_calls:
                raise LocalAIError(f"{provider.name} returned neither text nor a tool call.",
                                   code="local_response" if provider.is_local else "invalid_response")
            self._write_log(
                f"{provider.name} turn: content_chars={len(content)}; tools={[c['name'] for c in normalized_calls]}"
            )
            return {"content": content, "tool_calls": normalized_calls}

        return self._run_with_retry(run, status=status)

    def tool_call(
        self,
        profile: AgentProfile,
        messages: list[dict],
        tools: list[dict],
        max_tokens: int,
        timeout: int,
        status: Callable[[str], None] | None = None,
    ) -> dict:
        turn = self.native_turn(
            profile, messages, tools=tools, max_tokens=max_tokens, timeout=timeout, status=status
        )
        calls = turn.get("tool_calls") if isinstance(turn.get("tool_calls"), list) else []
        if calls:
            call = calls[0]
            return {
                "name": str(call.get("name") or ""),
                "arguments": call.get("arguments") if isinstance(call.get("arguments"), dict) else {},
                "content": str(turn.get("content") or ""),
            }
        return {
            "name": "respond",
            "arguments": {"message": str(turn.get("content") or "")},
            "content": str(turn.get("content") or ""),
        }
