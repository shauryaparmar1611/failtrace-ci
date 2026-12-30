import unittest
from unittest.mock import Mock

from ci_triage.agent import investigate
from ci_triage.drivers import ScriptedDriver
from ci_triage.github import GitHubClient, GitHubError, GitHubTools, log_excerpt, parse_run_url


URL = "https://github.com/example/repo/actions/runs/42"
PREFIX = "/repos/example/repo/actions"
JOB = {
    "id": 102, "name": "test [windows]",
    "steps": [
        {"number": 1, "name": "Install", "conclusion": "success"},
        {"number": 7, "name": "Import app", "conclusion": "failure"},
    ],
}


def metadata(conclusion="failure"):
    return {"name": "CI", "run_attempt": 2, "status": "completed", "conclusion": conclusion}


class GitHubTests(unittest.TestCase):
    def test_run_urls_are_limited_to_github_actions(self):
        self.assertEqual(parse_run_url(URL + "/attempts/2?check_suite_focus=true"), ("example", "repo", 42, 2))
        for url in (
            URL.replace("https", "http"),
            URL.replace("github.com", "github.com.evil.invalid"),
            URL.replace("github.com", "github.com@evil.invalid"),
            URL.replace("example/repo", "example/.."),
            URL + "/jobs/102",
        ):
            with self.subTest(url=url), self.assertRaises(GitHubError):
                parse_run_url(url)

    def test_latest_attempt_is_pinned_across_paginated_jobs(self):
        client = Mock(spec=GitHubClient)
        client.json.side_effect = [
            metadata(),
            {"jobs": [{"id": 101, "name": "other", "steps": []}], "total_count": 2},
            {"jobs": [JOB], "total_count": 2},
        ]
        client.log.return_value = "Run python -c import\nModuleNotFoundError: No module named 'httpx'\n"
        toolbox = GitHubTools(URL, client)
        result = investigate(toolbox, ScriptedDriver())
        self.assertEqual(result.status, "diagnosed")
        self.assertEqual(result.failed_step["id"], "102-7")
        self.assertEqual(result.evidence[0]["source"], "log:102-7")
        self.assertEqual(result.evidence[0]["line"], 2)
        self.assertEqual(
            [item.args[0] for item in client.json.call_args_list],
            [f"{PREFIX}/runs/42", f"{PREFIX}/runs/42/attempts/2/jobs?per_page=100&page=1",
             f"{PREFIX}/runs/42/attempts/2/jobs?per_page=100&page=2"],
        )
        client.log.assert_called_once_with(f"{PREFIX}/jobs/102/steps/7/logs")
        with self.assertRaises(ValueError):
            toolbox.call("read_project_file", {"path": "requirements.txt"})

    def test_missing_step_log_falls_back_to_job_evidence_and_abstains(self):
        client = Mock(spec=GitHubClient)
        client.json.side_effect = [metadata(), {"jobs": [JOB], "total_count": 1}]
        client.log.side_effect = [GitHubError("HTTP 410 (expired)."), "Error: job-wide message"]
        result = investigate(GitHubTools(URL + "/attempts/2", client), ScriptedDriver())
        self.assertEqual(client.json.call_args_list[0].args[0], f"{PREFIX}/runs/42/attempts/2")
        self.assertEqual(client.log.call_args.args[0], f"{PREFIX}/jobs/102/logs")
        self.assertEqual(result.status, "uncertain")
        self.assertIn("expired", result.diagnosis)
        self.assertIn("entire job", result.diagnosis)
        self.assertEqual(result.evidence[0]["source"], "job-log:102")

    def test_unavailable_step_and_job_logs_have_an_explicit_reason(self):
        client = Mock(spec=GitHubClient)
        client.json.side_effect = [metadata(), {"jobs": [JOB], "total_count": 1}]
        client.log.side_effect = GitHubError("HTTP 404 (unavailable or expired).")
        result = investigate(GitHubTools(URL, client), ScriptedDriver())
        self.assertEqual(result.status, "uncertain")
        self.assertFalse(result.evidence)
        self.assertIn("job log is also unavailable", result.diagnosis)

    def test_successful_run_does_not_request_logs(self):
        client = Mock(spec=GitHubClient)
        client.json.return_value = metadata("success")
        result = investigate(GitHubTools(URL, client), ScriptedDriver())
        self.assertEqual(result.status, "uncertain")
        self.assertIn("concluded with success", result.diagnosis)
        self.assertEqual(len(result.trace), 1)
        client.log.assert_not_called()

    def test_download_redirect_never_receives_the_github_token(self):
        client = GitHubClient("test-token")
        signed = "https://example.actions.githubusercontent.com/data?signature=test"
        client.get = Mock(side_effect=[(None, signed), (b"log contents", None)])
        self.assertEqual(client.log("/logs"), "log contents")
        first, second = client.get.call_args_list
        self.assertIn("Authorization", first.args[1])
        self.assertEqual(second.args[0], signed)
        self.assertNotIn("Authorization", second.args[1])
        client.get = Mock(return_value=(None, "https://example.invalid/logs"))
        with self.assertRaises(GitHubError):
            client.log("/logs")
        self.assertEqual(client.get.call_count, 1)

    def test_bounded_logs_preserve_source_line_numbers(self):
        data = "\n".join([str(index) for index in range(1, 41)] + ["\x1b[31mError\x1b[0m " + "x" * 300])
        excerpt = log_excerpt(data)
        self.assertTrue(excerpt["excerpted"])
        self.assertEqual(len(excerpt["lines"]), 30)
        self.assertEqual(excerpt["lines"][12], "12")
        self.assertTrue(excerpt["lines"][41].startswith("Error "))
        self.assertEqual(len(excerpt["lines"][41]), 240)
