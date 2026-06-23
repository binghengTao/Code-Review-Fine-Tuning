"""生成 CodeReview-FT 的 PT/SFT/DPO/ORPO/KTO 训练样本。

脚本用可控模板扩展出代码审核任务：PT 学习领域语境和规则解释，SFT 学习结构化
JSON 审核输出，DPO/ORPO/KTO 学习“好答案优于坏答案”的偏好。这里生成的是可提交
的训练数据样例和起步数据，真实项目可继续接入人工标注或真实代码审查记录扩充。
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ReviewTemplate:
    """一个可复用的代码审核问题模板。

    code_template/fixed_template 成对出现，既能生成 SFT 标准答案，也能生成 diff，
    让微调样本直接服务于“发现问题 + 给出补丁”的项目亮点。
    """
    issue_type: str
    risk: str
    title: str
    description: str
    suggestion: str
    language: str
    file_template: str
    code_template: str
    fixed_template: str


DOMAINS = [
    # 域名词用于把同一类问题扩展到不同业务语境，避免训练集只有重复文件名。
    "user", "account", "order", "admin", "report", "comment", "device", "message",
    "invoice", "project", "team", "file", "job", "task", "audit", "notice", "image",
    "ticket", "role", "cache", "webhook", "tenant", "upload", "search", "metric",
    "rule", "branch", "build", "release", "email", "scan", "backup", "trace", "cart",
    "coupon",
]


TEMPLATES = [
    # 模板覆盖安全、可靠性和 bug 三类常见代码审核目标，保证评测指标有类型差异。
    ReviewTemplate(
        "security", "high", "动态代码执行风险",
        "代码直接执行外部输入，攻击者可能构造任意表达式触发远程代码执行。",
        "移除 eval/exec，改为白名单映射或安全解析器。",
        "python", "services/{domain}_runner.py",
        "def run_{domain}_rule(payload):\n    expression = payload.get('expression')\n    return eval(expression)\n",
        "ALLOWED_RULES = {{'enabled': lambda: True}}\n\n"
        "def run_{domain}_rule(payload):\n    name = payload.get('expression')\n"
        "    if name not in ALLOWED_RULES:\n        raise ValueError('unsupported rule')\n"
        "    return ALLOWED_RULES[name]()\n",
    ),
    ReviewTemplate(
        "security", "high", "SQL 注入风险",
        "SQL 语句通过字符串拼接注入用户输入，可能被篡改查询语义。",
        "使用参数化查询，并对输入做类型或白名单校验。",
        "python", "repositories/{domain}_repository.py",
        "def load_{domain}(cursor, payload):\n"
        "    sql = f\"SELECT * FROM {domain}s WHERE name = '{{payload['name']}}'\"\n"
        "    cursor.execute(sql)\n    return cursor.fetchall()\n",
        "def load_{domain}(cursor, payload):\n"
        "    cursor.execute('SELECT * FROM {domain}s WHERE name = %s', (payload['name'],))\n"
        "    return cursor.fetchall()\n",
    ),
    ReviewTemplate(
        "security", "high", "硬编码密钥",
        "密钥写在源码中，容易通过仓库、日志或构建产物泄露。",
        "改用环境变量或密钥管理服务，并轮换已经暴露的密钥。",
        "python", "config/{domain}_settings.py",
        "API_TOKEN = 'demo-{domain}-token'\n\ndef get_{domain}_token():\n    return API_TOKEN\n",
        "import os\n\n"
        "def get_{domain}_token():\n    token = os.getenv('{DOMAIN}_API_TOKEN')\n"
        "    if not token:\n        raise RuntimeError('missing {DOMAIN}_API_TOKEN')\n"
        "    return token\n",
    ),
    ReviewTemplate(
        "security", "high", "命令注入风险",
        "shell=True 会让外部输入被 shell 解释，可能拼接出非预期命令。",
        "使用参数列表调用 subprocess，并校验参数白名单。",
        "python", "jobs/{domain}_job.py",
        "import subprocess\n\n"
        "def archive_{domain}(payload):\n    cmd = 'tar -czf out.tgz ' + payload['path']\n"
        "    return subprocess.run(cmd, shell=True)\n",
        "import subprocess\n\n"
        "def archive_{domain}(payload):\n    path = payload['path']\n"
        "    return subprocess.run(['tar', '-czf', 'out.tgz', path], check=True)\n",
    ),
    ReviewTemplate(
        "bug", "medium", "除法缺少零值保护",
        "除法前没有校验除数，输入为 0 时会触发运行时异常。",
        "在除法前校验除数，并给出清晰的业务异常。",
        "python", "domain/{domain}_metrics.py",
        "def calc_{domain}_ratio(total, count):\n    return total / count\n",
        "def calc_{domain}_ratio(total, count):\n    if count == 0:\n"
        "        raise ValueError('count must not be zero')\n    return total / count\n",
    ),
    ReviewTemplate(
        "reliability", "medium", "异常捕获过宽",
        "捕获所有异常并静默忽略，会隐藏真实生产故障。",
        "只捕获明确异常类型，至少记录上下文日志并返回可观测状态。",
        "python", "workers/{domain}_worker.py",
        "def sync_{domain}(client, payload):\n    try:\n        return client.send(payload)\n"
        "    except Exception:\n        return None\n",
        "import logging\n\nlogger = logging.getLogger(__name__)\n\n"
        "def sync_{domain}(client, payload):\n    try:\n        return client.send(payload)\n"
        "    except TimeoutError as exc:\n        logger.warning('sync timeout: %s', exc)\n        return None\n",
    ),
    ReviewTemplate(
        "security", "high", "前端 XSS 风险",
        "页面直接写入用户可控 HTML，可能执行恶意脚本。",
        "使用文本渲染或可信 sanitizer，不要直接写入 innerHTML。",
        "typescript", "frontend/{domain}_card.ts",
        "export function render{Domain}(el: HTMLElement, payload: any) {{\n  el.innerHTML = payload.html\n}}\n",
        "export function render{Domain}(el: HTMLElement, payload: any) {{\n  el.textContent = payload.html\n}}\n",
    ),
    ReviewTemplate(
        "security", "high", "JavaScript 动态执行风险",
        "Function/eval 执行外部输入会扩大攻击面。",
        "改为枚举动作映射，禁止把用户输入当成代码执行。",
        "typescript", "frontend/{domain}_actions.ts",
        "export function run{Domain}Action(source: string) {{\n  return new Function(source)()\n}}\n",
        "const ACTIONS: Record<string, () => unknown> = {{ ping: () => true }}\n\n"
        "export function run{Domain}Action(name: string) {{\n  const action = ACTIONS[name]\n"
        "  if (!action) throw new Error('unsupported action')\n  return action()\n}}\n",
    ),
    ReviewTemplate(
        "reliability", "medium", "网络请求缺少超时",
        "外部请求没有超时控制，可能导致线程或连接长期占用。",
        "设置超时和失败重试上限，并暴露错误信息。",
        "python", "clients/{domain}_client.py",
        "import requests\n\n"
        "def fetch_{domain}(url):\n    return requests.get(url).json()\n",
        "import requests\n\n"
        "def fetch_{domain}(url):\n    response = requests.get(url, timeout=5)\n"
        "    response.raise_for_status()\n    return response.json()\n",
    ),
    ReviewTemplate(
        "bug", "medium", "空值未校验",
        "代码直接访问可能为空的对象字段，容易触发空指针或 KeyError。",
        "在访问前校验对象存在性，并为缺失字段提供明确错误。",
        "python", "services/{domain}_service.py",
        "def get_{domain}_owner(payload):\n    return payload['owner']['name'].strip()\n",
        "def get_{domain}_owner(payload):\n    owner = payload.get('owner')\n"
        "    if not owner or not owner.get('name'):\n        raise ValueError('owner.name is required')\n"
        "    return owner['name'].strip()\n",
    ),
    ReviewTemplate(
        "security", "high", "Vue v-html XSS 风险",
        "v-html 渲染用户内容时会把 HTML 当作可信内容执行。",
        "改为普通文本插值，或在服务端和前端同时做可信消毒。",
        "vue", "frontend/{domain}-panel.vue",
        "<template>\n  <article v-html=\"payload.content\"></article>\n</template>\n",
        "<template>\n  <article>{{ payload.content }}</article>\n</template>\n",
    ),
    ReviewTemplate(
        "security", "high", "Java SQL 注入风险",
        "Java 查询使用字符串拼接用户输入，可能被注入额外 SQL。",
        "使用 PreparedStatement 绑定参数。",
        "java", "src/main/java/{Domain}Repository.java",
        "String sql = \"SELECT * FROM {domain} WHERE name='\" + name + \"'\";\n"
        "return statement.executeQuery(sql);\n",
        "PreparedStatement ps = conn.prepareStatement(\"SELECT * FROM {domain} WHERE name=?\");\n"
        "ps.setString(1, name);\nreturn ps.executeQuery();\n",
    ),
]


def render(template: str, domain: str) -> str:
    """把模板中的 domain/Domain/DOMAIN 占位符渲染成具体业务名称。"""
    return template.format(domain=domain, Domain=domain.title().replace("_", ""), DOMAIN=domain.upper())


def diff(file_path: str, before: str, after: str) -> str:
    """为模板样本生成统一格式 diff，供 SFT 直接学习补丁输出。"""
    body = ["--- a/" + file_path, "+++ b/" + file_path, "@@ -1 +1 @@"]
    body.extend("-" + line for line in before.splitlines())
    body.extend("+" + line for line in after.splitlines())
    return "\n".join(body) + "\n"


def instruction(file_path: str, language: str, code: str) -> str:
    """构造 human prompt，强制要求模型返回项目约定的结构化 JSON。"""
    return (
        "你是一名资深代码审核工程师。请审核下面的代码，只返回结构化 JSON，"
        "字段必须包含 summary、issues、file、line、risk、type、title、description、suggestion、diff_patch。"
    ) + f"\n\n文件: {file_path}\n语言: {language}\n```{language}\n{code}\n```"


def answer(template: ReviewTemplate, file_path: str, patch: str) -> str:
    """生成 chosen/SFT 标准答案：真实问题、风险等级、建议和 diff_patch 都齐全。"""
    payload = {
        "summary": f"发现 1 个问题：{template.title}，风险等级为 {template.risk}。",
        "issues": [
            {
                "file": file_path,
                "line": 1,
                "risk": template.risk,
                "type": template.issue_type,
                "title": template.title,
                "description": template.description,
                "suggestion": template.suggestion,
                "diff_patch": patch,
            }
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def rejected_answer(template: ReviewTemplate) -> str:
    """生成偏好学习的 rejected 答案。

    坏答案故意漏掉真实风险或给出泛泛建议，用于训练模型偏向可定位、可解释、
    可修复的审查结果。
    """
    payload = {
        "summary": "代码整体没有明显问题。",
        "issues": [
            {
                "file": "unknown",
                "line": 1,
                "risk": "low",
                "type": "style",
                "title": "建议优化",
                "description": "回答没有定位真实风险，也没有解释触发条件。",
                "suggestion": "建议重构代码。",
                "diff_patch": None,
            }
        ],
    }
    if template.issue_type == "security":
        payload["summary"] = "没有发现安全风险。"
    return json.dumps(payload, ensure_ascii=False, indent=2)


def write_jsonl(path: Path, rows: list[dict]) -> None:
    """以 UTF-8 JSONL 写入数据，保持 LLaMA-Factory 可直接读取。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def build_rows(dpo_stride: int) -> dict[str, list[dict]]:
    """从模板批量构造五类微调数据。

    dpo_stride 控制偏好样本采样密度：SFT 可以覆盖全部样本，偏好训练成本更高，
    因此只抽取一部分构造 DPO/ORPO/KTO。
    """
    rows = {"pt": [], "sft": [], "dpo": [], "orpo": [], "kto": [], "rules": []}
    index = 0
    for template in TEMPLATES:
        rows["rules"].append(
            {
                "type": template.issue_type,
                "risk": template.risk,
                "title": template.title,
                "description": template.description,
                "suggestion": template.suggestion,
            }
        )
        for domain in DOMAINS:
            file_path = render(template.file_template, domain)
            code = render(template.code_template, domain)
            fixed = render(template.fixed_template, domain)
            prompt = instruction(file_path, template.language, code)
            chosen = answer(template, file_path, diff(file_path, code, fixed))
            rejected = rejected_answer(template)
            rows["pt"].append(
                # PT 数据是纯文本语料，目标是让模型熟悉代码审查规则、风险表达和修复语境。
                {
                    "text": (
                        f"代码审核规则：{template.title}。风险等级：{template.risk}。"
                        f"问题说明：{template.description}。修复原则：{template.suggestion}\n"
                        f"示例文件：{file_path}\n{code}\n推荐修复：\n{fixed}"
                    )
                }
            )
            rows["sft"].append(
                # SFT 使用 ShareGPT conversations，直接训练“输入代码 -> 输出审核 JSON”。
                {
                    "conversations": [
                        {"from": "human", "value": prompt},
                        {"from": "gpt", "value": chosen},
                    ]
                }
            )
            if index % dpo_stride == 0:
                # DPO/ORPO 复用 chosen/rejected；KTO 转成带布尔标签的正负样本。
                pair = {"instruction": prompt, "input": "", "chosen": chosen, "rejected": rejected}
                rows["dpo"].append(pair)
                rows["orpo"].append(pair)
                rows["kto"].append({"instruction": prompt, "input": "", "output": chosen, "kto_tag": True})
                rows["kto"].append({"instruction": prompt, "input": "", "output": rejected, "kto_tag": False})
            index += 1
    return rows


def main() -> None:
    """命令行入口：生成 processed 数据和少量 samples，供训练与文档展示使用。"""
    parser = argparse.ArgumentParser(description="Generate PT/SFT/DPO/ORPO/KTO data for CodeReview-FT.")
    parser.add_argument("--data-dir", type=Path, default=Path("finetune/data"))
    parser.add_argument("--dpo-stride", type=int, default=3)
    args = parser.parse_args()

    rows = build_rows(args.dpo_stride)
    write_jsonl(args.data_dir / "raw" / "rule_catalog.jsonl", rows["rules"])
    write_jsonl(args.data_dir / "processed" / "pt_corpus.jsonl", rows["pt"])
    write_jsonl(args.data_dir / "processed" / "sft_train.jsonl", rows["sft"])
    write_jsonl(args.data_dir / "processed" / "dpo_train.jsonl", rows["dpo"])
    write_jsonl(args.data_dir / "processed" / "orpo_train.jsonl", rows["orpo"])
    write_jsonl(args.data_dir / "processed" / "kto_train.jsonl", rows["kto"])
    write_jsonl(args.data_dir / "samples" / "sft_sample.jsonl", rows["sft"][:4])
    write_jsonl(args.data_dir / "samples" / "preference_sample.jsonl", rows["dpo"][:4])
    print(f"PT records: {len(rows['pt'])}")
    print(f"SFT records: {len(rows['sft'])}")
    print(f"DPO records: {len(rows['dpo'])}")
    print(f"ORPO records: {len(rows['orpo'])}")
    print(f"KTO records: {len(rows['kto'])}")


if __name__ == "__main__":
    main()
