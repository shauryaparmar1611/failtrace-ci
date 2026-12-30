"""Read-only access to run metadata and evidence."""

import json
from pathlib import Path


FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
TOOL_ARGUMENTS = {
    "list_failed_steps": (),
    "read_step_log": ("step_id",),
    "read_project_file": ("path",),
}


def numbered_lines(root, relative_path):
    path = (root / relative_path).resolve()
    if not path.is_relative_to(root):
        raise ValueError("The source is outside its allowed directory.")
    return dict(enumerate(path.read_text(encoding="utf-8").splitlines(), start=1))


class ReadOnlyTools:
    def call(self, name, arguments):
        if not isinstance(name, str) or name not in TOOL_ARGUMENTS:
            raise ValueError("Unknown tool.")
        if not isinstance(arguments, dict) or arguments.keys() != set(TOOL_ARGUMENTS[name]):
            raise ValueError("Unexpected or missing tool arguments.")
        if any(not isinstance(value, str) or not value for value in arguments.values()):
            raise ValueError("Tool argument values must be nonempty strings.")
        return getattr(self, name)(**arguments)


class FixtureTools(ReadOnlyTools):
    def __init__(self, folder):
        self.folder = folder.resolve()
        self.run = json.loads((self.folder / "run.json").read_text(encoding="utf-8"))
        self.failed = {
            step["id"]: step
            for step in self.run["steps"]
            if step["conclusion"] == "failure"
        }

    def list_failed_steps(self):
        return {
            "run_id": self.run["run_id"],
            "workflow": self.run["workflow"],
            "conclusion": self.run["conclusion"],
            "failed_steps": list(self.failed.values()),
            "allowed_files": self.run["allowed_files"],
        }

    def read_step_log(self, step_id):
        if step_id not in self.failed:
            raise ValueError("The requested ID does not identify a failed step in this run.")
        step = self.failed[step_id]
        return {
            "source": f"log:{step_id}",
            "step_id": step_id,
            "complete": step["log_complete"],
            "lines": numbered_lines(self.folder, f"{step_id}.log"),
        }

    def read_project_file(self, path):
        if path not in self.run["allowed_files"]:
            raise ValueError("The requested file is not on this run's allowlist.")
        project = self.folder / "project"
        if project.resolve() != project:
            raise ValueError("The project directory resolves outside its configured location.")
        return {
            "source": f"file:{path}",
            "lines": numbered_lines(project, path),
        }
