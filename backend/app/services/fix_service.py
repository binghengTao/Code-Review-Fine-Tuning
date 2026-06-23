"""自动修复与 diff 生成服务。

当前项目只实现少量高置信度修复模板，目标是演示“审核问题 -> 可读 diff”的闭环，
而不是让模型任意改写用户代码。无法安全处理的场景会返回中文说明，避免空 diff
被误解成系统故障。
"""

from __future__ import annotations

import re

from app.schemas import DiffOut, FixFileIn, FixIssueIn
from app.utils.diff import unified_diff


class FixService:
    """根据审核 issue 或用户指令生成标准 unified diff。"""

    def fix_issue(self, payload: FixIssueIn) -> DiffOut:
        """针对单个审核问题尝试应用确定性修复模板。"""
        fixed = self._apply_known_fix(payload.original_code, payload.issue.title, payload.issue.line)
        diff_patch = unified_diff(payload.issue.file, payload.original_code, fixed)
        message = None
        if not diff_patch:
            message = "暂不支持自动修复该问题，请根据审核建议手动修改。"
        return DiffOut(
            file_path=payload.issue.file,
            diff_patch=diff_patch,
            fixed_code=fixed,
            message=message,
        )

    def fix_file(self, payload: FixFileIn) -> DiffOut:
        """根据用户自然语言指令修复整文件。

        目前只识别除法零值保护这类确定性改法；如果指令过泛，返回明确中文提示，
        让前端可以引导用户补充更具体的修复目标。
        """
        fixed = payload.content
        instruction = payload.instruction.lower()
        if any(keyword in instruction for keyword in ("division", "zero", "除法", "除数", "零")):
            for index, line in enumerate(payload.content.splitlines(), start=1):
                if re.search(r"return\s+\w+\s*/\s*\w+", line):
                    fixed = self._guard_division(payload.content, index)
                    break
        diff_patch = unified_diff(payload.file_path, payload.content, fixed)
        return DiffOut(
            file_path=payload.file_path,
            diff_patch=diff_patch,
            fixed_code=fixed,
            message=None if diff_patch else "暂不支持自动修复该文件，请补充更具体的修复指令。",
        )

    def _apply_known_fix(self, content: str, title: str, line: int) -> str:
        """把 issue 标题映射到受控修复器，避免根据标题做危险的自由改写。"""
        title_lower = title.lower()
        if any(keyword in title_lower for keyword in ("division", "zero", "除法", "除数", "零")):
            return self._guard_division(content, line)
        return content

    def _guard_division(self, content: str, line_number: int) -> str:
        # 这个修复器故意收窄到 return a / b 形式：能覆盖演示样本，同时避免对复杂
        # 表达式做不可靠重写。真实项目里应交给 AST/测试验证后的补丁流程。
        lines = content.splitlines()
        if line_number < 1 or line_number > len(lines):
            return content
        target = lines[line_number - 1]
        match = re.search(r"return\s+(\w+)\s*/\s*(\w+)", target)
        if not match:
            return content
        divisor = match.group(2)
        indent = target[: len(target) - len(target.lstrip())]
        guard = [
            f"{indent}if {divisor} == 0:",
            f"{indent}    raise ValueError(\"除数不能为0\")",
        ]
        return "\n".join(lines[: line_number - 1] + guard + lines[line_number - 1 :])


fix_service = FixService()
