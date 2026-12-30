# Failtrace CI

[**Open the live Failtrace CI demo**](https://shauryaparmar1611.github.io/failtrace-ci/)

Give this local Python agent a failed GitHub Actions run or an offline example. It identifies a failed step, quotes the lines behind its diagnosis, and suggests a next action. When the available evidence stops short of an explanation, it reports uncertainty and says what to collect.

## Portfolio website

On Windows, double-click [Start.cmd](Start.cmd) in the repository root to open the website. It also opens directly from [docs/index.html](docs/index.html). Select a case, jump from a citation to the exact source line, and inspect the tool trace. The website runs offline. Its demo data comes from the scripted driver.

```powershell
.\Start.cmd
python -B -m ci_triage.site_data --check
```

Run `python -B -m ci_triage.site_data` to refresh the demo after changing the fixtures or scripted driver. GitHub Pages publishes the website from the `docs/` folder on `main`.

## Quick start in PowerShell

Use Python 3.10 or newer and open PowerShell in the repository root. The offline commands use only the Python standard library and need no GitHub credentials, Ollama, or downloads.

```powershell
python -B -m venv --without-pip .venv
& .\.venv\Scripts\python.exe -B -m ci_triage --fixture missing-dependency
& .\.venv\Scripts\python.exe -B -m ci_triage --fixture incomplete-log
& .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
& .\.venv\Scripts\python.exe -B -m ci_triage.evaluate
```

The virtual environment keeps verification isolated. Calling its Python directly works without activating it or changing PowerShell execution policy.

## Actual demo output

**Missing dependency.** The [failed import log](fixtures/missing-dependency/import-check.log#L5) identifies the missing module. The [dependency manifest](fixtures/missing-dependency/project/requirements.txt#L2) shows what CI was configured to install.

```text
Run: 101 (Python CI)
Failed step: test / #3 Import application
Status: diagnosed
Diagnosis: The application import fails because httpx is missing from the CI environment.
Next action: Check the distribution for httpx and declare it in requirements.txt, then rerun the import check.
Evidence:
  log:import-check:5 | ModuleNotFoundError: No module named 'httpx'
  file:requirements.txt:2 | pytest==8.3.4
Tool trace:
  1. list_failed_steps {} -> run summary
  2. read_step_log {"step_id": "import-check"} -> log:import-check
  3. read_project_file {"path": "requirements.txt"} -> file:requirements.txt
```

**Incomplete log.** The [build log](fixtures/incomplete-log/package.log#L2) ends while the isolated environment is being created.

```text
Run: 104 (Python CI)
Failed step: build / #2 Build package
Status: uncertain
Diagnosis: The available failed-step log is incomplete.
Next action: Obtain the rest of the failed step log, including the first error or traceback.
Evidence:
  log:package:2 | * Creating isolated environment: venv+pip...
Tool trace:
  1. list_failed_steps {} -> run summary
  2. read_step_log {"step_id": "package"} -> log:package
```

## 60-second demo

Create the virtual environment before starting the timer. Open PowerShell in the repo and keep the README visible.

| Time | What to show |
| --- | --- |
| 0–10 sec | Run the two demo commands below. Introduce the failed-step report, its evidence, and the suggested action. |
| 10–30 sec | On run 101, point to the `ModuleNotFoundError` at line 5 and the manifest entry at line 2. Follow the three tool calls from the run summary to the log and manifest. |
| 30–50 sec | On run 104, show the last available line, the `uncertain` status, and the request for the missing error or traceback. |
| 50–60 sec | Point to the fixture results and show the command that reproduces them. |

```powershell
& .\.venv\Scripts\python.exe -B -m ci_triage --fixture missing-dependency
& .\.venv\Scripts\python.exe -B -m ci_triage --fixture incomplete-log
```

## How the agent chooses tools

1. `list_failed_steps` reads the run summary and returns failed step IDs and allowed file paths.
2. `read_step_log` reads a numbered log for a failed step. A clear error may provide enough evidence to report immediately.
3. `read_project_file` can supply configuration context when the file is on the allowlist. In the missing-dependency example, the manifest helps explain the next action.

The offline driver follows a small set of log patterns. In model mode, Ollama sees the prior tool results and returns one proposed tool call or a report through its structured chat API. Python checks each tool name and its arguments before execution. Rejected requests count toward the five-call cap. After four requests, the model gets a report turn if it has inspected a log. Reaching the cap returns `uncertain`. [Ollama chat API](https://docs.ollama.com/api/chat)

Tool results enter the model as data. The tools are read-only, and suggested commands and edits appear as text. Ollama selects the source and line number. Python quotes the selected line from the text shown to the model and verifies it against the inspected source.

When a log explicitly says it combines output from multiple jobs or shards and their completion status is unavailable, a proposed diagnosis becomes an uncertain report. The report cites both signals and asks for the individual logs and exit codes before assigning a cause.

## Evaluation

The evaluation runs the same nine labeled local fixtures for both drivers. Diagnosis scoring checks the failed step and expected concepts. Citation scoring checks exact text and relevance to the case. The evaluator counts investigation errors separately and excludes them from correct uncertainty. It reads the labels separately from the agent. [Fixture labels](evaluation/labels.json)

The model run used local Ollama 0.40.26 with `qwen3.5:2b` (model ID `0689d44085e0`). Both runs covered all nine fixtures.

| Metric | Scripted driver | Ollama `qwen3.5:2b` |
| --- | ---: | ---: |
| Expected diagnosis and step among diagnosable cases | 6/6 (100.0%) | 6/6 (100.0%) |
| Relevant, exact citations among emitted citations | 11/11 (100.0%) | 12/12 (100.0%) |
| Cases with at least one citation and all citations correct | 9/9 (100.0%) | 9/9 (100.0%) |
| Correct uncertainty among cases that require it | 3/3 (100.0%) | 3/3 (100.0%) |
| Correct uncertainty among all uncertain reports | 3/3 (100.0%) | 3/3 (100.0%) |
| Investigation errors | 0/9 (0.0%) | 0/9 (0.0%) |

| Fixture | Expected outcome | Scripted driver | Ollama `qwen3.5:2b` |
| --- | --- | --- | --- |
| Missing dependency | Diagnose | Match | Match |
| Failing unit test | Diagnose | Match | Match |
| Ruff failure | Diagnose | Match | Match |
| Incomplete log | Uncertain | Match | Match |
| npm lockfile mismatch | Diagnose | Match | Match |
| Python version mismatch | Diagnose | Match | Match |
| Generic exit code | Uncertain | Match | Match |
| Ambiguous matrix summary | Uncertain | Match | Match |
| Missing artifact | Diagnose | Match | Match |

Both drivers matched **9/9** expected outcomes in the latest complete rerun. On the ambiguous matrix case, the agent cites the combined shard output and the missing completion metadata, then asks for the individual logs and exit codes. [Aggregated output](fixtures/ambiguous-matrix-summary/matrix-summary.log#L2), [missing completion metadata](fixtures/ambiguous-matrix-summary/matrix-summary.log#L5)

The named-artifact rule raised the scripted driver's score from **8/9** to **9/9**. Its report identifies `dist` and asks the developer to check the producing job's upload result, artifact name, and run ID. In the npm case, copying the exact log line from Ollama's selected reference also resolved a citation-verification failure. [Artifact error](fixtures/missing-artifact/download-dist.log#L3), [npm error](fixtures/npm-lock-mismatch/npm-install.log#L3)

Manual review found problems even in some Ollama reports that matched the expected concepts:

- It correctly identified `httpx` as missing but also claimed that `demo_app` was absent. The traceback shows Python reached an import inside `demo_app.py`. The `pytest` version in the manifest gives no version requirement for `httpx`.
- It correctly identified the Python version mismatch but suggested relaxing the project's supported Python versions as an alternative. The evidence supports selecting Python 3.11 or newer in CI.
- The artifact download error establishes that the step could not find `dist`. It leaves the reason for that absence unresolved.

Run both evaluations from the repo. The Ollama command uses the locally installed model and prints each report and tool trace.

```powershell
& .\.venv\Scripts\python.exe -B -m ci_triage.evaluate
& .\.venv\Scripts\python.exe -B -m ci_triage.evaluate --driver ollama --model 'qwen3.5:2b' --verbose
```

The offline test run passed **24 tests** on Python 3.14.2.

## Use Ollama and GitHub Actions

Start the existing Ollama installation and use an installed model. The agent connects to `127.0.0.1:11434`. The model is selected by `--model`, then `OLLAMA_MODEL`, then the default `qwen3.5:2b`.

```powershell
ollama list
& .\.venv\Scripts\python.exe -B -m ci_triage --driver ollama --model 'qwen3.5:2b' --fixture missing-dependency
```

In the Ollama smoke test, the model quoted the missing `httpx` line and suggested declaring the dependency. It also claimed `demo_app` was absent, although the traceback shows Python reached the import inside that module.

To opt in to GitHub, use a GitHub.com Actions run URL you can read. The run URL selects the latest attempt unless you append `/attempts/NUMBER`. GitHub mode uses Ollama by default. Use `--driver scripted` to check connectivity and apply the offline driver's log patterns to live evidence.

```powershell
$runUrl = Read-Host 'Paste a failed GitHub Actions run URL'
& .\.venv\Scripts\python.exe -B -m ci_triage --run-url $runUrl --model 'qwen3.5:2b'
```

GitHub can return public run metadata and still require authentication for logs. The CLI reads `GH_TOKEN` or `GITHUB_TOKEN` from the current process. If needed, enter a token authorized for the repository with Actions read access. The prompt masks the token and the block restores the prior environment afterward. [GitHub Actions job and step log API](https://docs.github.com/en/rest/actions/workflow-jobs?apiVersion=2026-03-10)

```powershell
$previousToken = $env:GH_TOKEN
try {
    $env:GH_TOKEN = [System.Net.NetworkCredential]::new(
        '', (Read-Host 'GitHub token with Actions read access' -AsSecureString)
    ).Password
    & .\.venv\Scripts\python.exe -B -m ci_triage --run-url $runUrl --model 'qwen3.5:2b'
} finally {
    $env:GH_TOKEN = $previousToken
}
```

### Verified live run

The authenticated scripted driver identified **Test without coverage** in the `build (windows-py311-pluggy)` job. It downloaded the failed step log and diagnosed the undefined `_pytest` name. The anonymous request received HTTP 403, and the CLI reported uncertainty about the unavailable logs. These checks are separate from the fixture scores. [Public pytest run, attempt 1](https://github.com/pytest-dev/pytest/actions/runs/52489257254/attempts/1)

```text
Run: 52489257254 (test)
GitHub attempt: 1
Failed step: build (windows-py311-pluggy) / #6 Test without coverage
Status: diagnosed
Diagnosis: Python raised a NameError because _pytest was referenced before it was defined in that scope.
Next action: Open the traceback and check the imports or setup that should define _pytest before that line runs.
Evidence:
  log:162384532321-6:139 | 2026-12-29T09:25:14.3184487Z E       NameError: name '_pytest' is not defined
Tool trace:
  1. list_failed_steps {} -> run summary
  2. read_step_log {"step_id": "162384532321-6"} -> log:162384532321-6 (bounded excerpt)
```

With an authorized token in the current PowerShell session, reproduce the live check while GitHub retains the logs.

```powershell
& .\.venv\Scripts\python.exe -B -m ci_triage --run-url 'https://github.com/pytest-dev/pytest/actions/runs/52489257254/attempts/1' --driver scripted
```

## Known limitations

- Each report covers one failed step. Large live logs are limited to the last 30 lines and 240 characters per line. Ollama receives up to ten error-related and final lines from that excerpt. Log responses over 4 MiB are rejected. If only a job-wide log is available, the agent labels it as such and reports uncertainty about the step.
- Live project files have an empty allowlist. GitHub tokens stay on API requests, and signed log URLs authorize their own downloads.
- Citation checks validate the quoted lines. On the verified pytest run, `qwen3.5:2b` cited the correct `NameError` but incorrectly inferred that pytest needed installing. Pytest was already running.
- The benchmark describes nine synthetic fixtures. Diagnosis scores check the expected concepts, and the manual review documents additional claims and suggested actions that the automated scoring does not cover.
