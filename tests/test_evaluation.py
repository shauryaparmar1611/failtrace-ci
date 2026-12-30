import json
import unittest

from ci_triage.agent import Investigation
from ci_triage.evaluate import LABELS, score_case
from ci_triage.tools import FIXTURES, FixtureTools


class EvaluationTests(unittest.TestCase):
    def test_every_fixture_has_a_unique_label_with_valid_evidence_anchors(self):
        labels = json.loads(LABELS.read_text(encoding="utf-8"))
        fixture_names = {path.name for path in FIXTURES.iterdir() if path.is_dir()}
        self.assertCountEqual([label["fixture"] for label in labels], fixture_names)
        for label in labels:
            with self.subTest(fixture=label["fixture"]):
                toolbox = FixtureTools(FIXTURES / label["fixture"])
                self.assertIn(label["step"], toolbox.failed)
                self.assertTrue(label["evidence"])
                for source, line in label["evidence"]:
                    kind, name = source.split(":", 1)
                    tool = toolbox.read_step_log if kind == "log" else toolbox.read_project_file
                    self.assertTrue(tool(name)["lines"][line].strip())

    def test_a_real_but_irrelevant_line_does_not_count_as_correct_evidence(self):
        toolbox = FixtureTools(FIXTURES / "lint-failure")
        labels = json.loads(LABELS.read_text(encoding="utf-8"))
        label = next(label for label in labels if label["fixture"] == "lint-failure")
        result = Investigation(
            failed_step=toolbox.failed["ruff"], status="diagnosed",
            diagnosis="Ruff found unused json in src/report.py.",
            evidence=[{"source": "log:ruff", "line": 4, "excerpt": "Error: Process completed with exit code 1."}],
        )
        score = score_case(label, result, toolbox)
        self.assertEqual(score["correct_diagnosis"], 1)
        self.assertEqual(score["citations"], 1)
        self.assertEqual(score["correct_citations"], 0)

    def test_driver_error_does_not_count_as_correct_uncertainty(self):
        toolbox = FixtureTools(FIXTURES / "incomplete-log")
        labels = json.loads(LABELS.read_text(encoding="utf-8"))
        label = next(label for label in labels if label["fixture"] == "incomplete-log")
        result = Investigation(failed_step=toolbox.failed["package"], error=True)
        score = score_case(label, result, toolbox)
        self.assertEqual(score["predicted_uncertain"], 1)
        self.assertEqual(score["correct_uncertain"], 0)
        self.assertEqual(score["errors"], 1)
