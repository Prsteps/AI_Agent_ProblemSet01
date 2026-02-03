from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Dict

import litellm


def approx_tokens(text: str) -> int:
    # safer heuristic: 1 token ~ 3.5 chars (slightly smaller divisor => earlier compact)
    return max(1, int(len(text) / 3.5))


@dataclass
class ContextManager:
    """
    Manage conversation context to avoid exceeding model context window.

    Strategy:
    - Track approximate token usage.
    - If above max_tokens, summarize oldest messages while keeping last K intact.
    - Summary is inserted as a single system message.
    """

    max_tokens: int = 12000
    keep_last_k: int = 6
    summary_model: str = "gemini/gemini-3-flash-preview"

    messages: List[Dict[str, str]] = field(default_factory=list)

    def add(self, role: str, content: str) -> None:
        self.messages.append({"role": role, "content": content})
        self._maybe_compact()

    def get(self) -> List[Dict[str, str]]:
        return list(self.messages)

    def total_tokens(self) -> int:
        return sum(approx_tokens(m["content"]) for m in self.messages)

    def _maybe_compact(self) -> None:
        total = self.total_tokens()

        # if under budget, do nothing
        if total <= self.max_tokens:
            return

        # need enough history to summarize meaningfully
        if len(self.messages) <= self.keep_last_k:
            return
        if len(self.messages) == self.keep_last_k + 1:
            # still can summarize the first message; allow it
            pass

        # summarize everything except last K messages
        head = self.messages[:-self.keep_last_k] if self.keep_last_k > 0 else self.messages
        tail = self.messages[-self.keep_last_k :] if self.keep_last_k > 0 else []

        head_text = "\n\n".join([f"{m['role'].upper()}: {m['content']}" for m in head])

        summary = self._summarize(head_text)

        self.messages = [{"role": "system", "content": f"Conversation summary so far:\n{summary}"}] + tail

    def _summarize(self, text: str) -> str:
        """
        Try LLM summarization. If unavailable (no API key), do a simple truncation-based summary.
        """
        try:
            resp = litellm.completion(
                model=self.summary_model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Summarize the conversation history concisely. "
                            "Preserve: decisions made, files touched, remaining TODOs, and constraints."
                        ),
                    },
                    {"role": "user", "content": text},
                ],
                temperature=0.2,
            )
            return resp["choices"][0]["message"]["content"].strip()
        except Exception:
            # fallback: keep the tail of the head
            return text[-2000:].strip()
