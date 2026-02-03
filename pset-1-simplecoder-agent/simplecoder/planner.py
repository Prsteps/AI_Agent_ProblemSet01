from __future__ import annotations

import json
from dataclasses import dataclass
from typing import List

import litellm


@dataclass
class Subtask:
    id: int
    task: str
    done: bool = False


class Planner:
    """
    Task planning and decomposition.

    - Primary: ask LLM to output JSON list of subtasks.
    - Fallback: heuristic plan (no API key needed).
    """

    def __init__(self, model: str):
        self.model = model

    def plan(self, task_description: str) -> List[Subtask]:
        try:
            resp = litellm.completion(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Decompose the user's software task into 5-8 concrete subtasks.\n"
                            "Output ONLY valid JSON: a list of objects with fields {id:int, task:str}.\n"
                            "No markdown, no commentary."
                        ),
                    },
                    {"role": "user", "content": task_description},
                ],
                temperature=0.2,
            )
            content = resp["choices"][0]["message"]["content"].strip()
            j = self._extract_json_list(content)
            items = json.loads(j)

            subtasks: List[Subtask] = []
            for it in items:
                subtasks.append(Subtask(id=int(it["id"]), task=str(it["task"]), done=False))
            # basic sanity
            if len(subtasks) == 0:
                return self._fallback(task_description)
            return subtasks
        except Exception:
            return self._fallback(task_description)

    def _fallback(self, task_description: str) -> List[Subtask]:
        # Generic plan that works for most demos (text adventure, web server, etc.)
        base = [
            "Inspect repository structure and identify relevant files.",
            "Decide the minimal file/module structure to implement the task.",
            "Implement core functionality in small steps.",
            "Add error handling / edge cases and improve UX.",
            "Write or update README with how to run and test.",
        ]
        return [Subtask(id=i + 1, task=t) for i, t in enumerate(base)]

    def _extract_json_list(self, text: str) -> str:
        # Find first '[' ... last ']'
        a = text.find("[")
        b = text.rfind("]")
        if a != -1 and b != -1 and b > a:
            return text[a : b + 1]
        return text
