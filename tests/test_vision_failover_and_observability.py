from __future__ import annotations

import io
import json
import os
import unittest
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from claim_orchestrator.observability import AuditTrail, StructuredLogger
from claim_orchestrator.vision_failover import (
    OfflineVisionProvider,
    ProviderTimeoutError,
    ProviderUpstreamError,
    SequentialVisionRouter,
    VisionAttempt,
    VisionProviderError,
    VisionReviewResult,
    _parse_json_object,
    make_sequential_vision_router,
)


@dataclass
class _StubProvider:
    name: str
    outcomes: list[object]
    calls: int = 0

    def configured_model(self) -> str:
        return f"{self.name}-model"

    def review_json(
        self, prompt_text: str, image_paths: list[Path]
    ) -> VisionReviewResult:
        outcome = self.outcomes[min(self.calls, len(self.outcomes) - 1)]
        self.calls += 1
        if isinstance(outcome, Exception):
            raise outcome
        assert isinstance(outcome, dict)
        return VisionReviewResult(
            parsed=outcome,
            provider=self.name,
            model=self.configured_model(),
            raw_text=json.dumps(outcome),
            prompt_tokens=10,
            completion_tokens=10,
            attempts=[
                VisionAttempt(
                    provider=self.name,
                    model=self.configured_model(),
                    success=True,
                    image_count=len(image_paths),
                )
            ],
        )


class VisionFailoverAndObservabilityTests(unittest.TestCase):
    def test_offline_mode_router_returns_deterministic_provider(self) -> None:
        with patch.dict(os.environ, {"ORCH_OFFLINE": "true"}, clear=True):
            router = make_sequential_vision_router()
            self.assertEqual(len(router.providers), 1)
            self.assertIsInstance(router.providers[0], OfflineVisionProvider)

    def test_groq_model_env_override_is_respected(self) -> None:
        with patch.dict(
            os.environ,
            {
                "ORCH_OFFLINE": "false",
                "GROQ_API_KEY": "dummy",
                "GROQ_MODEL": "custom-llama",
                "GROQ_QWEN_MODEL": "custom-qwen",
                "ORCH_PROVIDER_ORDER": "groq_llama,groq_qwen",
            },
            clear=True,
        ):
            router = make_sequential_vision_router()
            self.assertEqual(router.providers[0].configured_model(), "custom-llama")
            self.assertEqual(router.providers[1].configured_model(), "custom-qwen")

    def test_failover_retries_transient_timeout_then_falls_back_on_503(self) -> None:
        primary = _StubProvider(
            name="primary",
            outcomes=[
                ProviderTimeoutError("primary timed out"),
                ProviderUpstreamError("503 service unavailable"),
            ],
        )
        secondary = _StubProvider(
            name="secondary",
            outcomes=[{"claim_status": "supported", "valid_image": True}],
        )
        router = SequentialVisionRouter(
            providers=[primary, secondary],
            cooldown_seconds=0.0,
            max_cycles=1,
            max_transient_retries=1,
            retry_backoff_seconds=0.0,
        )
        result = router.review("prompt", [])
        self.assertEqual(primary.calls, 2)
        self.assertEqual(secondary.calls, 1)
        self.assertEqual(result.provider, "secondary")
        self.assertTrue(result.fallback_used)
        self.assertEqual(len(result.attempts), 3)
        self.assertEqual(result.attempts[0].error_type, "ProviderTimeoutError")
        self.assertEqual(result.attempts[1].error_type, "ProviderUpstreamError")

    def test_parse_json_object_handles_think_tags_fences_and_noise(self) -> None:
        raw = '```json\n{"claim_status": "supported", "severity": "low",}\n```'
        parsed = _parse_json_object(raw)
        self.assertEqual(parsed["claim_status"], "supported")

        noisy = 'Leading note {"claim_status": "contradicted", "note": "a } b"} trailing'
        parsed_noisy = _parse_json_object(noisy)
        self.assertEqual(parsed_noisy["claim_status"], "contradicted")
        self.assertEqual(parsed_noisy["note"], "a } b")

        with self.assertRaises(VisionProviderError):
            _parse_json_object("no json here")

    def test_audit_trail_is_append_only_and_redacts_secrets(self) -> None:
        with TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "audit_trail.jsonl"
            trail = AuditTrail(path)
            trail.record(
                trace_id="t1",
                row_key="u1",
                stage="intake",
                outcome="ok",
                detail="api_key=supersecret123",
            )
            trail.record(
                trace_id="t1",
                row_key="u1",
                stage="verify",
                outcome="passed",
                rule_triggered="contract_ok",
            )
            lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(lines), 2)
            self.assertNotIn("supersecret123", lines[0]["detail"])
            self.assertIn("[REDACTED]", lines[0]["detail"])

    def test_structured_logger_emits_redacted_json_line(self) -> None:
        stream = io.StringIO()
        logger = StructuredLogger(stream=stream, enabled=True)
        logger.emit(
            event="row_done",
            trace_id="abc123",
            stage="vision_review",
            row_key="u1",
            provider="offline",
            fallback_used=True,
            outcome="not_enough_information",
            latency_ms=12.345,
            detail="token=mysecrettoken",
        )
        payload = json.loads(stream.getvalue().strip())
        self.assertEqual(payload["trace_id"], "abc123")
        self.assertEqual(payload["latency_ms"], 12.35)
        self.assertNotIn("mysecrettoken", payload["detail"])
        self.assertIn("[REDACTED]", payload["detail"])


if __name__ == "__main__":
    unittest.main()

