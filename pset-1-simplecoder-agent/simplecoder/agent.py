from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Union

import litellm

from simplecoder.tools import Tools, ToolError, tool_schemas
from simplecoder.permissions import Permissions
from simplecoder.planner import Planner, Subtask
from simplecoder.rag import CodeRAG
from simplecoder.context import ContextManager


def _extract_json_object(text: Union[str, dict, list, None]) -> Optional[dict]:
    """
    We require the LLM to output a single JSON object.
    Gemini/LiteLLM sometimes returns already-parsed objects; handle those.
    Otherwise try strict parse; otherwise find the first {...} block.
    """
    if text is None:
        return None

    # If provider already returned a parsed JSON object
    if isinstance(text, dict):
        return text
    if isinstance(text, list):
        # If it's a list, try to find first dict
        for item in text:
            if isinstance(item, dict):
                return item
        return None

    # Now handle string
    assert isinstance(text, str)

    s = text.strip()

    # Remove common wrappers if any model adds them (shouldn't, but defensive)
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\n?", "", s)
        s = re.sub(r"\n?```$", "", s).strip()

    try:
        return json.loads(s)
    except Exception:
        pass

    m = re.search(r"\{.*\}", s, flags=re.DOTALL)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


@dataclass
class Agent:
    """
    SimpleCoder main agent logic.

    Required by main.py:
      Agent(model=..., max_iterations=..., verbose=..., use_planning=..., use_rag=..., rag_embedder=..., rag_index_pattern=...)
      agent.run(task) -> str
    """
    model: str = "gemini/gemini-3-flash-preview"
    max_iterations: int = 10
    verbose: bool = False
    use_planning: bool = False
    use_rag: bool = False
    rag_embedder: str = "gemini/gemini-embedding-001"
    rag_index_pattern: str = "**/*.py"

    def __post_init__(self):
        self.tools = Tools()
        self.perms = Permissions(persist=True)
        self.ctx = ContextManager(
            max_tokens=12000,
            keep_last_k=6,
            summary_model=self.model,
        )
        self.planner = Planner(self.model)
        self.rag = CodeRAG(
            embedder_model=self.rag_embedder,
            index_pattern=self.rag_index_pattern,
            top_k=6,
        )

    def run(self, task: str) -> str:
        """
        Run a ReAct loop.
        Returns a markdown string for Rich to render.
        """
        self.ctx.add("user", task)

        subtasks: List[Subtask] = []
        if self.use_planning:
            subtasks = self.planner.plan(task)

        for it in range(self.max_iterations):
            current = self._next_subtask(subtasks)

            rag_context = ""
            if self.use_rag:
                rag_context = self._build_rag_context(task, current.task if current else None)

            system_prompt = self._build_system_prompt(rag_context, subtasks, current)
            messages = [{"role": "system", "content": system_prompt}] + self.ctx.get()

            # Call LLM
            try:
                resp = litellm.completion(
                    model=self.model,
                    messages=messages,
                    temperature=0.0,
                    # Strongly encourage strict JSON object output across providers
                    response_format={"type": "json_object"},
                )
                msg = resp["choices"][0]["message"]
                content = msg.get("content")
            except Exception as e:
                return (
                    "⚠️ **LLM API call failed.**\n\n"
                    "If you're using Gemini, set:\n"
                    "`export GEMINI_API_KEY=\"...\"`\n\n"
                    f"Error: `{type(e).__name__}: {e}`"
                )

            action_obj = _extract_json_object(content)
            if action_obj is None:
                # Store raw output and stop (format contract violated)
                self.ctx.add("assistant", str(content))
                return (
                    "⚠️ Model did not return valid JSON for an action.\n\n"
                    "Try again (or lower temperature) and ensure the model follows the JSON schema."
                )

            # If model returns final, we're done
            if "final" in action_obj:
                final_text = str(action_obj["final"])
                self.ctx.add("assistant", final_text)
                if current:
                    current.done = True
                return final_text

            # Otherwise, execute a tool
            action = action_obj.get("action", {})
            tool_name = action.get("name")
            tool_args = action.get("args", {}) or {}

            if not tool_name:
                self.ctx.add("assistant", json.dumps(action_obj, ensure_ascii=False))
                return "⚠️ Missing `action.name` in JSON."

            observation = self._execute_tool(tool_name, tool_args)

            # Add tool result back into context
            self.ctx.add("assistant", json.dumps({"observation": observation}, ensure_ascii=False))

            # Optional: add visible progress in verbose mode
            if self.verbose:
                self.ctx.add("assistant", f"(debug) Iteration {it+1}/{self.max_iterations} ran tool `{tool_name}`.")

        return "⏳ Reached max iterations without finishing. Try increasing --max-iterations or refine the task."

    def _next_subtask(self, subtasks: List[Subtask]) -> Optional[Subtask]:
        for s in subtasks:
            if not s.done:
                return s
        return None

    def _build_rag_context(self, task: str, subtask: str | None) -> str:
        query = task if not subtask else f"{task}\n{subtask}"
        try:
            self.rag.build_or_load()
            chunks = self.rag.query(query, top_k=6)
        except Exception as e:
            return f"(RAG unavailable: {type(e).__name__}: {e})"

        if not chunks:
            return "(RAG found no relevant code.)"

        parts = []
        for c in chunks:
            parts.append(
                f"### {c.path}:{c.start_line}-{c.end_line} — {c.symbol}\n"
                f"```python\n{c.text}\n```"
            )
        return "\n\n".join(parts)

    def _build_system_prompt(
        self,
        rag_context: str,
        subtasks: List[Subtask],
        current: Optional[Subtask],
    ) -> str:
        tools_desc = "\n".join(
            [f"- {t.name}: {t.description} args={t.args_schema}" for t in tool_schemas()]
        )

        plan_text = ""
        if self.use_planning and subtasks:
            lines = []
            for s in subtasks:
                mark = "✅" if s.done else "⬜"
                lines.append(f"{mark} ({s.id}) {s.task}")
            plan_text = "Current plan:\n" + "\n".join(lines)

        subtask_text = f"Current subtask: ({current.id}) {current.task}" if current else ""

        return f"""
You are SimpleCoder, a CLI coding agent.

CRITICAL FORMAT RULES (must follow exactly):
- Output MUST be a single JSON object and NOTHING else.
- Do NOT include markdown, code fences, backticks, or extra commentary.
- Your JSON MUST be either:
  (A) A tool call:
      {{
        "action": {{
          "name": "tool_name",
          "args": {{ ... }}
        }}
      }}
  (B) A final response:
      {{
        "final": "markdown response to user"
      }}

Tool-use rules:
- Use tools to inspect and modify files.
- Never claim you changed files unless you called write_file/edit_file.
- Prefer small, incremental steps.
- If you need to write/edit a file, do it via tools.

Available tools:
{tools_desc}

{plan_text}
{subtask_text}

Retrieved context (RAG):
{rag_context if rag_context else "(RAG disabled)"}
""".strip()

    def _execute_tool(self, name: str, args: Dict[str, Any]) -> str:
        try:
            if name == "list_files":
                return self.tools.list_files(
                    root=args.get("root", "."),
                    pattern=args.get("pattern"),
                    recursive=bool(args.get("recursive", True)),
                )

            if name == "read_file":
                return self.tools.read_file(
                    path=args["path"],
                    start_line=args.get("start_line"),
                    end_line=args.get("end_line"),
                )

            if name == "search":
                return self.tools.search(
                    query=args["query"],
                    root=args.get("root", "."),
                    pattern=args.get("pattern", "**/*"),
                    max_results=int(args.get("max_results", 20)),
                )

            if name == "write_file":
                path = args["path"]
                if not self.perms.request_write(path):
                    return (
                        f"Permission denied for write_file('{path}').\n"
                        "Tip: set `export SIMPLECODER_ALLOW_WRITE=1` for demo, "
                        "or approve interactively."
                    )
                return self.tools.write_file(
                    path=path,
                    content=str(args.get("content", "")),
                    overwrite=bool(args.get("overwrite", False)),
                )

            if name == "edit_file":
                path = args["path"]
                if not self.perms.request_write(path):
                    return (
                        f"Permission denied for edit_file('{path}').\n"
                        "Tip: set `export SIMPLECODER_ALLOW_WRITE=1` for demo, "
                        "or approve interactively."
                    )
                return self.tools.edit_file(
                    path=path,
                    start_line=int(args["start_line"]),
                    end_line=int(args["end_line"]),
                    replacement=str(args.get("replacement", "")),
                )

            return f"Unknown tool: {name}"

        except KeyError as e:
            return f"Tool arg missing: {e}"
        except ToolError as e:
            return f"Tool error: {e}"
        except Exception as e:
            return f"Tool crashed: {type(e).__name__}: {e}"
