from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import List


def _config_dir() -> Path:
    d = Path(os.path.expanduser("~/.simplecoder"))
    d.mkdir(parents=True, exist_ok=True)
    return d


@dataclass
class Permissions:
    """
    Session-level permissions with optional persistence.

    Policy:
    - read/list/search are allowed (tools enforce workspace root sandbox)
    - write/edit require approval
    - approvals persist to ~/.simplecoder/permissions.json (optional)
    - non-interactive (no TTY): deny write/edit unless already approved
    """

    persist: bool = True
    approved_write_prefixes: List[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.persist:
            self._load()

    @property
    def _path(self) -> Path:
        return _config_dir() / "permissions.json"

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            self.approved_write_prefixes = list(data.get("approved_write_prefixes", []))
        except Exception:
            # ignore corrupt file
            self.approved_write_prefixes = []

    def _save(self) -> None:
        if not self.persist:
            return
        data = {"approved_write_prefixes": self.approved_write_prefixes}
        self._path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def can_write(self, rel_path: str) -> bool:
        rel_path = rel_path.replace("\\", "/")
        for prefix in self.approved_write_prefixes:
            prefix = prefix.rstrip("/")
            if prefix == ".":
                return True
            if rel_path == prefix or rel_path.startswith(prefix + "/"):
                return True
        return False

    def request_write(self, rel_path: str) -> bool:
        """
        Ask user to approve writing under a directory prefix once.

        Convenience:
        - export SIMPLECODER_ALLOW_WRITE=1 to auto-approve (useful for demos)
        """
        rel_path = rel_path.replace("\\", "/")

        # demo / non-interactive convenience
        if os.getenv("SIMPLECODER_ALLOW_WRITE", "").strip() == "1":
            prefix = rel_path.rsplit("/", 1)[0] if "/" in rel_path else "."
            if prefix not in self.approved_write_prefixes:
                self.approved_write_prefixes.append(prefix)
                self._save()
            return True

        if self.can_write(rel_path):
            return True

        # no TTY => deny (avoid hanging)
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            return False

        prefix = rel_path.rsplit("/", 1)[0] if "/" in rel_path else "."
        ans = input(f"[SimpleCoder] Allow writing under '{prefix}/' ? (y/n) ").strip().lower()
        if ans in ("y", "yes"):
            if prefix not in self.approved_write_prefixes:
                self.approved_write_prefixes.append(prefix)
                self._save()
            return True
        return False
