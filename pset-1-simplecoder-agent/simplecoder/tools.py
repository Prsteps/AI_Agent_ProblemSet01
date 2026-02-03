from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List


@dataclass
class ToolSpec:
    name: str
    description: str
    args_schema: Dict[str, str]


class ToolError(RuntimeError):
    pass


def _safe_root(root: str | None = None) -> Path:
    """Workspace root (current working directory by default)."""
    return Path(root or os.getcwd()).resolve()


def _safe_path(path: str, root: Path) -> Path:
    """
    Prevent path traversal outside workspace root.
    Only allows paths under `root`.
    """
    p = (root / path).resolve() if not Path(path).is_absolute() else Path(path).resolve()
    try:
        p.relative_to(root)
    except Exception as e:
        raise ToolError(f"Path escapes workspace root: {path}") from e
    return p


def tool_schemas() -> List[ToolSpec]:
    """
    Tool schemas shown to the LLM.
    Keep it simple + explicit so the model can call tools reliably.
    """
    return [
        ToolSpec(
            name="list_files",
            description="List files under a directory in the workspace.",
            args_schema={
                "root": "str (relative path, default='.')",
                "pattern": "str (glob, optional)",
                "recursive": "bool",
            },
        ),
        ToolSpec(
            name="read_file",
            description="Read a text file (optionally a line range).",
            args_schema={
                "path": "str",
                "start_line": "int|None",
                "end_line": "int|None",
            },
        ),
        ToolSpec(
            name="search",
            description="Search for a regex/text pattern across files in the workspace.",
            args_schema={
                "query": "str (regex or plain text)",
                "root": "str (default='.')",
                "pattern": "str (glob, default='**/*')",
                "max_results": "int",
            },
        ),
        ToolSpec(
            name="write_file",
            description="Create or overwrite a file with content.",
            args_schema={
                "path": "str",
                "content": "str",
                "overwrite": "bool",
            },
        ),
        ToolSpec(
            name="edit_file",
            description="Edit a file by replacing a line range [start_line, end_line] (1-indexed, inclusive).",
            args_schema={
                "path": "str",
                "start_line": "int",
                "end_line": "int",
                "replacement": "str",
            },
        ),
    ]


class Tools:
    """
    Deterministic filesystem tools restricted to the workspace root.

    Notes:
    - We deliberately keep 'edit' line-based for reliability.
    - Tools do NOT ask for permission; that is handled in permissions.py.
    """

    def __init__(self, workspace_root: str | None = None):
        self.root = _safe_root(workspace_root)

    def list_files(self, root: str = ".", pattern: str | None = None, recursive: bool = True) -> str:
        base = _safe_path(root, self.root)
        if not base.exists():
            raise ToolError(f"Directory does not exist: {root}")

        pat = pattern or ("**/*" if recursive else "*")
        paths = sorted([p for p in base.glob(pat) if p.is_file()])

        lines = [str(p.relative_to(self.root)) for p in paths[:200]]
        if len(paths) > 200:
            lines.append(f"... ({len(paths) - 200} more)")
        return "\n".join(lines) if lines else "(no files)"

    def read_file(self, path: str, start_line: int | None = None, end_line: int | None = None) -> str:
        p = _safe_path(path, self.root)
        if not p.exists():
            raise ToolError(f"File does not exist: {path}")

        text = p.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()

        if start_line is None and end_line is None:
            return text

        s = 1 if start_line is None else max(1, int(start_line))
        e = len(lines) if end_line is None else min(len(lines), int(end_line))
        if s > e:
            raise ToolError(f"Invalid line range: {s}..{e}")

        selected = lines[s - 1 : e]
        out = []
        for i, line in enumerate(selected, start=s):
            out.append(f"{i:4d}: {line}")
        return "\n".join(out)

    def search(self, query: str, root: str = ".", pattern: str = "**/*", max_results: int = 20) -> str:
        base = _safe_path(root, self.root)
        if not base.exists():
            raise ToolError(f"Directory does not exist: {root}")

        # regex if possible; otherwise literal substring
        try:
            rx = re.compile(query)
            use_regex = True
        except re.error:
            rx = None
            use_regex = False

        results: List[str] = []
        for p in base.glob(pattern):
            if not p.is_file():
                continue
            if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".pdf", ".zip"}:
                continue

            try:
                text = p.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue

            for i, line in enumerate(text.splitlines(), start=1):
                hit = (rx.search(line) is not None) if use_regex and rx else (query in line)
                if hit:
                    results.append(f"{p.relative_to(self.root)}:{i}: {line.strip()}")
                    if len(results) >= int(max_results):
                        return "\n".join(results)

        return "\n".join(results) if results else "(no matches)"

    def write_file(self, path: str, content: str, overwrite: bool = False) -> str:
        p = _safe_path(path, self.root)
        if p.exists() and not overwrite:
            raise ToolError(f"File exists (overwrite=false): {path}")

        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return f"Wrote {len(content)} chars to {p.relative_to(self.root)}"

    def edit_file(self, path: str, start_line: int, end_line: int, replacement: str) -> str:
        p = _safe_path(path, self.root)
        if not p.exists():
            raise ToolError(f"File does not exist: {path}")

        text = p.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()

        s = max(1, int(start_line))
        e = min(len(lines), int(end_line))
        if s > e:
            raise ToolError(f"Invalid line range: {s}..{e}")

        repl_lines = replacement.splitlines()
        new_lines = lines[: s - 1] + repl_lines + lines[e:]

        # preserve trailing newline if original had one
        out_text = "\n".join(new_lines)
        if text.endswith("\n"):
            out_text += "\n"

        p.write_text(out_text, encoding="utf-8")
        return f"Edited {p.relative_to(self.root)} lines {s}-{e} (replaced with {len(repl_lines)} lines)"
