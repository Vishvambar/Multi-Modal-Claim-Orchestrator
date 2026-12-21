from __future__ import annotations

import base64
import json
import os
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol

from .image_utils import (
    ImageValidationError,
    build_openai_compatible_image_content,
    guess_mime_type,
    image_id_from_path,
    normalize_image_for_api,
    validate_image_file,
)


class VisionProviderError(RuntimeError):
    """Base error raised by multimodal vision providers."""


class ProviderTimeoutError(VisionProviderError):
    """Raised when an upstream vision provider request times out."""


class ProviderUpstreamError(VisionProviderError):
    """Raised when an upstream vision provider returns a transient/server error."""


def _classify_vision_error(provider_name: str, exc: Exception) -> VisionProviderError:
    if isinstance(exc, (ProviderTimeoutError, ProviderUpstreamError)):
        return exc
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return ProviderTimeoutError(f"{provider_name} timed out: {exc}")
    message = str(exc)
    lowered = message.lower()
    if "timeout" in lowered or "timed out" in lowered:
        return ProviderTimeoutError(f"{provider_name} timed out: {message}")
    if any(
        token in lowered
        for token in (
            "429",
            "500",
            "502",
            "503",
            "504",
            "rate limit",
            "too many requests",
            "temporarily unavailable",
            "service unavailable",
            "overloaded",
            "connection reset",
            "connection error",
        )
    ):
        return ProviderUpstreamError(f"{provider_name} upstream error: {message}")
    if isinstance(exc, VisionProviderError):
        return exc
    return VisionProviderError(f"{provider_name} error: {message}")


def _is_transient_error(exc: VisionProviderError) -> bool:
    return isinstance(exc, (ProviderTimeoutError, ProviderUpstreamError))


@dataclass(slots=True)
class VisionAttempt:
    provider: str
    model: str
    success: bool
    error: str = ""
    error_type: str = ""
    latency_seconds: float = 0.0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    image_count: int = 0


@dataclass(slots=True)
class VisionReviewResult:
    parsed: dict[str, Any]
    provider: str
    model: str
    raw_text: str
    prompt_tokens: int | None
    completion_tokens: int | None
    fallback_used: bool = False
    attempts: list[VisionAttempt] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["attempts"] = [asdict(attempt) for attempt in self.attempts]
        return data


class VisionProvider(Protocol):
    name: str

    def configured_model(self) -> str: ...

    def review_json(
        self,
        prompt_text: str,
        image_paths: list[Path],
    ) -> VisionReviewResult: ...


@dataclass(slots=True)
class OfflineVisionProvider:
    """Deterministic offline-first provider requiring zero external API keys.

    Validates that submitted images are present, non-empty, and within safety
    limits, then emits a conservative schema-valid verdict flagged for human
    review rather than hallucinating visual damage without a vision model.
    """

    name: str = "offline_deterministic"
    model: str = "offline-rule-baseline-v1"

    def configured_model(self) -> str:
        return self.model

    def review_json(
        self,
        prompt_text: str,
        image_paths: list[Path],
    ) -> VisionReviewResult:
        started = time.perf_counter()
        valid_ids: list[str] = []
        invalid_reasons: list[str] = []
        for path in image_paths:
            try:
                validate_image_file(path)
                valid_ids.append(image_id_from_path(path))
            except ImageValidationError as exc:
                invalid_reasons.append(f"{image_id_from_path(path)}: {exc}")

        all_readable = bool(valid_ids) and not invalid_reasons
        if not valid_ids:
            reason = (
                "No valid readable images were available during offline deterministic check."
            )
            risk_flags = ["manual_review_required", "damage_not_visible"]
        elif invalid_reasons:
            reason = (
                "Offline deterministic mode validated some images, but others failed checks: "
                + "; ".join(invalid_reasons)
            )
            risk_flags = ["manual_review_required"]
        else:
            reason = (
                f"Offline deterministic mode verified {len(valid_ids)} readable image file(s) "
                f"({', '.join(valid_ids)}); visual damage adjudication requires a live vision model or human review."
            )
            risk_flags = ["manual_review_required"]

        parsed: dict[str, Any] = {
            "evidence_standard_met": False,
            "evidence_standard_met_reason": reason,
            "risk_flags": risk_flags,
            "issue_type": "unknown",
            "object_part": "unknown",
            "claim_status": "not_enough_information",
            "claim_status_justification": reason,
            "supporting_image_ids": valid_ids,
            "valid_image": all_readable or bool(valid_ids),
            "severity": "unknown",
        }
        raw_text = json.dumps(parsed, ensure_ascii=False, sort_keys=True)
        latency_seconds = time.perf_counter() - started
        prompt_tokens = max(1, len(prompt_text) // 4)
        completion_tokens = max(1, len(raw_text) // 4)
        return VisionReviewResult(
            parsed=parsed,
            provider=self.name,
            model=self.model,
            raw_text=raw_text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            fallback_used=True,
            attempts=[
                VisionAttempt(
                    provider=self.name,
                    model=self.model,
                    success=True,
                    latency_seconds=round(latency_seconds, 3),
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    image_count=len(image_paths),
                )
            ],
        )


@dataclass(slots=True)
class OpenAICompatibleVisionProvider:
    name: str
    api_key_env: str
    model_env: str
    base_url: str
    default_model: str
    timeout_seconds: float = 20.0
    max_tokens: int = 1200
    default_headers: dict[str, str] | None = None
    image_detail: str = "auto"

    def configured_model(self) -> str:
        return os.getenv(self.model_env, self.default_model)

    def review_json(
        self,
        prompt_text: str,
        image_paths: list[Path],
    ) -> VisionReviewResult:
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise VisionProviderError(
                "OpenAI SDK is required for GitHub/OpenRouter vision providers. Run: pip install openai"
            ) from exc

        api_key = os.getenv(self.api_key_env)
        if not api_key:
            raise VisionProviderError(f"{self.api_key_env} is not set.")

        client_kwargs: dict[str, Any] = {
            "api_key": api_key,
            "base_url": self.base_url,
            "timeout": self.timeout_seconds,
            "max_retries": 0,
        }
        if self.default_headers:
            client_kwargs["default_headers"] = self.default_headers
        client = OpenAI(**client_kwargs)

        model = self.configured_model()
        started = time.perf_counter()
        messages = [
            {
                "role": "user",
                "content": build_openai_compatible_image_content(
                    prompt_text, image_paths, image_detail=self.image_detail
                ),
            }
        ]
        request: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": self.max_tokens,
            "response_format": {"type": "json_object"},
            "timeout": self.timeout_seconds,
        }

        try:
            response = client.chat.completions.create(**request)
        except Exception as exc:  # noqa: BLE001
            if _looks_like_response_format_issue(exc):
                request.pop("response_format", None)
                try:
                    response = client.chat.completions.create(**request)
                except Exception as retry_exc:  # noqa: BLE001
                    raise _classify_vision_error(self.name, retry_exc) from retry_exc
            else:
                raise _classify_vision_error(self.name, exc) from exc

        content = response.choices[0].message.content or "{}"
        parsed = _parse_json_object(content)
        usage = getattr(response, "usage", None)
        prompt_tokens = getattr(usage, "prompt_tokens", None) if usage else None
        completion_tokens = getattr(usage, "completion_tokens", None) if usage else None
        latency_seconds = time.perf_counter() - started
        return VisionReviewResult(
            parsed=parsed,
            provider=self.name,
            model=model,
            raw_text=content,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            attempts=[
                VisionAttempt(
                    provider=self.name,
                    model=model,
                    success=True,
                    latency_seconds=round(latency_seconds, 3),
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    image_count=len(image_paths),
                )
            ],
        )


@dataclass(slots=True)
class LocalConservativeVisionProvider(OfflineVisionProvider):
    """Backwards-compatible alias for offline conservative fallback."""

    name: str = "local_conservative"
    model: str = "no_api_key_schema_fallback"


@dataclass(slots=True)
class GeminiVisionProvider:
    name: str = "gemini"
    api_key_env: str = "GEMINI_API_KEY"
    model_env: str = "GEMINI_MODEL"
    default_model: str = "gemini-2.5-flash"
    timeout_seconds: float = 25.0
    max_tokens: int = 1200

    def configured_model(self) -> str:
        return os.getenv(self.model_env, self.default_model)

    def review_json(
        self,
        prompt_text: str,
        image_paths: list[Path],
    ) -> VisionReviewResult:
        api_key = os.getenv(self.api_key_env)
        if not api_key:
            raise VisionProviderError(f"{self.api_key_env} is not set.")
        model = self.configured_model()
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{urllib.parse.quote(model, safe='.-_')}:generateContent?key={urllib.parse.quote(api_key)}"
        )

        parts: list[dict[str, Any]] = [{"text": prompt_text}]
        for image_path in image_paths:
            normalized_path = normalize_image_for_api(image_path)
            image_id = image_id_from_path(image_path)
            parts.append(
                {
                    "text": f"Image ID: {image_id}. Use this exact ID when this image supports the decision."
                }
            )
            parts.append(
                {
                    "inline_data": {
                        "mime_type": guess_mime_type(normalized_path),
                        "data": base64.b64encode(normalized_path.read_bytes()).decode(
                            "ascii"
                        ),
                    }
                }
            )

        response_schema = {
            "type": "object",
            "properties": {
                "evidence_standard_met": {"type": "boolean"},
                "evidence_standard_met_reason": {"type": "string"},
                "risk_flags": {"type": "array", "items": {"type": "string"}},
                "issue_type": {"type": "string"},
                "object_part": {"type": "string"},
                "claim_status": {"type": "string"},
                "claim_status_justification": {"type": "string"},
                "supporting_image_ids": {"type": "array", "items": {"type": "string"}},
                "valid_image": {"type": "boolean"},
                "severity": {"type": "string"},
            },
            "required": [
                "evidence_standard_met",
                "evidence_standard_met_reason",
                "risk_flags",
                "issue_type",
                "object_part",
                "claim_status",
                "claim_status_justification",
                "supporting_image_ids",
                "valid_image",
                "severity",
            ],
        }
        payload = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": 0,
                "maxOutputTokens": self.max_tokens,
                "responseMimeType": "application/json",
                "responseSchema": response_schema,
            },
        }
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        started = time.perf_counter()
        try:
            with urllib.request.urlopen(
                request, timeout=self.timeout_seconds
            ) as response:
                body = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore") if exc.fp else str(exc)
            if exc.code in {429, 500, 502, 503, 504}:
                raise ProviderUpstreamError(
                    f"gemini upstream HTTP {exc.code}: {detail}"
                ) from exc
            raise VisionProviderError(f"gemini HTTP {exc.code}: {detail}") from exc
        except (TimeoutError, socket.timeout) as exc:
            raise ProviderTimeoutError(f"gemini timed out: {exc}") from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise ProviderTimeoutError(f"gemini timed out: {exc.reason}") from exc
            raise ProviderUpstreamError(f"gemini network error: {exc.reason}") from exc
        except Exception as exc:  # noqa: BLE001
            raise _classify_vision_error(self.name, exc) from exc

        data = json.loads(body)
        content_parts = (
            data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        )
        text = "\n".join(
            part.get("text", "") for part in content_parts if part.get("text")
        )
        if not text:
            raise VisionProviderError(f"Gemini returned no text content: {body[:300]}")
        try:
            parsed = _parse_json_object(text)
        except VisionProviderError as exc:
            raise VisionProviderError(
                f"Gemini returned non-JSON content: {text[:300]}"
            ) from exc
        usage = data.get("usageMetadata", {})
        prompt_tokens = usage.get("promptTokenCount")
        completion_tokens = usage.get("candidatesTokenCount")
        latency_seconds = time.perf_counter() - started
        return VisionReviewResult(
            parsed=parsed,
            provider=self.name,
            model=model,
            raw_text=text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            attempts=[
                VisionAttempt(
                    provider=self.name,
                    model=model,
                    success=True,
                    latency_seconds=round(latency_seconds, 3),
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    image_count=len(image_paths),
                )
            ],
        )


@dataclass(slots=True)
class GroqVisionProvider:
    name: str
    model: str
    api_key_env: str = "GROQ_API_KEY"
    model_env: str = ""
    timeout_seconds: float = 25.0
    max_tokens: int = 1200
    image_detail: str = "auto"

    def configured_model(self) -> str:
        if self.model_env:
            return os.getenv(self.model_env, self.model)
        return self.model

    def review_json(
        self,
        prompt_text: str,
        image_paths: list[Path],
    ) -> VisionReviewResult:
        try:
            from groq import Groq
        except ImportError as exc:
            raise VisionProviderError(
                "Groq SDK is required for Groq vision providers. Run: pip install groq"
            ) from exc

        api_key = os.getenv(self.api_key_env)
        if not api_key:
            raise VisionProviderError(f"{self.api_key_env} is not set.")

        model = self.configured_model()
        client = Groq(api_key=api_key, timeout=self.timeout_seconds, max_retries=0)
        started = time.perf_counter()

        content_parts: list[dict[str, Any]] = [{"type": "text", "text": prompt_text}]
        for image_path in image_paths:
            normalized_path = normalize_image_for_api(image_path)
            image_id = image_id_from_path(image_path)
            content_parts.append(
                {
                    "type": "text",
                    "text": f"Image ID: {image_id}. Use this exact ID when this image supports the decision.",
                }
            )
            mime_type = guess_mime_type(normalized_path)
            b64 = base64.b64encode(normalized_path.read_bytes()).decode("ascii")
            content_parts.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime_type};base64,{b64}"},
                }
            )

        messages = [{"role": "user", "content": content_parts}]

        try:
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=0,
                max_completion_tokens=self.max_tokens,
                timeout=self.timeout_seconds,
            )
        except Exception as exc:  # noqa: BLE001
            raise _classify_vision_error(self.name, exc) from exc

        content = response.choices[0].message.content or "{}"
        cleaned_content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL)

        try:
            parsed = _parse_json_object(cleaned_content)
        except VisionProviderError as exc:
            raise VisionProviderError(
                f"Groq returned invalid JSON after cleaning: {cleaned_content[:300]}"
            ) from exc

        usage = getattr(response, "usage", None)
        prompt_tokens = getattr(usage, "prompt_tokens", None) if usage else None
        completion_tokens = getattr(usage, "completion_tokens", None) if usage else None
        latency_seconds = time.perf_counter() - started

        return VisionReviewResult(
            parsed=parsed,
            provider=self.name,
            model=model,
            raw_text=content,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            attempts=[
                VisionAttempt(
                    provider=self.name,
                    model=model,
                    success=True,
                    latency_seconds=round(latency_seconds, 3),
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    image_count=len(image_paths),
                )
            ],
        )


@dataclass(slots=True)
class SequentialVisionRouter:
    providers: list[VisionProvider]
    cooldown_seconds: float = 15.0
    max_cycles: int = 2
    max_transient_retries: int = 1
    retry_backoff_seconds: float = 1.0
    last_attempts: list[VisionAttempt] = field(default_factory=list)

    def review(self, prompt_text: str, image_paths: list[Path]) -> VisionReviewResult:
        if not self.providers:
            raise VisionProviderError("No vision providers are configured.")

        self.last_attempts = []
        failures: list[str] = []
        for cycle in range(1, self.max_cycles + 1):
            for provider_index, provider in enumerate(self.providers):
                for retry_index in range(self.max_transient_retries + 1):
                    started = time.perf_counter()
                    try:
                        result = provider.review_json(prompt_text, image_paths)
                        self.last_attempts.extend(result.attempts)
                        result.attempts = list(self.last_attempts)
                        if provider_index > 0 or cycle > 1 or retry_index > 0:
                            result.fallback_used = True
                        return result
                    except VisionProviderError as exc:
                        latency_seconds = time.perf_counter() - started
                        failure = VisionAttempt(
                            provider=provider.name,
                            model=provider.configured_model(),
                            success=False,
                            error=str(exc),
                            error_type=type(exc).__name__,
                            latency_seconds=round(latency_seconds, 3),
                            image_count=len(image_paths),
                        )
                        self.last_attempts.append(failure)
                        failures.append(f"{provider.name}: {exc}")
                        if _is_transient_error(exc) and retry_index < self.max_transient_retries:
                            if self.retry_backoff_seconds > 0:
                                time.sleep(self.retry_backoff_seconds * (retry_index + 1))
                            continue
                        break

            if cycle < self.max_cycles and self.cooldown_seconds > 0:
                time.sleep(self.cooldown_seconds)

        raise VisionProviderError(
            "All configured vision providers failed after sequential failover: "
            + " | ".join(failures)
        )

    def last_attempts_as_dicts(self) -> list[dict[str, Any]]:
        return [asdict(attempt) for attempt in self.last_attempts]


def _looks_like_response_format_issue(exc: Exception) -> bool:
    message = str(exc).lower()
    return (
        "response_format" in message
        or "json_object" in message
        or "unsupported" in message
        or "not support" in message
    )


def _clean_json_content(content: str) -> str:
    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json|[a-zA-Z0-9_-]*)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    cleaned = re.sub(r",\s*([}\]])", r"\1", cleaned)
    return cleaned.strip()


def _parse_json_object(content: str) -> dict[str, Any]:
    cleaned = _clean_json_content(content)
    parsed: Any = None
    direct_parse_ok = False
    try:
        parsed = json.loads(cleaned)
        direct_parse_ok = True
    except json.JSONDecodeError:
        direct_parse_ok = False

    if direct_parse_ok and isinstance(parsed, dict):
        return parsed

    start = cleaned.find("{")
    if start == -1:
        raise VisionProviderError("Vision model response did not contain valid JSON.")

    brace_count = 0
    in_string = False
    escape = False
    end = -1
    for i in range(start, len(cleaned)):
        char = cleaned[i]
        if escape:
            escape = False
            continue
        if char == "\\":
            escape = True
            continue
        if char == '"':
            in_string = not in_string
            continue

        if not in_string:
            if char == "{":
                brace_count += 1
            elif char == "}":
                brace_count -= 1
                if brace_count == 0:
                    end = i
                    break

    if end == -1:
        end = cleaned.rfind("}")

    if start == -1 or end == -1 or end < start:
        raise VisionProviderError(
            "Vision model response did not contain a complete JSON object."
        )

    try:
        parsed = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as exc:
        raise VisionProviderError(
            f"Vision model response contained invalid JSON: {exc}"
        ) from exc

    if not isinstance(parsed, dict):
        raise VisionProviderError("Vision model response JSON was not an object.")
    return parsed


def _env_truthy(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


def make_sequential_vision_router(
    *,
    max_tokens: int = 1200,
    offline: bool | None = None,
) -> SequentialVisionRouter:
    order = [
        item.strip()
        for item in os.getenv(
            "ORCH_PROVIDER_ORDER", "github_models,gemini,openrouter"
        ).split(",")
        if item.strip()
    ]
    use_offline = offline if offline is not None else _env_truthy("ORCH_OFFLINE", "false")
    if use_offline or order in (["offline"], ["mock"]):
        return SequentialVisionRouter(
            providers=[OfflineVisionProvider()],
            cooldown_seconds=0.0,
            max_cycles=1,
            max_transient_retries=0,
            retry_backoff_seconds=0.0,
        )

    available: dict[str, VisionProvider] = {}
    image_detail = os.getenv("ORCH_IMAGE_DETAIL", "auto")

    if os.getenv("GROQ_API_KEY"):
        available["groq_qwen"] = GroqVisionProvider(
            name="groq_qwen",
            model="qwen/qwen3.6-27b",
            model_env="GROQ_QWEN_MODEL",
            max_tokens=max_tokens,
            image_detail=image_detail,
        )
        available["groq_llama"] = GroqVisionProvider(
            name="groq_llama",
            model="meta-llama/llama-4-scout-17b-16e-instruct",
            model_env="GROQ_MODEL",
            max_tokens=max_tokens,
            image_detail=image_detail,
        )

    if os.getenv("GITHUB_TOKEN"):
        available["github_models"] = OpenAICompatibleVisionProvider(
            name="github_models",
            api_key_env="GITHUB_TOKEN",
            model_env="GITHUB_MODEL",
            base_url="https://models.github.ai/inference",
            default_model="gpt-4o",
            max_tokens=max_tokens,
            image_detail=image_detail,
        )
    if os.getenv("GEMINI_API_KEY"):
        available["gemini"] = GeminiVisionProvider(
            max_tokens=max_tokens,
        )
    if os.getenv("OPENROUTER_API_KEY"):
        headers = {}
        if os.getenv("OPENROUTER_HTTP_REFERER"):
            headers["HTTP-Referer"] = os.getenv("OPENROUTER_HTTP_REFERER", "")
        if os.getenv("OPENROUTER_TITLE"):
            headers["X-Title"] = os.getenv("OPENROUTER_TITLE", "")
        available["openrouter"] = OpenAICompatibleVisionProvider(
            name="openrouter",
            api_key_env="OPENROUTER_API_KEY",
            model_env="OPENROUTER_MODEL",
            base_url="https://openrouter.ai/api/v1",
            default_model="openai/gpt-4o-mini",
            max_tokens=max_tokens,
            default_headers=headers or None,
            image_detail=image_detail,
        )

    providers = [available[name] for name in order if name in available]
    providers.extend(
        provider for name, provider in available.items() if name not in order
    )

    if not providers:
        providers.append(OfflineVisionProvider())

    return SequentialVisionRouter(
        providers=providers,
        cooldown_seconds=float(os.getenv("ORCH_VISION_COOLDOWN_SECONDS", "15")),
        max_cycles=int(os.getenv("ORCH_VISION_MAX_CYCLES", "2")),
        max_transient_retries=int(os.getenv("ORCH_VISION_MAX_RETRIES", "1")),
        retry_backoff_seconds=float(os.getenv("ORCH_VISION_RETRY_BACKOFF_SECONDS", "1")),
    )
