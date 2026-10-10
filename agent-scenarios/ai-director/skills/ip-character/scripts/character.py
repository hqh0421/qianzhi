#!/usr/bin/env python3
"""角色资产卡管理：init / show / lock / add-asset（千智平台适配版）。

与数字生命IP项目 skills/ip-character/scripts/character.py 同源（2026-10-10 适配），
差异：工程根支持 QIANZHI_SKILL_OUTPUT_DIR 环境变量覆盖（平台技能执行时产物落输出目录）。

本地用法（工程根为数字生命IP项目根）：
    python character.py init kunkun --en Kunkuta --persona "睡了三年没醒的工位神兽" \
        --lock "一只圆胖的躺平小兽……"
    python character.py lock kunkun
    python character.py add-asset kunkun --type 场景组图 --path output/xxx --note "打工人四连"
    python character.py show kunkun
零第三方依赖，Python 3.10+。
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

TEMPLATE = """# {name}（{en}）

一句话人设：{persona}

## 锁定块（每次生成拼在 prompt 开头，一字不改）

{lock}

## 可变项

表情 / 动作 / 场景 / 构图（按需写进 prompt 的部分）

## 定稿图

- 本地：（待定稿后填写 output/.../image_01.png）
- URL：见同目录 manifest.json 的 image_urls（图片URL 24h失效，仅临时使用）

## 资产清单（追加式）

| 日期 | 类型 | 路径 | 备注 |
| --- | --- | --- | --- |
"""


def cards_dir(root: Path) -> Path:
    return root / "characters"


def find_root() -> Path:
    env = os.environ.get("QIANZHI_SKILL_OUTPUT_DIR")
    if env:
        return Path(env)
    cur = Path(__file__).resolve().parent
    for cand in [cur, *cur.parents]:
        if (cand / "characters").exists() or ((cand / "pyproject.toml").exists() and (cand / "ipgen").is_dir()):
            return cand
    raise SystemExit("未找到工程根：本地请在数字生命IP项目内运行；平台模式依赖 QIANZHI_SKILL_OUTPUT_DIR")


def card_path(name: str) -> Path:
    return cards_dir(find_root()) / f"{name}.md"


def cmd_init(args) -> int:
    p = card_path(args.name)
    if p.exists() and not args.force:
        print(f"已存在 {p}（--force 可覆盖）")
        return 1
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        TEMPLATE.format(
            name=args.name, en=args.en or args.name,
            persona=args.persona or "（待补充）", lock=args.lock or "（待补充：30~60字不变项）",
        ),
        encoding="utf-8",
    )
    print(f"已创建角色卡：{p}\n下一步：定稿后把定稿图路径填入「定稿图」段落。")
    return 0


def _load(name: str) -> tuple[Path, str]:
    p = card_path(name)
    if not p.exists():
        raise SystemExit(f"角色卡不存在：{p}（先 init）")
    return p, p.read_text(encoding="utf-8")


def cmd_show(args) -> int:
    _, text = _load(args.name)
    print(text)
    return 0


def cmd_lock(args) -> int:
    _, text = _load(args.name)
    lines = text.splitlines()
    try:
        start = lines.index("## 锁定块（每次生成拼在 prompt 开头，一字不改）")
    except ValueError:
        raise SystemExit("卡内找不到「锁定块」段落")
    block: list[str] = []
    for line in lines[start + 1:]:
        if line.startswith("## "):
            break
        if line.strip():
            block.append(line.strip())
    print("".join(block))
    return 0


def cmd_add_asset(args) -> int:
    p, text = _load(args.name)
    date = args.date or time.strftime("%Y-%m-%d")
    path = args.path.strip().rstrip("/\\")
    row = f"| {date} | {args.type} | {path} | {args.note or ''} |"

    lines = text.splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if l.startswith("## 资产清单"))
    except StopIteration:
        raise SystemExit("卡内找不到「资产清单」段落")

    # 追加到该段落的最后一行表格行之后（段落末尾或下一个 ## 之前）
    end = len(lines)
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("## "):
            end = i
            break
    insert_at = end
    while insert_at - 1 > start and not lines[insert_at - 1].strip():
        insert_at -= 1
    lines.insert(insert_at, row)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"已登记资产：{row}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="角色资产卡管理")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="创建角色卡")
    p_init.add_argument("name")
    p_init.add_argument("--en", help="英文名/拼音")
    p_init.add_argument("--persona", help="一句话人设")
    p_init.add_argument("--lock", help="锁定块（30~60字不变项）")
    p_init.add_argument("--force", action="store_true")
    p_init.set_defaults(fn=cmd_init)

    p_show = sub.add_parser("show", help="查看角色卡")
    p_show.add_argument("name")
    p_show.set_defaults(fn=cmd_show)

    p_lock = sub.add_parser("lock", help="只打印锁定块（拼接 prompt 用）")
    p_lock.add_argument("name")
    p_lock.set_defaults(fn=cmd_lock)

    p_add = sub.add_parser("add-asset", help="登记一笔资产到清单")
    p_add.add_argument("name")
    p_add.add_argument("--type", required=True, help="如 定妆照/场景组图/表情包/视频")
    p_add.add_argument("--path", required=True, help="输出目录或文件路径")
    p_add.add_argument("--note", default="")
    p_add.add_argument("--date", default="", help="默认今天")
    p_add.set_defaults(fn=cmd_add_asset)

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
