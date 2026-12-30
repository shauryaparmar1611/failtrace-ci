"""Score fixture investigations against human-reviewed labels."""

import argparse
import json
import os
from collections import Counter
from dataclasses import asdict

from .agent import investigate
from .drivers import DEFAULT_MODEL, OllamaDriver, ScriptedDriver
from .tools import FIXTURES, FixtureTools


LABELS = FIXTURES.parent / "evaluation" / "labels.json"


def score_case(label, result, toolbox):
    terms = label["diagnosis_terms"]
    uncertain = result.status == "uncertain"
    diagnosis = result.diagnosis.casefold()
    step = result.failed_step or {}
    correct_diagnosis = bool(
        terms and not uncertain and step.get("id") == label["step"]
        and all(any(term in diagnosis for term in alternatives) for alternatives in terms)
    )
    relevant_lines = {tuple(reference) for reference in label["evidence"]}
    correct_citations = 0
    for cite in result.evidence:
        source, number = cite["source"], cite["line"]
        if (source, number) not in relevant_lines:
            continue
        kind, name = source.split(":", 1)
        observation = toolbox.read_step_log(name) if kind == "log" else toolbox.read_project_file(name)
        correct_citations += cite["excerpt"] == observation["lines"].get(number)
    return {
        "diagnosable": int(terms is not None),
        "correct_diagnosis": int(correct_diagnosis),
        "citations": len(result.evidence),
        "correct_citations": correct_citations,
        "supported_cases": int(bool(result.evidence) and correct_citations == len(result.evidence)),
        "expected_uncertain": int(terms is None),
        "predicted_uncertain": int(uncertain),
        "correct_uncertain": int(terms is None and uncertain and not result.error and step.get("id") == label["step"]),
        "errors": int(result.error),
        "cases": 1,
    }


def main():
    parser = argparse.ArgumentParser(description="Evaluate triage on labeled local fixtures.")
    parser.add_argument("--driver", choices=("scripted", "ollama"), default="scripted")
    parser.add_argument("--model", default=os.environ.get("OLLAMA_MODEL", DEFAULT_MODEL))
    parser.add_argument("--verbose", action="store_true", help="Show each report, citations, and tool trace as JSON.")
    args = parser.parse_args()
    driver = OllamaDriver(args.model) if args.driver == "ollama" else ScriptedDriver()
    labels = json.loads(LABELS.read_text(encoding="utf-8"))
    totals = Counter()
    driver_name = f"ollama / {args.model}" if args.driver == "ollama" else "scripted"
    print(f"Fixture evaluation ({driver_name})", flush=True)
    for label in labels:
        toolbox = FixtureTools(FIXTURES / label["fixture"])
        result = investigate(toolbox, driver)
        score = score_case(label, result, toolbox)
        totals.update(score)
        expected = "diagnosed" if score["diagnosable"] else "uncertain"
        match = score["correct_diagnosis"] or score["correct_uncertain"]
        print(
            f"{label['fixture']}: {result.status}, expected {expected}; "
            f"outcome {'correct' if match else 'miss'}; "
            f"evidence {score['correct_citations']}/{score['citations']}",
            flush=True,
        )
        if args.verbose:
            print(json.dumps(asdict(result)), flush=True)

    for title, count, total in [
        ("Diagnosis accuracy on diagnosable fixtures", "correct_diagnosis", "diagnosable"),
        ("Evidence correctness per emitted citation", "correct_citations", "citations"),
        ("Cases with evidence and all citations correct", "supported_cases", "cases"),
        ("Uncertainty recall", "correct_uncertain", "expected_uncertain"),
        ("Uncertainty precision", "correct_uncertain", "predicted_uncertain"),
        ("Investigation errors", "errors", "cases"),
    ]:
        numerator, denominator = totals[count], totals[total]
        percentage = f"{numerator / denominator:.1%}" if denominator else "undefined"
        print(f"{title}: {numerator}/{denominator} ({percentage})")


if __name__ == "__main__":
    main()
