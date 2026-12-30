"""Export the scripted fixture reports for the static portfolio website."""

import argparse
import json
from dataclasses import asdict

from .agent import investigate
from .drivers import ScriptedDriver
from .evaluate import LABELS
from .tools import FIXTURES, FixtureTools


OUTPUT = FIXTURES.parent / "docs" / "fixture-data.js"


def build_data():
    cases = []
    for label in json.loads(LABELS.read_text(encoding="utf-8")):
        name = label["fixture"]
        toolbox = FixtureTools(FIXTURES / name)
        report = investigate(toolbox, ScriptedDriver())
        sources = {}
        for call in report.trace:
            result = call["result"]
            if result.startswith(("log:", "file:")) and result not in sources:
                sources[result] = toolbox.call(call["tool"], call["arguments"])["lines"]
        cases.append({
            "id": name,
            "run": {"id": toolbox.run["run_id"], "workflow": toolbox.run["workflow"]},
            "report": asdict(report),
            "sources": sources,
        })
    return "window.CI_TRIAGE_FIXTURES = " + json.dumps(cases, indent=2) + ";\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check whether the checked-in website data is current.")
    args = parser.parse_args()
    data = build_data()
    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_text(encoding="utf-8") != data:
            parser.exit(1, "Website data is stale. Run python -B -m ci_triage.site_data to refresh it.\n")
        print("Website fixtures are current.")
    else:
        OUTPUT.write_text(data, encoding="utf-8", newline="\n")
        print("Wrote docs/fixture-data.js.")


if __name__ == "__main__":
    main()
