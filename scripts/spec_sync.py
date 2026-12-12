"""规格与进度同步工具（状态即目录）。

用法：
    python scripts/spec_sync.py --write   # 生成 spec/README.md
    python scripts/spec_sync.py --check   # 校验目录结构与索引是否同步
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

SPEC_PATTERN = re.compile(r"^(\d{3})-(.+)\.md$")
PLAN_PATTERN = re.compile(r"^(\d{3})-(.+)\.plan\.md$")
CHECKBOX_PATTERN = re.compile(r"^\s*-\s*\[([ xX])\]\s+")
STATUS_WORDS = ("planned", "developing", "implemented", "discarded")
LEGACY_SPECS_WITHOUT_PLAN = {1, 2}


@dataclass
class Entry:
    """一条规格及其计划的索引信息，状态取自所在目录。"""

    number: int
    slug: str
    status: str
    path: Path
    title: str
    done: int = 0
    total: int = 0
    plan_path: Path | None = None
    plan_title: str = ""


def read_title(path: Path) -> str:
    """读取文件首个一级标题。"""
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return ""


def count_tasks(path: Path) -> tuple[int, int]:
    """统计计划中的已完成任务与总任务。"""
    done = 0
    total = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        match = CHECKBOX_PATTERN.match(line)
        if not match:
            continue
        total += 1
        if match.group(1).lower() == "x":
            done += 1
    return done, total


def scan(root: Path) -> tuple[dict[int, Entry], list[str]]:
    """扫描状态目录，返回规格条目与结构问题。"""
    spec_dir = root / "spec"
    specs: dict[int, Entry] = {}
    problems: list[str] = []
    if not spec_dir.exists():
        return specs, ["spec 目录不存在"]

    # 根目录只允许 README.md 与四个状态目录
    for entry in sorted(spec_dir.iterdir()):
        if entry.is_dir():
            if entry.name == "plans":
                problems.append(
                    "spec/plans 目录已废弃：计划应与规格同放在状态目录中，"
                    "文件名为 NNN-slug.plan.md"
                )
            elif entry.name not in STATUS_WORDS:
                problems.append(
                    f"非法状态目录：spec/{entry.name}/"
                    f"（只允许 {'、'.join(STATUS_WORDS)}）"
                )
            continue
        if entry.name == "README.md" or entry.suffix != ".md":
            continue
        problems.append(f"规格必须放在状态目录中：spec/{entry.name}")

    # 先收集规格，再配对计划，避免依赖文件名排序
    plans: list[tuple[str, Path, re.Match[str]]] = []
    for state in STATUS_WORDS:
        state_dir = spec_dir / state
        if not state_dir.exists():
            continue
        for path in sorted(state_dir.glob("*.md")):
            plan_match = PLAN_PATTERN.match(path.name)
            if plan_match:
                plans.append((state, path, plan_match))
                continue
            spec_match = SPEC_PATTERN.match(path.name)
            if not spec_match:
                problems.append(f"无法识别的文件：spec/{state}/{path.name}")
                continue
            number = int(spec_match.group(1))
            if number in specs:
                problems.append(
                    f"规格编号重复：{number:03d}（spec/{state}/{path.name}）"
                )
                continue
            specs[number] = Entry(
                number=number,
                slug=spec_match.group(2),
                status=state,
                path=path,
                title=read_title(path) or path.stem,
            )

    for state, path, match in plans:
        number = int(match.group(1))
        slug = match.group(2)
        spec = specs.get(number)
        if spec is None:
            problems.append(f"计划没有对应规格：spec/{state}/{path.name}")
            continue
        if spec.plan_path is not None:
            problems.append(f"规格 {number:03d} 存在多个计划：spec/{state}/{path.name}")
            continue
        if slug != spec.slug:
            problems.append(
                f"计划与规格 slug 不一致：spec/{state}/{path.name} "
                f"对应 spec/{spec.status}/{spec.path.name}"
            )
            continue
        if state != spec.status:
            problems.append(
                f"规格与计划不在同一状态目录：spec/{spec.status}/{spec.path.name} "
                f"与 spec/{state}/{path.name}"
            )
            continue
        done, total = count_tasks(path)
        spec.plan_path = path
        spec.plan_title = read_title(path) or path.stem
        spec.done = done
        spec.total = total

    for number, spec in specs.items():
        if number in LEGACY_SPECS_WITHOUT_PLAN:
            continue
        if spec.plan_path is None:
            problems.append(
                f"规格 {number:03d} 缺少计划："
                f"spec/{spec.status}/{number:03d}-{spec.slug}.plan.md"
            )

    return specs, problems


def _cell(text: str) -> str:
    return " ".join((text or "").split()).replace("|", "\\|")


def build_index(specs: dict[int, Entry]) -> str:
    """生成 spec/README.md 内容。"""
    lines = [
        "# 规格与开发进度",
        "",
        "> 本文件由 `python scripts/spec_sync.py --write` 生成，请勿手工编辑表格。",
        "> 状态即目录：文件所在目录决定状态，改状态就移动文件。",
        "> 提交前运行 `python scripts/spec_sync.py --check`；详细规范见 `AGENTS.md`。",
        "",
        "## 状态说明",
        "",
        "| 目录 | 状态 | 含义 |",
        "| --- | --- | --- |",
        "| spec/planned/ | planned | 已规划，尚未开始 |",
        "| spec/developing/ | developing | 正在开发 |",
        "| spec/implemented/ | implemented | 已完成并通过必要验证 |",
        "| spec/discarded/ | discarded | 已废弃，不再维护 |",
        "",
        "## 规格索引",
        "",
        "| 编号 | 规格 | 状态 | 计划 | 任务进度 |",
        "| --- | --- | --- | --- | --- |",
    ]

    for number in sorted(specs):
        spec = specs[number]
        spec_link = f"[{_cell(spec.title)}]({spec.status}/{spec.path.name})"
        if spec.plan_path is None:
            plan_link = "无（历史规格）"
            progress = "-"
        else:
            plan_link = f"[计划]({spec.status}/{spec.plan_path.name})"
            progress = f"{spec.done}/{spec.total}" if spec.total else "-"
        lines.append(
            f"| {number:03d} | {spec_link} | {spec.status} | {plan_link} | {progress} |"
        )

    lines.extend(["", "## 未完成计划", ""])
    pending = [
        spec for spec in sorted(specs.values(), key=lambda item: item.number)
        if spec.plan_path is not None and spec.total > 0 and spec.done < spec.total
    ]
    if pending:
        for spec in pending:
            remaining = spec.total - spec.done
            lines.append(
                f"- spec/{spec.status}/{spec.path.name}：剩余 {remaining} 项"
            )
    else:
        lines.append("- 无")

    lines.extend(
        [
            "",
            "## 维护流程",
            "",
            "1. 新需求：在 `spec/planned/` 新增 `NNN-slug.md` 与 `NNN-slug.plan.md`，写清目标、非目标与验收标准。",
            "2. 开始实施：把两个文件移动到 `spec/developing/`。",
            "3. 开发中：每完成一项就勾选计划中的 `- [x]`；未验证项保持未勾选并注明原因。",
            "4. 完成并验证：把两个文件移动到 `spec/implemented/`。",
            "5. 放弃：把两个文件移动到 `spec/discarded/`，写明原因与已产生的影响。",
            "6. 状态变更后运行 `--write` 重新生成索引，提交前运行 `--check`。",
            "",
        ]
    )
    return "\n".join(lines)


def write_index(root: Path, specs: dict[int, Entry]) -> Path:
    path = root / "spec" / "README.md"
    path.write_text(build_index(specs), encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="同步规格、计划与开发进度索引")
    parser.add_argument("--write", action="store_true", help="生成 spec/README.md")
    parser.add_argument("--check", action="store_true", help="只校验，不写文件")
    parser.add_argument("--root", default=None, help="项目根目录（默认脚本上一级）")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve() if args.root else Path(__file__).resolve().parent.parent
    specs, problems = scan(root)
    if problems:
        print("发现规格/计划结构问题：", file=sys.stderr)
        for problem in problems:
            print(f"- {problem}", file=sys.stderr)
        return 1

    expected = build_index(specs)
    readme = root / "spec" / "README.md"
    if args.write:
        write_index(root, specs)
        print(f"已生成 {readme}")
        return 0

    if not readme.exists():
        print("spec/README.md 不存在，请运行 python scripts/spec_sync.py --write", file=sys.stderr)
        return 1
    if readme.read_text(encoding="utf-8") != expected:
        print(
            "spec/README.md 与规格/计划不同步，请运行 python scripts/spec_sync.py --write",
            file=sys.stderr,
        )
        return 1
    print("规格索引已同步")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
