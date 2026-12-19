"""Normalize a clarifying question the chat UI can answer."""
from __future__ import annotations

from typing import Any, Dict, List

ASK_USER_TOOL_NAME = "ask_user"
QUESTION_REQUIRED = "QUESTION_REQUIRED"
MAX_QUESTIONS = 4
MAX_OPTIONS = 8
MAX_PROMPT_CHARS = 400
MAX_LABEL_CHARS = 80


def _clip(value: Any, limit: int) -> str:
    text = str(value or "").strip()
    if len(text) > limit:
        return text[: limit - 1] + "…"
    return text


def normalize_ask_user_args(args: Any) -> Dict[str, Any]:
    payload = args if isinstance(args, dict) else {}
    title = _clip(payload.get("title") or payload.get("prompt") or "", MAX_PROMPT_CHARS)
    raw_questions = payload.get("questions")
    questions: List[Dict[str, Any]] = []
    if isinstance(raw_questions, list):
        for index, raw in enumerate(raw_questions[:MAX_QUESTIONS]):
            if not isinstance(raw, dict):
                continue
            prompt = _clip(raw.get("prompt") or raw.get("question") or "", MAX_PROMPT_CHARS)
            if not prompt:
                continue
            options: List[Dict[str, str]] = []
            for opt_index, option in enumerate(list(raw.get("options") or [])[:MAX_OPTIONS]):
                if isinstance(option, dict):
                    label = _clip(option.get("label") or option.get("text") or "", MAX_LABEL_CHARS)
                    opt_id = _clip(option.get("id") or f"opt_{opt_index + 1}", 40)
                else:
                    label = _clip(option, MAX_LABEL_CHARS)
                    opt_id = f"opt_{opt_index + 1}"
                if label:
                    options.append({"id": opt_id or f"opt_{opt_index + 1}", "label": label})
            questions.append(
                {
                    "id": _clip(raw.get("id") or f"q_{index + 1}", 40) or f"q_{index + 1}",
                    "prompt": prompt,
                    "options": options,
                    "allow_multiple": bool(raw.get("allow_multiple") or raw.get("allowMultiple")),
                }
            )
    if not questions and title:
        questions.append(
            {
                "id": "q_1",
                "prompt": title,
                "options": [],
                "allow_multiple": False,
            }
        )
    if not title and questions:
        title = questions[0]["prompt"]
    if not questions:
        raise ValueError("QUESTION_REQUIRED")
    return {"title": title, "questions": questions}


def question_required_result(question: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "error": QUESTION_REQUIRED,
        "question": question,
        "message": "Wait for the user to answer in the chat UI.",
    }


def is_question_required_result(result: Any) -> bool:
    if not isinstance(result, dict):
        return False
    if result.get("error") == QUESTION_REQUIRED:
        return True
    nested = result.get("result")
    return isinstance(nested, dict) and nested.get("error") == QUESTION_REQUIRED
