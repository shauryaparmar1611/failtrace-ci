import json
import unittest
from unittest.mock import patch

from ci_triage.agent import MAX_TOOL_CALLS, investigate
from ci_triage.drivers import (
    OllamaDriver, ScriptedDriver, call_tool, decision_schema, model_observation, resolve_model_citations,
)
from ci_triage.tools import FIXTURES, FixtureTools


class SequenceDriver:
    def __init__(self, *decisions):
        self.decisions = iter(decisions)

    def decide(self, history):
        return next(self.decisions)


class TriageTests(unittest.TestCase):
    def test_all_scripted_fixtures(self):
        cases = {
            "missing-dependency": ("diagnosed", "import-check", "httpx", 3),
            "failing-test": ("diagnosed", "unit-tests", "Anonymous", 2),
            "lint-failure": ("diagnosed", "ruff", "F401", 2),
            "incomplete-log": ("uncertain", "package", "incomplete", 2),
            "missing-artifact": ("diagnosed", "download-dist", "dist", 2),
        }
        for fixture, (status, step_id, diagnosis_word, call_count) in cases.items():
            with self.subTest(fixture=fixture):
                toolbox = FixtureTools(FIXTURES / fixture)
                result = investigate(toolbox, ScriptedDriver())
                self.assertEqual(result.status, status)
                self.assertEqual(result.failed_step["id"], step_id)
                self.assertIn(diagnosis_word, result.diagnosis)
                self.assertEqual(len(result.trace), call_count)
                self.assertTrue(result.evidence)
                for cite in result.evidence:
                    kind, identifier = cite["source"].split(":", 1)
                    if kind == "log":
                        observed = toolbox.read_step_log(identifier)
                    else:
                        observed = toolbox.read_project_file(identifier)
                    self.assertEqual(cite["excerpt"], observed["lines"][cite["line"]])
                if status == "uncertain":
                    self.assertIn("first error", result.next_action)

    def test_scripted_artifact_diagnosis_requires_a_named_missing_artifact(self):
        for message, expected in (
            ("Artifact not found for name: Windows wheel x64", "diagnosed"),
            ("Artifact download timed out", "uncertain"),
        ):
            with self.subTest(message=message):
                toolbox = FixtureTools(FIXTURES / "missing-artifact")
                log = toolbox.read_step_log("download-dist")
                log["lines"][3] = f"Error: {message}"
                with patch.object(toolbox, "read_step_log", return_value=log):
                    result = investigate(toolbox, ScriptedDriver())
                self.assertEqual(result.status, expected)
                if expected == "diagnosed":
                    self.assertIn("Windows wheel x64", result.diagnosis)
                    self.assertIn("upload result", result.next_action)
                    self.assertEqual(result.evidence[0]["line"], 3)

    def test_rejects_unknown_tools_and_unsafe_arguments(self):
        toolbox = FixtureTools(FIXTURES / "missing-dependency")
        proposals = [
            ("shell", {"command": "echo fixture"}),
            ("list_failed_steps", []),
            ("list_failed_steps", {"extra": "argument"}),
            ("read_step_log", {"step_id": 3}),
            ("read_step_log", {"step_id": "checkout"}),
            ("read_step_log", {"step_id": "../run.json"}),
            ("read_project_file", {"path": "../run.json"}),
            ("read_project_file", {"path": "project/requirements.txt"}),
            ("read_project_file", {"path": "C:/Windows/win.ini"}),
        ]
        for name, arguments in proposals:
            with self.subTest(name=name, arguments=arguments):
                with self.assertRaises(ValueError):
                    toolbox.call(name, arguments)

    def test_citation_must_reference_an_inspected_line_and_match_its_text(self):
        proposals = [
            ("log:import-check", 99, "httpx"),
            ("log:import-check", 5, "ModuleNotFoundError: No module named 'requests'"),
            ("file:requirements.txt", 2, "pytest==8.3.4"),
            ("log:import-check", True, "Run python"),
        ]
        for source, line, excerpt in proposals:
            with self.subTest(source=source, line=line, excerpt=excerpt):
                toolbox = FixtureTools(FIXTURES / "missing-dependency")
                driver = SequenceDriver(
                    call_tool("list_failed_steps"),
                    call_tool("read_step_log", step_id="import-check"),
                    {
                        "kind": "finish", "step_id": "import-check", "status": "diagnosed",
                        "diagnosis": "Missing dependency.", "next_action": "Check dependencies.",
                        "evidence": [{"source": source, "line": line, "excerpt": excerpt}],
                    },
                )
                result = investigate(toolbox, driver)
                self.assertEqual(result.status, "uncertain")
                self.assertEqual(result.evidence, [])
                self.assertIn("could not be verified", result.diagnosis)

    def test_incomplete_log_overrides_driver_diagnosis(self):
        toolbox = FixtureTools(FIXTURES / "incomplete-log")
        driver = SequenceDriver(
            call_tool("list_failed_steps"),
            call_tool("read_step_log", step_id="package"),
            {
                "kind": "finish", "step_id": "package", "status": "diagnosed",
                "diagnosis": "The virtual environment is broken.", "next_action": "Recreate it.",
                "evidence": [{"source": "log:package", "line": 2, "excerpt": "Creating isolated environment"}],
            },
        )
        result = investigate(toolbox, driver)
        self.assertEqual(result.status, "uncertain")
        self.assertIn("incomplete", result.diagnosis)
        self.assertEqual(len(result.evidence), 1)

    def test_aggregate_summary_needs_outcome_metadata_to_attribute_a_failure(self):
        for metadata, expected in (
            ("Worker exit codes unavailable.", "uncertain"),
            ("Worker alpha exited with status 1, and beta exited with status 0.", "diagnosed"),
        ):
            with self.subTest(metadata=metadata):
                toolbox = FixtureTools(FIXTURES / "generic-exit")
                source = "log:run-bootstrap"
                log = {
                    "source": source, "step_id": "run-bootstrap", "complete": True,
                    "lines": {
                        1: "Collecting saved output from workers",
                        2: "alpha: ModuleNotFoundError: No module named 'httpx'",
                        3: metadata,
                    },
                }
                driver = SequenceDriver(
                    call_tool("list_failed_steps"),
                    call_tool("read_step_log", step_id="run-bootstrap"),
                    {
                        "kind": "finish", "step_id": "run-bootstrap", "status": "diagnosed",
                        "diagnosis": "httpx is missing.", "next_action": "Install httpx.",
                        "evidence": [{"source": source, "line": 2, "excerpt": "No module named 'httpx'"}],
                    },
                )
                with patch.object(toolbox, "read_step_log", return_value=log):
                    result = investigate(toolbox, driver)
                self.assertEqual(result.status, expected)
                self.assertFalse(result.error)
                if expected == "uncertain":
                    self.assertIn("completion status", result.diagnosis)
                    self.assertIn("individual job or shard logs", result.next_action)
                    self.assertEqual([item["line"] for item in result.evidence], [1, 3])

    def test_diagnosis_requires_a_citation_from_the_failed_step_log(self):
        toolbox = FixtureTools(FIXTURES / "missing-dependency")
        driver = SequenceDriver(
            call_tool("list_failed_steps"),
            call_tool("read_step_log", step_id="import-check"),
            call_tool("read_project_file", path="requirements.txt"),
            {
                "kind": "finish", "step_id": "import-check", "status": "diagnosed",
                "diagnosis": "Missing dependency.", "next_action": "Check dependencies.",
                "evidence": [{"source": "file:requirements.txt", "line": 2, "excerpt": "pytest==8.3.4"}],
            },
        )
        result = investigate(toolbox, driver)
        self.assertEqual(result.status, "uncertain")
        self.assertIn("no verified citation from the selected failed step log", result.diagnosis)

    def test_five_requests_exhaust_budget_even_when_some_are_invalid(self):
        toolbox = FixtureTools(FIXTURES / "failing-test")
        driver = SequenceDriver(
            call_tool("list_failed_steps"),
            call_tool("read_step_log", step_id="unit-tests"),
            call_tool("list_failed_steps"),
            call_tool("shell", command="echo fixture"),
            call_tool("read_step_log", step_id="unit-tests"),
            call_tool("list_failed_steps"),
        )
        with patch.object(toolbox, "call", wraps=toolbox.call) as execute:
            result = investigate(toolbox, driver)
        self.assertEqual(execute.call_count, MAX_TOOL_CALLS)
        self.assertEqual(len(result.trace), MAX_TOOL_CALLS)
        self.assertEqual(result.trace[3]["result"], "Unknown tool.")
        self.assertEqual(result.status, "uncertain")
        self.assertIn("5-tool-call limit", result.diagnosis)

    def test_ollama_can_finish_or_inspect_an_unread_allowed_file_after_the_log(self):
        toolbox = FixtureTools(FIXTURES / "missing-dependency")
        history = [
            {"result": toolbox.list_failed_steps()},
            {"result": toolbox.read_step_log("import-check")},
        ]
        report, file_call = decision_schema(history)["anyOf"]
        self.assertEqual(report["properties"]["kind"]["const"], "finish")
        self.assertEqual(file_call["properties"]["name"]["const"], "read_project_file")
        self.assertEqual(file_call["properties"]["arguments"]["properties"]["path"]["enum"], ["requirements.txt"])
        history.append({"result": toolbox.read_project_file("requirements.txt")})
        final = decision_schema(history)["properties"]
        self.assertEqual(final["kind"]["const"], "finish")
        self.assertEqual(final["step_id"]["enum"], ["import-check"])
        self.assertEqual(
            final["evidence"]["items"]["properties"]["source"]["enum"],
            ["file:requirements.txt", "log:import-check"],
        )

    def test_ollama_gets_a_report_turn_before_exhausting_the_budget(self):
        toolbox = FixtureTools(FIXTURES / "missing-dependency")
        summary = toolbox.list_failed_steps()
        summary["failed_steps"].append({"id": "another-failed-step"})
        history = [
            {"result": summary},
            {"result": toolbox.read_step_log("import-check")},
            {"result": {"error": "Rejected an invalid request."}},
            {"result": {"error": "Rejected another invalid request."}},
        ]
        schema = decision_schema(history)
        self.assertEqual(schema["properties"]["kind"]["const"], "finish")
        self.assertEqual(schema["properties"]["step_id"]["enum"], ["import-check"])

    def test_model_excerpt_keeps_exact_error_line_and_original_number(self):
        lines = dict.fromkeys(range(100, 130), "ordinary output")
        lines[107] = "NameError: name 'demo' is not defined"
        observation = {"source": "log:1", "lines": lines, "complete": True, "excerpted": True}
        model_view = model_observation(observation)
        self.assertEqual(model_view["lines"][107], lines[107])
        self.assertEqual(len(model_view["lines"]), 5)
        self.assertEqual(len(observation["lines"]), 30)

    def test_model_citations_resolve_only_to_lines_visible_to_the_model(self):
        lines = dict.fromkeys(range(100, 130), "ordinary output")
        lines[107] = "npm error Missing: vite@6.1.0 from lock file"
        observation = model_observation({"source": "log:npm", "lines": lines, "excerpted": True})
        decision = {
            "kind": "finish",
            "evidence": [
                {"source": "log:npm", "line": 107},
                {"source": "log:npm", "line": 108},
                {"source": "log:other", "line": 107},
            ],
        }
        report = resolve_model_citations(decision, [observation])
        self.assertEqual(report["evidence"][0]["excerpt"], lines[107])
        self.assertEqual(report["evidence"][1]["excerpt"], "")
        self.assertEqual(report["evidence"][2]["excerpt"], "")

    @patch("ci_triage.drivers.http.client.HTTPConnection")
    def test_ollama_protocol_uses_the_configured_model_and_prior_observation(self, connect):
        connection = connect.return_value
        response = connection.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({
            "message": {"content": json.dumps(call_tool("read_step_log", step_id="unit-tests"))},
        }).encode()
        prior = [{"request": call_tool("list_failed_steps"), "result": {"failed_steps": [{"id": "unit-tests"}]}}]
        self.assertEqual(OllamaDriver("local-model").decide(prior), call_tool("read_step_log", step_id="unit-tests"))
        connect.assert_called_once_with("127.0.0.1", 11434, timeout=120)
        request = connection.request.call_args
        self.assertEqual(request.args, ("POST", "/api/chat"))
        body = json.loads(request.kwargs["body"])
        self.assertEqual(body["model"], "local-model")
        self.assertIn('"id":"unit-tests"', body["messages"][-1]["content"])
        connection.close.assert_called_once()

    @patch("ci_triage.drivers.http.client.HTTPConnection")
    def test_unreachable_ollama_reports_uncertainty(self, connect):
        connect.return_value.request.side_effect = ConnectionRefusedError("refused")
        result = investigate(FixtureTools(FIXTURES / "failing-test"), OllamaDriver("local-model"))
        self.assertEqual(result.status, "uncertain")
        self.assertTrue(result.error)
        self.assertIn("Could not reach Ollama", result.diagnosis)
        self.assertEqual(result.trace, [])


if __name__ == "__main__":
    unittest.main()
