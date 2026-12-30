"""Fetch GitHub.com Actions metadata and failed-step logs using GET requests."""

import json
import re
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .tools import ReadOnlyTools


API = "https://api.github.com"
API_VERSION = "2026-03-10"
MAX_RESPONSE = 4 * 1024 * 1024
MAX_LOG_LINES = 30
MAX_LINE_CHARS = 240
RUN_PATH = re.compile(
    r"/([A-Za-z0-9-]+)/([A-Za-z0-9_.-]+)/actions/runs/([1-9][0-9]{0,19})"
    r"(?:/attempts/([1-9][0-9]{0,9}))?/?"
)
ANSI_ESCAPE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


class GitHubError(ValueError):
    """A GitHub input or read failed."""


def parse_run_url(value):
    try:
        url = urlsplit(value)
    except ValueError:
        raise GitHubError("The GitHub Actions run URL is malformed.") from None
    match = RUN_PATH.fullmatch(url.path)
    if url.scheme != "https" or url.netloc.lower() != "github.com" or not match:
        raise GitHubError("Enter an HTTPS GitHub.com Actions run URL ending in /actions/runs/RUN_ID.")
    owner, repo, run_id, attempt = match.groups()
    if repo in {".", ".."}:
        raise GitHubError("The run URL contains an invalid repository name.")
    return owner, repo, int(run_id), int(attempt) if attempt else None


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class GitHubClient:
    def __init__(self, token=None):
        self.headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "github-ci-triage-agent",
            "X-GitHub-Api-Version": API_VERSION,
        }
        if token:
            self.headers["Authorization"] = f"Bearer {token}"
        self.opener = build_opener(NoRedirect())

    def get(self, url, headers, allow_log_redirect=False):
        try:
            with self.opener.open(Request(url, headers=headers, method="GET"), timeout=20) as response:
                data = response.read(MAX_RESPONSE + 1)
                if len(data) > MAX_RESPONSE:
                    raise GitHubError("GitHub response exceeded the 4 MiB download limit.")
                return data, None
        except HTTPError as error:
            with error:
                if allow_log_redirect and error.code == 302:
                    location = error.headers.get("Location")
                    if not location:
                        raise GitHubError("GitHub did not provide a log download URL.") from None
                    return None, location
                if error.code in (404, 410):
                    detail = "unavailable, expired, or inaccessible" if allow_log_redirect else "unavailable or inaccessible"
                elif error.code in (401, 403):
                    detail = "access denied or rate limited"
                    if url.startswith(API + "/") and "Authorization" not in headers:
                        detail = "access denied or rate limited; try a token with Actions read access"
                elif error.code == 429:
                    detail = "rate limited"
                else:
                    detail = "request failed"
                raise GitHubError(f"GitHub returned HTTP {error.code} ({detail}).") from None
        except (URLError, OSError, HTTPException):
            raise GitHubError("Could not connect to GitHub or the log download host.") from None

    def json(self, path):
        data, _ = self.get(API + path, self.headers)
        try:
            return json.loads(data)
        except (ValueError, TypeError):
            raise GitHubError("GitHub did not return readable run metadata.") from None

    def log(self, path):
        data, location = self.get(API + path, self.headers, allow_log_redirect=True)
        if location:
            url = urlsplit(location)
            host = url.hostname or ""
            if (
                url.scheme != "https" or url.netloc.lower() != host
                or not host.endswith((".githubusercontent.com", ".blob.core.windows.net"))
            ):
                raise GitHubError("GitHub returned an unsupported log download host.")
            # A signed download URL supplies its own authorization.
            data, _ = self.get(location, {"User-Agent": self.headers["User-Agent"]})
        return data.decode("utf-8-sig", errors="replace")


def log_excerpt(raw):
    lines = ANSI_ESCAPE.sub("", raw).split("\n")
    if lines[-1] == "":
        lines.pop()
    lines = [line.removesuffix("\r") for line in lines]
    start = max(len(lines) - MAX_LOG_LINES, 0)
    return {
        "lines": {index + 1: lines[index][:MAX_LINE_CHARS] for index in range(start, len(lines))},
        "excerpted": start > 0 or any(len(line) > MAX_LINE_CHARS for line in lines[start:]),
    }


class GitHubTools(ReadOnlyTools):
    def __init__(self, url, client):
        owner, repo, self.run_id, self.attempt = parse_run_url(url)
        self.repo = f"{owner}/{repo}"
        self.prefix = f"/repos/{self.repo}/actions"
        self.client = client
        self.run = {"run_id": self.run_id, "workflow": self.repo}
        self.failed = {}
        self.summary = None

    def list_failed_steps(self):
        if self.summary is not None:
            return self.summary
        run_path = f"{self.prefix}/runs/{self.run_id}"
        if self.attempt is not None:
            run_path += f"/attempts/{self.attempt}"
        run = self.client.json(run_path)
        if not isinstance(run, dict) or not {"run_attempt", "name", "status"} <= run.keys():
            raise GitHubError("GitHub returned incomplete workflow run metadata.")
        attempt = run["run_attempt"]
        if type(attempt) is not int or attempt < 1:
            raise GitHubError("GitHub did not identify a valid workflow attempt.")
        conclusion = run.get("conclusion")
        self.run.update(workflow=run["name"], attempt=attempt)
        problem = None
        if run["status"] != "completed":
            problem = "The selected workflow attempt is still running."
        elif conclusion not in {"failure", "timed_out", "startup_failure"}:
            problem = f"The selected workflow attempt concluded with {conclusion or 'unknown status'}."
        else:
            jobs_path = f"{self.prefix}/runs/{self.run_id}/attempts/{attempt}/jobs"
            page = 1
            seen_jobs = 0
            while True:
                payload = self.client.json(f"{jobs_path}?per_page=100&page={page}")
                if (
                    not isinstance(payload, dict)
                    or not isinstance(payload.get("jobs"), list)
                    or type(payload.get("total_count")) is not int
                ):
                    raise GitHubError("GitHub returned incomplete job metadata.")
                jobs = payload["jobs"]
                for job in jobs:
                    for step in job.get("steps") or []:
                        if step["conclusion"] not in {"failure", "timed_out"}:
                            continue
                        number = step["number"]
                        if type(number) is not int or number < 1 or type(job["id"]) is not int or job["id"] < 1:
                            raise GitHubError("GitHub returned an invalid job ID or step number.")
                        step_id = f"{job['id']}-{number}"
                        self.failed[step_id] = {
                            "id": step_id, "job_id": job["id"], "job": job["name"],
                            "name": step["name"], "number": number, "conclusion": step["conclusion"],
                        }
                seen_jobs += len(jobs)
                if not jobs or seen_jobs >= payload["total_count"]:
                    break
                page += 1
            if not self.failed:
                problem = "GitHub reported a run failure without an identifiable failed step."
        self.summary = {
            "run_id": self.run_id, "repo": self.repo, "workflow": run["name"], "attempt": attempt,
            "conclusion": conclusion, "failed_steps": list(self.failed.values()), "allowed_files": [],
        }
        if problem:
            self.summary["problem"] = problem
        return self.summary

    def read_step_log(self, step_id):
        if step_id not in self.failed:
            raise ValueError("The requested ID does not identify a failed step in this run.")
        step = self.failed[step_id]
        job_log_path = f"{self.prefix}/jobs/{step['job_id']}"
        result = {"source": f"log:{step_id}", "step_id": step_id, "complete": False, "lines": {}}
        try:
            raw = self.client.log(f"{job_log_path}/steps/{step['number']}/logs")
            if not raw.strip():
                raise GitHubError("GitHub returned an empty step log.")
        except GitHubError as step_error:
            result["problem"] = f"The failed-step log is unavailable. {step_error}"
            try:
                raw = self.client.log(f"{job_log_path}/logs")
                if not raw.strip():
                    raise GitHubError("GitHub returned an empty job log.")
            except GitHubError as job_error:
                result["problem"] += f" The job log is also unavailable. {job_error}"
            else:
                result.update(log_excerpt(raw), source=f"job-log:{step['job_id']}")
                result["problem"] += " The available excerpt is from the entire job."
            return result
        result.update(log_excerpt(raw), complete=True)
        return result

    def read_project_file(self, path):
        raise ValueError("No project files are allowlisted for GitHub runs.")
