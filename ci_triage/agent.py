"""Run a bounded investigation and verify evidence against observed lines."""

import re
from dataclasses import dataclass, field


MAX_TOOL_CALLS = 5
AGGREGATED_OUTPUT = re.compile(
    r"\b(?:aggregat\w*|summari[sz]\w*|collect\w*)\b.*\b(?:shards?|workers?|partitions?|jobs?)\b",
    re.IGNORECASE,
)
OUTCOME_METADATA = re.compile(
    r"\b(?:completion (?:metadata|status(?:es)?)|exit (?:codes?|status(?:es)?)|"
    r"(?:shard|worker|partition|job) outcomes?)\b",
    re.IGNORECASE,
)
MISSING_METADATA = re.compile(
    r"\b(?:(?:could not|unable to|failed to) (?:retrieve|fetch|load|read|determine)|missing|unavailable)\b",
    re.IGNORECASE,
)


class DriverError(Exception):
    """The driver could not produce a decision."""


@dataclass
class Investigation:
    failed_step: dict | None = None
    status: str = "uncertain"
    diagnosis: str = ""
    evidence: list = field(default_factory=list)
    next_action: str = ""
    trace: list = field(default_factory=list)
    error: bool = False

    def uncertain(self, reason, next_action, *, error=False):
        self.status = "uncertain"
        self.diagnosis = reason
        self.next_action = next_action
        self.error = error
        return self


def unresolved_aggregation(log):
    lines = log["lines"].items()
    aggregation = next(((line, text) for line, text in lines if AGGREGATED_OUTPUT.search(text)), None)
    if aggregation is None:
        return []
    unavailable = next((
        (line, text) for line, text in lines
        if OUTCOME_METADATA.search(text) and MISSING_METADATA.search(text)
    ), None)
    if unavailable is None:
        return []
    return [
        {"source": log["source"], "line": line, "excerpt": text}
        for line, text in sorted({aggregation, unavailable})
    ]


def complete(result, decision, failed_steps, observed, step_logs):
    step_id = decision.get("step_id")
    if isinstance(step_id, str) and step_id in failed_steps:
        result.failed_step = failed_steps[step_id]
    step = result.failed_step
    log = step_logs.get(step_id) if isinstance(step_id, str) else None
    if log and log["complete"] and decision.get("status") == "diagnosed":
        aggregate_evidence = unresolved_aggregation(log)
        if aggregate_evidence:
            result.evidence = aggregate_evidence
            return result.uncertain(
                "The log combines output from multiple executions. "
                "Their missing completion status leaves the cause of the failed step unresolved.",
                "Collect the individual job or shard logs and their completion status or exit codes, "
                "then identify which execution led to the failed summary.",
            )
    citations = decision.get("evidence")
    bad_citation = not isinstance(citations, list)
    for citation in citations if isinstance(citations, list) else []:
        if not isinstance(citation, dict):
            bad_citation = True
            continue
        source = citation.get("source")
        line = citation.get("line")
        excerpt = citation.get("excerpt")
        source_data = observed.get(source) if isinstance(source, str) else None
        actual = source_data["lines"].get(line) if source_data and type(line) is int else None
        if actual is None or not isinstance(excerpt, str) or not excerpt.strip() or excerpt not in actual:
            bad_citation = True
            continue
        verified = {"source": source, "line": line, "excerpt": actual}
        if verified not in result.evidence:
            result.evidence.append(verified)

    if log and not log["complete"]:
        if "problem" in log:
            return result.uncertain(
                log["problem"],
                "Open the failed step in GitHub and retrieve its log with an account or token that can read Actions logs.",
            )
        return result.uncertain(
            "The available failed-step log is incomplete.",
            "Obtain the rest of the failed step log, including the first error or traceback.",
        )
    if bad_citation:
        return result.uncertain(
            "The proposed evidence could not be verified against the inspected sources.",
            "Check the failed step log and cite the observed source and line number.",
            error=True,
        )
    if not step or step_id != step["id"] or log is None:
        return result.uncertain(
            "The investigation did not inspect a log for the selected failed step.",
            "Identify the failed step and obtain its log, including the first error.",
            error=True,
        )
    status = decision.get("status")
    diagnosis = decision.get("diagnosis")
    action = decision.get("next_action")
    if not all(isinstance(value, str) and value.strip() for value in (diagnosis, action)):
        return result.uncertain(
            "The driver did not provide a usable report.", "Inspect the failed step log manually.", error=True,
        )
    if status == "uncertain":
        return result.uncertain(diagnosis, action)
    if status != "diagnosed" or not any(cite["source"] == log["source"] for cite in result.evidence):
        return result.uncertain(
            "There is no verified citation from the selected failed step log.",
            "Locate the first failure in the step log and inspect the surrounding lines.",
            error=True,
        )
    result.status = "diagnosed"
    result.diagnosis = diagnosis
    result.next_action = action
    return result


def investigate(toolbox, driver):
    result = Investigation()
    history = []
    observed = {}
    step_logs = {}
    failed_steps = {}
    for _ in range(MAX_TOOL_CALLS):
        try:
            decision = driver.decide(history)
        except DriverError as error:
            return result.uncertain(str(error), "Check the driver setup and rerun the investigation.", error=True)
        if not isinstance(decision, dict) or decision.get("kind") not in ("finish", "tool"):
            return result.uncertain(
                "The driver returned an invalid decision.", "Inspect the failed step log manually.", error=True,
            )
        if decision["kind"] == "finish":
            return complete(result, decision, failed_steps, observed, step_logs)

        name = decision.get("name")
        arguments = decision.get("arguments")
        try:
            response = toolbox.call(name, arguments)
        except (OSError, ValueError) as error:
            response = {"error": str(error)}
        if "failed_steps" in response:
            failed_steps = {step["id"]: step for step in response["failed_steps"]}
            if len(failed_steps) == 1:
                result.failed_step = next(iter(failed_steps.values()))
        if "source" in response:
            observed[response["source"]] = response
        if "step_id" in response:
            step_logs[response["step_id"]] = response
        trace_result = response.get("error", response.get("source", "run summary"))
        if response.get("excerpted"):
            trace_result += " (bounded excerpt)"
        if response.get("problem") and "source" in response:
            trace_result += f" | {response['problem']}"
        result.trace.append({
            "tool": name,
            "arguments": arguments,
            "result": trace_result,
        })
        history.append({"request": decision, "result": response})
        if name == "list_failed_steps" and response.get("problem") and not failed_steps:
            action = "Open the GitHub run summary and check the workflow and job annotations."
            if response.get("conclusion") == "success":
                action = "Select a failed workflow attempt to investigate."
            return result.uncertain(response["problem"], action)
        if name == "list_failed_steps" and not arguments and "error" in response:
            return result.uncertain(
                response["error"], "Check the run URL, read permissions, and GitHub connectivity.", error=True,
            )

    return result.uncertain(
        f"The investigation reached the {MAX_TOOL_CALLS}-tool-call limit.",
        "Review the tool trace and inspect any remaining evidence manually.",
        error=True,
    )
