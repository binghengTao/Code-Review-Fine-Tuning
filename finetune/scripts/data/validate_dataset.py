"""微调数据格式门禁。

训练前必须先跑这个脚本，确保 PT/SFT/DPO/ORPO/KTO 数据都满足 LLaMA-Factory 预期，
并且结构化审核答案包含项目需要的 summary/issues/diff_patch 等字段。它不会判断
答案质量，只负责防止格式错误把云 GPU 时间浪费在启动后报错上。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


REQUIRED_ISSUE_FIELDS = {
    # 与后端 ReviewIssueOut 保持一致，确保微调后的模型学到同一套输出契约。
    "file",
    "line",
    "risk",
    "type",
    "title",
    "description",
    "suggestion",
    "diff_patch",
}


def read_jsonl(path: Path) -> list[dict]:
    """读取 JSONL 并报告精确行号，方便快速定位坏样本。"""
    rows = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{line_no} JSON 解析失败: {exc}") from exc
    return rows


def validate_review_json(text: str, source: str) -> None:
    """校验模型答案是否是项目要求的结构化代码审核 JSON。"""
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{source} 回答必须是可解析 JSON: {exc}") from exc
    if not isinstance(payload.get("summary"), str) or not payload["summary"].strip():
        raise ValueError(f"{source} 缺少 summary")
    issues = payload.get("issues")
    if not isinstance(issues, list):
        raise ValueError(f"{source} issues 必须是数组")
    for issue in issues:
        if not isinstance(issue, dict):
            raise ValueError(f"{source} issue 必须是对象")
        missing = REQUIRED_ISSUE_FIELDS - set(issue)
        if missing:
            raise ValueError(f"{source} issue 缺少字段: {', '.join(sorted(missing))}")
        if issue["risk"] not in {"high", "medium", "low"}:
            raise ValueError(f"{source} risk 必须是 high/medium/low")


def validate_pt(path: Path, min_count: int) -> int:
    """校验 PT 领域语料：只要求 text 存在且有足够信息量。"""
    rows = read_jsonl(path)
    for index, row in enumerate(rows, start=1):
        if not isinstance(row.get("text"), str) or len(row["text"]) < 40:
            raise ValueError(f"{path}:{index} text 过短或缺失")
    if len(rows) < min_count:
        raise SystemExit(f"PT 数据不足: {len(rows)} < {min_count}")
    return len(rows)


def validate_sft(path: Path, min_count: int) -> int:
    """校验 SFT ShareGPT 数据，并检查 gpt 回答的审核 JSON。"""
    rows = read_jsonl(path)
    for index, row in enumerate(rows, start=1):
        conversations = row.get("conversations")
        if not isinstance(conversations, list) or len(conversations) < 2:
            raise ValueError(f"{path}:{index} conversations 至少需要 human/gpt 两轮")
        roles = {message.get("from") for message in conversations}
        if "human" not in roles or "gpt" not in roles:
            raise ValueError(f"{path}:{index} conversations 需要包含 human 和 gpt")
        answer = next(message.get("value") for message in conversations if message.get("from") == "gpt")
        validate_review_json(answer, f"{path}:{index}")
    if len(rows) < min_count:
        raise SystemExit(f"SFT 数据不足: {len(rows)} < {min_count}")
    return len(rows)


def validate_preference(path: Path, min_count: int) -> int:
    """校验 DPO/ORPO 偏好对，chosen 和 rejected 都必须是合法审核 JSON。"""
    rows = read_jsonl(path)
    for index, row in enumerate(rows, start=1):
        for key in ("instruction", "chosen", "rejected"):
            if not row.get(key):
                raise ValueError(f"{path}:{index} 缺少字段 {key}")
        validate_review_json(row["chosen"], f"{path}:{index}:chosen")
        validate_review_json(row["rejected"], f"{path}:{index}:rejected")
    if len(rows) < min_count:
        raise SystemExit(f"偏好数据不足: {path} {len(rows)} < {min_count}")
    return len(rows)


def validate_kto(path: Path, min_count: int) -> int:
    """校验 KTO 二分类偏好数据，要求同时存在正例和负例。"""
    rows = read_jsonl(path)
    labels = set()
    for index, row in enumerate(rows, start=1):
        for key in ("instruction", "output", "kto_tag"):
            if key not in row:
                raise ValueError(f"{path}:{index} 缺少字段 {key}")
        if not isinstance(row["kto_tag"], bool):
            raise ValueError(f"{path}:{index} kto_tag 必须是布尔值")
        labels.add(row["kto_tag"])
        validate_review_json(row["output"], f"{path}:{index}:output")
    if labels != {False, True}:
        raise ValueError(f"{path} 必须同时包含正例和负例")
    if len(rows) < min_count:
        raise SystemExit(f"KTO 数据不足: {len(rows)} < {min_count}")
    return len(rows)


def main() -> None:
    """统一校验 processed 下所有训练阶段数据。"""
    parser = argparse.ArgumentParser(description="校验 CodeReview-FT 微调数据格式。")
    parser.add_argument("--data-dir", type=Path, default=Path("finetune/data"))
    parser.add_argument("--min-pt", type=int, default=300)
    parser.add_argument("--min-sft", type=int, default=300)
    parser.add_argument("--min-dpo", type=int, default=100)
    parser.add_argument("--min-orpo", type=int, default=100)
    parser.add_argument("--min-kto", type=int, default=200)
    args = parser.parse_args()

    processed = args.data_dir / "processed"
    counts = {
        "PT": validate_pt(processed / "pt_corpus.jsonl", args.min_pt),
        "SFT": validate_sft(processed / "sft_train.jsonl", args.min_sft),
        "DPO": validate_preference(processed / "dpo_train.jsonl", args.min_dpo),
        "ORPO": validate_preference(processed / "orpo_train.jsonl", args.min_orpo),
        "KTO": validate_kto(processed / "kto_train.jsonl", args.min_kto),
    }
    for name, count in counts.items():
        print(f"{name} 数据: {count} 条")
    print("数据格式校验通过")


if __name__ == "__main__":
    main()
