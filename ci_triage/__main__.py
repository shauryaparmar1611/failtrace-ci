"""Command-line entry point."""

import argparse
import json
import os

from .agent import investigate
from .drivers import DEFAULT_MODEL, OllamaDriver, ScriptedDriver
from .github import GitHubClient, GitHubError, GitHubTools
from .tools import FIXTURES, FixtureTools


def display(text):
    return "".join(character if character.isprintable() else repr(character)[1:-1] for character in text)


def main():
    parser = argparse.ArgumentParser(description="Investigate a local fixture or an opt-in GitHub Actions run.")
    sources = parser.add_mutually_exclusive_group()
    sources.add_argument("--fixture", choices=sorted(path.name for path in FIXTURES.iterdir() if path.is_dir()))
    sources.add_argument("--run-url", help="GitHub.com Actions run URL. Only this mode contacts GitHub.")
    parser.add_argument("--driver", choices=("scripted", "ollama"), help="Defaults to scripted for fixtures and ollama for GitHub.")
    parser.add_argument("--model", default=os.environ.get("OLLAMA_MODEL", DEFAULT_MODEL),
                        help=f"Ollama model (default: OLLAMA_MODEL or {DEFAULT_MODEL})")
    args = parser.parse_args()

    if args.run_url is not None:
        try:
            token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
            toolbox = GitHubTools(args.run_url, GitHubClient(token))
        except GitHubError as error:
            parser.error(str(error))
    else:
        toolbox = FixtureTools(FIXTURES / (args.fixture or "missing-dependency"))
    mode = args.driver or ("ollama" if args.run_url is not None else "scripted")
    driver = OllamaDriver(args.model) if mode == "ollama" else ScriptedDriver()
    result = investigate(toolbox, driver)
    print(f"Run: {toolbox.run['run_id']} ({display(toolbox.run['workflow'])})")
    if "attempt" in toolbox.run:
        print(f"GitHub attempt: {toolbox.run['attempt']}")
    if result.failed_step:
        step = result.failed_step
        print(f"Failed step: {display(step['job'])} / #{step['number']} {display(step['name'])}")
    else:
        print("Failed step: unknown")
    print(f"Status: {result.status}")
    print(f"Diagnosis: {display(result.diagnosis)}")
    print(f"Next action: {display(result.next_action)}")
    print("Evidence:")
    for cite in result.evidence:
        print(f"  {display(cite['source'])}:{cite['line']} | {display(cite['excerpt'])}")
    if not result.evidence:
        print("  (none verified)")
    print("Tool trace:")
    for index, entry in enumerate(result.trace, start=1):
        arguments = json.dumps(entry["arguments"], sort_keys=True)
        print(f"  {index}. {display(str(entry['tool']))} {arguments} -> {display(entry['result'])}")
    if not result.trace:
        print("  (no calls)")


if __name__ == "__main__":
    main()
