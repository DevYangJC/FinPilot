#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 AGENTS.md（唯一源）同步到各 AI 工具读取的规则文件。

背景：仓库内 CLAUDE.md / GEMINI.md / .cursor 等 9 份规则文件内容相同，
此前由 sync_rules.py 生成但脚本未入库，导致这些文件成为无法再生成的孤儿产物。
本脚本恢复"单一事实来源"机制：只改 AGENTS.md，然后运行本脚本重新生成各工具文件。

用法：
  python scripts/sync_rules.py            # 同步全部目标文件
  python scripts/sync_rules.py --check    # 只报告差异不写入（可放入 CI）

目标文件（与 AGENTS.md 头部的 provenance 注释保持一致）：
  CLAUDE.md / GEMINI.md / .clinerules/project.md / .continue/rules/project.md /
  .amazonq/rules/project.md / .trae/rules/project_rules.md /
  .github/copilot-instructions.md / .cursor/rules/project.mdc（含 Cursor frontmatter）
"""
from __future__ import annotations

import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SOURCE = ROOT / "AGENTS.md"

# Cursor 的 .mdc 规则文件需要 frontmatter（其余工具直接读正文），
# frontmatter 与正文之间保留一个空行（与既有文件格式一致）
CURSOR_FRONTMATTER = "---\ndescription: coding profile rules (skeleton)\nalwaysApply: true\n---\n\n"

TARGETS: list[pathlib.Path] = [
    ROOT / "CLAUDE.md",
    ROOT / "GEMINI.md",
    ROOT / ".clinerules" / "project.md",
    ROOT / ".continue" / "rules" / "project.md",
    ROOT / ".amazonq" / "rules" / "project.md",
    ROOT / ".trae" / "rules" / "project_rules.md",
    ROOT / ".github" / "copilot-instructions.md",
]
CURSOR_TARGET = ROOT / ".cursor" / "rules" / "project.mdc"


def _sync(path: pathlib.Path, content: str, check: bool) -> bool:
    """写入目标文件；check 模式只报告。返回是否发生变化。"""
    existing = path.read_text(encoding="utf-8") if path.exists() else None
    if existing == content:
        return False
    if check:
        print(f"  [差异] {path.relative_to(ROOT)}")
        return True
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    print(f"  [同步] {path.relative_to(ROOT)}")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="同步 AI 规则文件到各工具位置")
    parser.add_argument("--check", action="store_true", help="只检查差异，不写入")
    args = parser.parse_args()

    # Windows 控制台默认 GBK，强制 UTF-8 输出避免中文乱码
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass

    if not SOURCE.exists():
        print(f"❌ 缺少唯一源文件: {SOURCE}", file=sys.stderr)
        return 1

    content = SOURCE.read_text(encoding="utf-8")
    print(f"源文件: {SOURCE.relative_to(ROOT)}（{len(content)} 字符）")
    changed = [_sync(p, content, args.check) for p in TARGETS]
    changed.append(_sync(CURSOR_TARGET, CURSOR_FRONTMATTER + content, args.check))

    if args.check:
        print("检查完成：所有文件一致" if not any(changed) else "检查完成：存在差异（运行不带 --check 可同步）")
        return 1 if any(changed) else 0
    print("同步完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
