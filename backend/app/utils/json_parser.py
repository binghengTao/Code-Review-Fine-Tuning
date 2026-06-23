"""模型 JSON 输出解析工具。

LLM 有时会把 JSON 包在 Markdown fence 中，或者在前后追加解释文本。这里做宽松提取，
但只返回 dict，避免后续审核 schema 接收数组、字符串等不符合契约的数据。
"""

from __future__ import annotations

import json
import re
from typing import Any


def extract_json_object(text: str) -> dict[str, Any] | None:
    """从模型文本中提取第一个可解析 JSON 对象，失败时返回 None。"""
    if not text:
        return None
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, flags=re.DOTALL)
    candidates = [fenced.group(1)] if fenced else []
    first = text.find("{")
    last = text.rfind("}")
    if first != -1 and last != -1 and last > first:
        candidates.append(text[first : last + 1])
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            continue
    return None
