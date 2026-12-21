from __future__ import annotations

import csv
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from claim_orchestrator.claim_review_config import load_claim_review_config
from claim_orchestrator.claim_review_pipeline import (
    run_claim_review,
    verify_claim_output,
)
from claim_orchestrator.utils import project_root
from claim_orchestrator.vision_failover import (
    ProviderTimeoutError,
    SequentialVisionRouter,
    VisionAttempt,
    VisionReviewResult,
)


class _FakeRouter:
    def __init__(self, responses: list[dict[str, object] | Exception]) -> None:
        self._responses = responses
        self._idx = 0
        self.calls = 0
        self.last_attempts: list[VisionAttempt] = []

    def review(self, prompt_text: str, image_paths: list[Path]) -> VisionReviewResult:
        item = self._responses[min(self._idx, len(self._responses) - 1)]
        self._idx += 1
        self.calls += 1
        if isinstance(item, Exception):
            self.last_attempts = [
                VisionAttempt(
                    provider="fake",
                    model="fake-v1",
                    success=False,
                    error=str(item),
                    error_type=type(item).__name__,
                    image_count=len(image_paths),
                )
            ]
            raise item
        return VisionReviewResult(
            parsed=item,
            provider="fake",
            model="fake-v1",
            raw_text=json.dumps(item),
            prompt_tokens=20,
            completion_tokens=15,
            fallback_used=False,
            attempts=[
                VisionAttempt(
                    provider="fake",
                    model="fake-v1",
                    success=True,
                    image_count=len(image_paths),
                )
            ],
        )

    def last_attempts_as_dicts(self) -> list[dict[str, object]]:
        return [
            {
                "provider": a.provider,
                "model": a.model,
                "success": a.success,
                "error": a.error,
                "error_type": a.error_type,
                "image_count": a.image_count,
            }
            for a in self.last_attempts
        ]


def _write_test_workspace(tmpdir: Path) -> tuple[Path, Path]:
    img_dir = tmpdir / "images" / "case_1"
    img_dir.mkdir(parents=True)
    img1 = img_dir / "img_1.jpg"
    img1.write_bytes(b"\xff\xd8\xff\xe0" + b"jpeg-bytes-1")

    claims_csv = tmpdir / "claims.csv"
    with claims_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["user_id", "image_paths", "user_claim", "claim_object"]
        )
        writer.writeheader()
        writer.writerow(
            {
                "user_id": "u_happy",
                "image_paths": "images/case_1/img_1.jpg",
                "user_claim": "Front bumper has a dent.",
                "claim_object": "car",
            }
        )
        writer.writerow(
            {
                "user_id": "u_contra",
                "image_paths": "images/case_1/img_1.jpg",
                "user_claim": "Screen is shattered.",
                "claim_object": "laptop",
            }
        )
        writer.writerow(
            {
                "user_id": "u_traversal",
                "image_paths": "../../etc/passwd",
                "user_claim": "Box is torn.",
                "claim_object": "package",
            }
        )
        writer.writerow(
            {
                "user_id": "u_timeout",
                "image_paths": "images/case_1/img_1.jpg",
                "user_claim": "Door has a scratch.",
                "claim_object": "car",
            }
        )

    history_csv = tmpdir / "user_history.csv"
    with history_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "user_id",
                "past_claim_count",
                "accept_claim",
                "manual_review_claim",
                "rejected_claim",
                "last_90_days_claim_count",
                "history_flags",
                "history_summary",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "user_id": "u_happy",
                "past_claim_count": "1",
                "accept_claim": "1",
                "manual_review_claim": "0",
                "rejected_claim": "0",
                "last_90_days_claim_count": "0",
                "history_flags": "none",
                "history_summary": "clean",
            }
        )

    req_csv = tmpdir / "evidence_requirements.csv"
    with req_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "requirement_id",
                "claim_object",
                "applies_to",
                "minimum_image_evidence",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "requirement_id": "R1",
                "claim_object": "car",
                "applies_to": "dent or scratch",
                "minimum_image_evidence": "Clear photo of the damaged area.",
            }
        )

    output_csv = tmpdir / "output.csv"
    base_contract = (project_root() / "challenge" / "current" / "contract.toml").read_text(
        encoding="utf-8"
    )
    contract_text = (
        base_contract.replace(
            'input_csv = "challenge/current/dataset/claims.csv"',
            f'input_csv = "{claims_csv}"',
        )
        .replace(
            'expected_csv = "challenge/current/dataset/sample_claims.csv"',
            'expected_csv = ""',
        )
        .replace(
            'output_csv = "artifacts/runs/latest/output.csv"',
            f'output_csv = "{output_csv}"',
        )
        .replace(
            'user_history_csv = "challenge/current/dataset/user_history.csv"',
            f'user_history_csv = "{history_csv}"',
        )
        .replace(
            'evidence_requirements_csv = "challenge/current/dataset/evidence_requirements.csv"',
            f'evidence_requirements_csv = "{req_csv}"',
        )
        .replace(
            'images_base_dir = "challenge/current"',
            f'images_base_dir = "{tmpdir}"',
        )
    )
    contract_path = tmpdir / "contract.toml"
    contract_path.write_text(contract_text, encoding="utf-8")
    return contract_path, output_csv


class ClaimReviewIntegrationTests(unittest.TestCase):
    def test_end_to_end_happy_contra_traversal_timeout_and_resume(self) -> None:
        root = project_root()
        with TemporaryDirectory() as tmp:
            tmpdir = Path(tmp)
            contract_path, output_csv = _write_test_workspace(tmpdir)
            router = _FakeRouter(
                [
                    {
                        "evidence_standard_met": True,
                        "evidence_standard_met_reason": "Clear bumper dent visible.",
                        "risk_flags": ["none"],
                        "issue_type": "dent",
                        "object_part": "front_bumper",
                        "claim_status": "supported",
                        "claim_status_justification": "img_1 shows a dent on front bumper.",
                        "supporting_image_ids": ["img_1"],
                        "valid_image": True,
                        "severity": "medium",
                    },
                    {
                        "evidence_standard_met": True,
                        "evidence_standard_met_reason": "Screen is clearly visible with no cracks.",
                        "risk_flags": ["claim_mismatch"],
                        "issue_type": "none",
                        "object_part": "screen",
                        "claim_status": "contradicted",
                        "claim_status_justification": "img_1 shows an intact screen.",
                        "supporting_image_ids": ["img_1"],
                        "valid_image": True,
                        "severity": "none",
                    },
                    ProviderTimeoutError("simulated upstream timeout"),
                ]
            )
            summary = run_claim_review(contract_path, offline=True, router=router)
            run_dir = root / summary.run_dir
            try:
                with output_csv.open(encoding="utf-8", newline="") as handle:
                    rows = list(csv.DictReader(handle))
                self.assertEqual(len(rows), 4)
                self.assertEqual(rows[0]["claim_status"], "supported")
                self.assertEqual(rows[1]["claim_status"], "contradicted")
                # Traversal row must be blocked and escalated safely without calling router.
                self.assertEqual(rows[2]["claim_status"], "not_enough_information")
                self.assertEqual(rows[2]["valid_image"], "false")
                self.assertIn("manual_review_required", rows[2]["risk_flags"])
                # Timeout row must fall back conservatively.
                self.assertEqual(rows[3]["claim_status"], "not_enough_information")
                self.assertEqual(rows[3]["valid_image"], "false")
                self.assertEqual(router.calls, 3)

                audit_path = run_dir / "audit_trail.jsonl"
                self.assertTrue(audit_path.exists())
                entries = [
                    json.loads(line)
                    for line in audit_path.read_text(encoding="utf-8").splitlines()
                ]
                self.assertGreaterEqual(len(entries), 12)
                self.assertTrue(
                    any(e["stage"] == "intake_validate" and e["outcome"] == "blocked_paths" for e in entries)
                )
                self.assertTrue(
                    any(e["stage"] == "vision_review" and e["outcome"] == "provider_failover_exhausted" for e in entries)
                )

                # Idempotent resume: re-running with completed output.csv makes 0 new router calls.
                calls_before = router.calls
                resumed = run_claim_review(contract_path, offline=True, router=router)
                resumed_dir = root / resumed.run_dir
                try:
                    self.assertEqual(router.calls, calls_before)
                    self.assertEqual(resumed.rows_processed, 4)
                finally:
                    shutil.rmtree(resumed_dir, ignore_errors=True)
            finally:
                shutil.rmtree(run_dir, ignore_errors=True)

    def test_verify_claim_output_catches_invalid_ids_and_enums(self) -> None:
        config = load_claim_review_config(
            project_root() / "challenge" / "current" / "contract.toml",
            base=project_root(),
        )
        verified, violations = verify_claim_output(
            {
                "claim_object": "laptop",
                "issue_type": "broken_screen",
                "object_part": "screen",
                "claim_status": "not_enough_information",
                "severity": "high",
                "supporting_image_ids": "img_1;hallucinated_id",
                "valid_image": "true",
                "evidence_standard_met": "false",
                "risk_flags": "none",
            },
            config=config,
            available_image_ids=["img_1"],
            blocked_paths=["../evil.jpg"],
        )
        self.assertEqual(verified["supporting_image_ids"], "img_1")
        self.assertEqual(verified["issue_type"], "unknown")
        self.assertEqual(verified["severity"], "unknown")
        self.assertIn("manual_review_required", verified["risk_flags"])
        self.assertGreaterEqual(len(violations), 3)

    def test_cli_offline_smoke_help(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-m", "claim_orchestrator", "run-claims", "--help"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("--offline", proc.stdout)
        self.assertIn("--structured-logs", proc.stdout)


if __name__ == "__main__":
    unittest.main()
