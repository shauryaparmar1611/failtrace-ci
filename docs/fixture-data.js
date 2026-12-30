window.CI_TRIAGE_FIXTURES = [
  {
    "id": "missing-dependency",
    "run": {
      "id": 101,
      "workflow": "Python CI"
    },
    "report": {
      "failed_step": {
        "id": "import-check",
        "job": "test",
        "number": 3,
        "name": "Import application",
        "conclusion": "failure",
        "log_complete": true
      },
      "status": "diagnosed",
      "diagnosis": "The application import fails because httpx is missing from the CI environment.",
      "evidence": [
        {
          "source": "log:import-check",
          "line": 5,
          "excerpt": "ModuleNotFoundError: No module named 'httpx'"
        },
        {
          "source": "file:requirements.txt",
          "line": 2,
          "excerpt": "pytest==8.3.4"
        }
      ],
      "next_action": "Check the distribution for httpx and declare it in requirements.txt, then rerun the import check.",
      "trace": [
        {
          "tool": "list_failed_steps",
          "arguments": {},
          "result": "run summary"
        },
        {
          "tool": "read_step_log",
          "arguments": {
            "step_id": "import-check"
          },
          "result": "log:import-check"
        },
        {
          "tool": "read_project_file",
          "arguments": {
            "path": "requirements.txt"
          },
          "result": "file:requirements.txt"
        }
      ],
      "error": false
    },
    "sources": {
      "log:import-check": {
        "1": "Run python -c \"import demo_app\"",
        "2": "Traceback (most recent call last):",
        "3": "  File \"demo_app.py\", line 1, in <module>",
        "4": "    import httpx",
        "5": "ModuleNotFoundError: No module named 'httpx'",
        "6": "Error: Process completed with exit code 1."
      },
      "file:requirements.txt": {
        "1": "# Dependencies installed by CI with pip install -r requirements.txt",
        "2": "pytest==8.3.4"
      }
    }
  },
  {
    "id": "failing-test",
    "run": {
      "id": 102,
      "workflow": "Python CI"
    },
    "report": {
      "failed_step": {
        "id": "unit-tests",
        "job": "test",
        "number": 2,
        "name": "Run unit tests",
        "conclusion": "failure",
        "log_complete": true
      },
      "status": "diagnosed",
      "diagnosis": "The unit test failed because it received '' and expected 'Anonymous'.",
      "evidence": [
        {
          "source": "log:unit-tests",
          "line": 5,
          "excerpt": "E       AssertionError: assert '' == 'Anonymous'"
        }
      ],
      "next_action": "Locate the failing assertion and compare how the test input produces '' with the expected value 'Anonymous'.",
      "trace": [
        {
          "tool": "list_failed_steps",
          "arguments": {},
          "result": "run summary"
        },
        {
          "tool": "read_step_log",
          "arguments": {
            "step_id": "unit-tests"
          },
          "result": "log:unit-tests"
        }
      ],
      "error": false
    },
    "sources": {
      "log:unit-tests": {
        "1": "Run python -m pytest -q",
        "2": "..F",
        "3": "____________________ test_whitespace_name_uses_default ____________________",
        "4": ">       assert display_name(\"   \") == \"Anonymous\"",
        "5": "E       AssertionError: assert '' == 'Anonymous'",
        "6": "FAILED tests/test_profiles.py::test_whitespace_name_uses_default",
        "7": "1 failed, 2 passed",
        "8": "Error: Process completed with exit code 1."
      }
    }
  },
  {
    "id": "lint-failure",
    "run": {
      "id": 103,
      "workflow": "Python CI"
    },
    "report": {
      "failed_step": {
        "id": "ruff",
        "job": "lint",
        "number": 2,
        "name": "Run Ruff",
        "conclusion": "failure",
        "log_complete": true
      },
      "status": "diagnosed",
      "diagnosis": "Ruff reports F401 because src/report.py imports json without using it.",
      "evidence": [
        {
          "source": "log:ruff",
          "line": 2,
          "excerpt": "src/report.py:4:8: F401 `json` imported but unused"
        }
      ],
      "next_action": "Remove the unused json import at src/report.py line 4 and rerun Ruff.",
      "trace": [
        {
          "tool": "list_failed_steps",
          "arguments": {},
          "result": "run summary"
        },
        {
          "tool": "read_step_log",
          "arguments": {
            "step_id": "ruff"
          },
          "result": "log:ruff"
        }
      ],
      "error": false
    },
    "sources": {
      "log:ruff": {
        "1": "Run ruff check .",
        "2": "src/report.py:4:8: F401 `json` imported but unused",
        "3": "Found 1 error.",
        "4": "Error: Process completed with exit code 1."
      }
    }
  },
  {
    "id": "incomplete-log",
    "run": {
      "id": 104,
      "workflow": "Python CI"
    },
    "report": {
      "failed_step": {
        "id": "package",
        "job": "build",
        "number": 2,
        "name": "Build package",
        "conclusion": "failure",
        "log_complete": false
      },
      "status": "uncertain",
      "diagnosis": "The available failed-step log is incomplete.",
      "evidence": [
        {
          "source": "log:package",
          "line": 2,
          "excerpt": "* Creating isolated environment: venv+pip..."
        }
      ],
      "next_action": "Obtain the rest of the failed step log, including the first error or traceback.",
      "trace": [
        {
          "tool": "list_failed_steps",
          "arguments": {},
          "result": "run summary"
        },
        {
          "tool": "read_step_log",
          "arguments": {
            "step_id": "package"
          },
          "result": "log:package"
        }
      ],
      "error": false
    },
    "sources": {
      "log:package": {
        "1": "Run python -m build",
        "2": "* Creating isolated environment: venv+pip..."
      }
    }
  },
  {
    "id": "npm-lock-mismatch",
    "run": {
      "id": 105,
      "workflow": "CI"
    },
    "report": {
      "failed_step": {
        "id": "npm-install",
        "job": "frontend",
        "number": 1,
        "name": "Install frontend dependencies",
        "conclusion": "failure",
        "log_complete": true
      },
      "status": "diagnosed",
      "diagnosis": "npm ci failed because the lockfile is out of sync with package.json.",
      "evidence": [
        {
          "source": "log:npm-install",
          "line": 3,
          "excerpt": "npm error npm ci can only install packages when your package.json and package-lock.json are in sync."
        }
      ],
      "next_action": "Regenerate the lockfile with npm install, review the diff, and rerun npm ci.",
      "trace": [
        {
          "tool": "list_failed_steps",
          "arguments": {},
          "result": "run summary"
        },
        {
          "tool": "read_step_log",
          "arguments": {
            "step_id": "npm-install"
          },
          "result": "log:npm-install"
        }
      ],
      "error": false
    },
    "sources": {
      "log:npm-install": {
        "1": "Run npm ci",
        "2": "npm error code EUSAGE",
        "3": "npm error npm ci can only install packages when your package.json and package-lock.json are in sync.",
        "4": "npm error Missing: vite@6.1.0 from lock file",
        "5": "Error: Process completed with exit code 1."
      }
    }
  },
  {
    "id": "python-version-mismatch",
    "run": {
      "id": 106,
      "workflow": "CI"
    },
    "report": {
      "failed_step": {
        "id": "install-package",
        "job": "test",
        "number": 1,
        "name": "Install project",
        "conclusion": "failure",
        "log_complete": true
      },
      "status": "diagnosed",
      "diagnosis": "The installed Python 3.10.14 does not satisfy the package requirement >=3.11.",
      "evidence": [
        {
          "source": "log:install-package",
          "line": 3,
          "excerpt": "ERROR: Package 'demo-utils' requires a different Python: 3.10.14 not in '>=3.11'"
        }
      ],
      "next_action": "Select a Python version that satisfies >=3.11 in the CI setup step and retry dependency installation.",
      "trace": [
        {
          "tool": "list_failed_steps",
          "arguments": {},
          "result": "run summary"
        },
        {
          "tool": "read_step_log",
          "arguments": {
            "step_id": "install-package"
          },
          "result": "log:install-package"
        }
      ],
      "error": false
    },
    "sources": {
      "log:install-package": {
        "1": "Run python -m pip install .",
        "2": "Processing .",
        "3": "ERROR: Package 'demo-utils' requires a different Python: 3.10.14 not in '>=3.11'",
        "4": "Error: Process completed with exit code 1."
      }
    }
  },
  {
    "id": "generic-exit",
    "run": {
      "id": 107,
      "workflow": "CI"
    },
    "report": {
      "failed_step": {
        "id": "run-bootstrap",
        "job": "build",
        "number": 1,
        "name": "Run bootstrap",
        "conclusion": "failure",
        "log_complete": true
      },
      "status": "uncertain",
      "diagnosis": "The available log does not establish a cause this driver recognizes.",
      "evidence": [
        {
          "source": "log:run-bootstrap",
          "line": 3,
          "excerpt": "Error: Process completed with exit code 1."
        }
      ],
      "next_action": "Inspect the first failing command and collect its stderr or traceback.",
      "trace": [
        {
          "tool": "list_failed_steps",
          "arguments": {},
          "result": "run summary"
        },
        {
          "tool": "read_step_log",
          "arguments": {
            "step_id": "run-bootstrap"
          },
          "result": "log:run-bootstrap"
        }
      ],
      "error": false
    },
    "sources": {
      "log:run-bootstrap": {
        "1": "Run ./scripts/bootstrap.sh",
        "2": "Setting up build workspace",
        "3": "Error: Process completed with exit code 1."
      }
    }
  },
  {
    "id": "ambiguous-matrix-summary",
    "run": {
      "id": 108,
      "workflow": "CI"
    },
    "report": {
      "failed_step": {
        "id": "matrix-summary",
        "job": "test",
        "number": 1,
        "name": "Summarize test shards",
        "conclusion": "failure",
        "log_complete": true
      },
      "status": "uncertain",
      "diagnosis": "The log shows multiple possible causes without identifying which command failed.",
      "evidence": [
        {
          "source": "log:matrix-summary",
          "line": 3,
          "excerpt": "shard-alpha: ModuleNotFoundError: No module named 'httpx'"
        },
        {
          "source": "log:matrix-summary",
          "line": 4,
          "excerpt": "shard-beta: AssertionError: assert 0 == 1"
        }
      ],
      "next_action": "Get the command boundaries and exit status for each failing command.",
      "trace": [
        {
          "tool": "list_failed_steps",
          "arguments": {},
          "result": "run summary"
        },
        {
          "tool": "read_step_log",
          "arguments": {
            "step_id": "matrix-summary"
          },
          "result": "log:matrix-summary"
        }
      ],
      "error": false
    },
    "sources": {
      "log:matrix-summary": {
        "1": "Run python ci/check_shards.py",
        "2": "Aggregating saved output from completed shards",
        "3": "shard-alpha: ModuleNotFoundError: No module named 'httpx'",
        "4": "shard-beta: AssertionError: assert 0 == 1",
        "5": "Coordinator could not retrieve shard completion metadata.",
        "6": "Error: Process completed with exit code 1."
      }
    }
  },
  {
    "id": "missing-artifact",
    "run": {
      "id": 109,
      "workflow": "CI"
    },
    "report": {
      "failed_step": {
        "id": "download-dist",
        "job": "publish",
        "number": 1,
        "name": "Download dist artifact",
        "conclusion": "failure",
        "log_complete": true
      },
      "status": "diagnosed",
      "diagnosis": "The download step failed because the artifact named 'dist' was not found.",
      "evidence": [
        {
          "source": "log:download-dist",
          "line": 3,
          "excerpt": "Error: Unable to download artifact(s): Artifact not found for name: dist"
        }
      ],
      "next_action": "Check the producing job's upload result, artifact name, and run ID before retrying the download.",
      "trace": [
        {
          "tool": "list_failed_steps",
          "arguments": {},
          "result": "run summary"
        },
        {
          "tool": "read_step_log",
          "arguments": {
            "step_id": "download-dist"
          },
          "result": "log:download-dist"
        }
      ],
      "error": false
    },
    "sources": {
      "log:download-dist": {
        "1": "Run actions/download-artifact@v4",
        "2": "Downloading single artifact",
        "3": "Error: Unable to download artifact(s): Artifact not found for name: dist",
        "4": "Error: Process completed with exit code 1."
      }
    }
  }
];
