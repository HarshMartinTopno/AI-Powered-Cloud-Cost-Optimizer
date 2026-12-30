"""Reads and writes the project's files, all in one output folder."""

import json
from pathlib import Path
from typing import Any

from .errors import OptimizerError

DESCRIPTION = "project_description.txt"
PROFILE = "project_profile.json"
BILLING = "mock_billing.json"
REPORT = "cost_optimization_report.json"
HTML_REPORT = "cost_optimization_report.html"


class Storage:
    def __init__(self, folder: Path):
        self.folder = folder

    def save_description(self, text: str) -> Path:
        """Save a new description and drop results that belong to the old one."""
        path = self._write(DESCRIPTION, text + "\n")
        for name in (PROFILE, BILLING, REPORT, HTML_REPORT):
            (self.folder / name).unlink(missing_ok=True)
        return path

    def load_description(self) -> str:
        text = self._read(DESCRIPTION, "Enter a project description first (option 1).").strip()
        if not text:
            raise OptimizerError(f"{DESCRIPTION} is empty. Use option 1.")
        return text

    def save_json(self, name: str, data: Any) -> Path:
        return self._write(name, json.dumps(data, indent=2, ensure_ascii=False) + "\n")

    def save_html(self, text: str) -> Path:
        return self._write(HTML_REPORT, text)

    def load_report(self) -> dict[str, Any]:
        text = self._read(REPORT, "No report yet. Run the analysis first (option 2).")
        try:
            return json.loads(text)
        except ValueError as error:
            raise OptimizerError(f"{REPORT} is damaged. Run option 2 again.") from error

    def _write(self, name: str, text: str) -> Path:
        path = self.folder / name
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        except OSError as error:
            raise OptimizerError(f"Cannot write {path}: {error.strerror}") from error
        return path

    def _read(self, name: str, missing_message: str) -> str:
        try:
            return (self.folder / name).read_text(encoding="utf-8")
        except FileNotFoundError as error:
            raise OptimizerError(missing_message) from error
        except (OSError, UnicodeDecodeError) as error:
            raise OptimizerError(f"Cannot read {name}: {error}") from error
