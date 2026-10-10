#!/usr/bin/env python3
"""镜头状态机与质量指标：init / set / report（千智平台适配版）。

与数字生命IP项目 skills/shot-qc/scripts/qc.py 同源（2026-10-10 适配），差异：
1. 工程根支持 QIANZHI_SKILL_OUTPUT_DIR 环境变量覆盖（平台技能执行时产物落输出目录）；
2. 分镜表解析自包含（不再跨包导入 ip-character 的 shortvideo.py）。

本地用法（工程根为数字生命IP项目根）：
    python qc.py init ep01
    python qc.py set ep01 S01 image_approved --note "一致"
    python qc.py set ep01 S02 rework --fail character_drift
    python qc.py report ep01
零第三方依赖，Python 3.10+。
"""

from __future__ import annotations

import argparse
import csv
import os
import re
import sys
from datetime import datetime
from pathlib import Path

STATUSES = ["planned", "image_ready", "image_approved",
            "video_generated", "video_approved", "edited", "rework"]
FAIL_TYPES = ["character_drift", "motion_artifact", "camera_mismatch",
              "continuity_error", "style_mismatch"]
FIELDS = ["镜号", "状态", "失败类型", "失败历史", "备注", "通过次数", "失败次数", "更新时间"]


def find_root() -> Path:
    env = os.environ.get("QIANZHI_SKILL_OUTPUT_DIR")
    if env:
        return Path(env)
    cur = Path(__file__).resolve().parent
    for cand in [cur, *cur.parents]:
        if (cand / "pyproject.toml").exists() and (cand / "ipgen").is_dir():
            return cand
    raise SystemExit("未找到工程根：本地请在数字生命IP项目内运行；平台模式依赖 QIANZHI_SKILL_OUTPUT_DIR")


def paths(name: str) -> tuple[Path, Path]:
    d = find_root() / "videos" / name / "shots"
    return d, d / "status.csv"


def load(path: Path) -> tuple[list[dict], list[str]]:
    """返回 (行列表, 镜号顺序)。文件不存在时返回空。"""
    if not path.exists():
        return [], []
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return rows, [r["镜号"] for r in rows]


def save(path: Path, rows: list[dict], order: list[str]) -> None:
    rows.sort(key=lambda r: order.index(r["镜号"]) if r["镜号"] in order else 999)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def shot_ids_from_script(name: str, script_path: str | None = None) -> list[str]:
    """从分镜表 script.md 拿镜号顺序（自包含解析，兼容 7/12 列表头注记）。"""
    script = Path(script_path) if script_path else find_root() / "videos" / name / "script.md"
    if not script.exists():
        raise SystemExit(f"找不到 {script}（先建分镜工程 script.md）")
    lines = script.read_text(encoding="utf-8").splitlines()
    start = next((i for i, l in enumerate(lines) if l.strip().startswith("## 分镜表")), None)
    if start is None:
        raise SystemExit(f"{script} 里没有「## 分镜表」段落")
    header: list[str] | None = None
    col = -1
    ids: list[str] = []
    for line in lines[start + 1:]:
        s = line.strip()
        if s.startswith("## "):
            break
        if not (s.startswith("|") and s.endswith("|")):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if header is None:
            header = [re.sub(r"（[^）]*）", "", c) for c in cells]
            try:
                col = header.index("镜号")
            except ValueError:
                raise SystemExit("分镜表表头没有「镜号」列")
            continue
        if all(not c for c in cells) or set("".join(cells)) <= set("-: "):
            continue
        if len(cells) > col and cells[col]:
            ids.append(cells[col])
    return ids


def cmd_init(args) -> int:
    d, path = paths(args.name)
    d.mkdir(parents=True, exist_ok=True)
    ids = shot_ids_from_script(args.name, args.script)
    if not ids:
        raise SystemExit("分镜表为空或没有镜号")
    rows, _ = load(path)
    if rows and not args.force:
        print(f"已存在 {path}（--force 重建，进度会清零）")
        return 1
    known = {r["镜号"] for r in rows}
    rows = [r for r in rows if r["镜号"] in ids]           # 保留已有进度
    rows += [{"镜号": i, "状态": "planned", "失败类型": "", "失败历史": "", "备注": "",
              "通过次数": "0", "失败次数": "0", "更新时间": ""} for i in ids if i not in known]
    save(path, rows, ids)
    print(f"已建状态台账：{path}（{len(ids)} 镜）")
    return 0


def cmd_set(args) -> int:
    _, path = paths(args.name)
    rows, order = load(path)
    if not rows:
        raise SystemExit(f"{path} 不存在或为空（先 qc.py init）")
    if args.status not in STATUSES:
        raise SystemExit(f"非法状态 {args.status}，可选：{STATUSES}")
    if args.fail and args.fail not in FAIL_TYPES:
        raise SystemExit(f"非法失败类型 {args.fail}，可选：{FAIL_TYPES}")
    for r in rows:
        if r["镜号"] == args.shot:
            if args.status == "video_approved":
                r["通过次数"] = str(int(r.get("通过次数") or 0) + 1)
            if args.status == "rework":
                r["失败次数"] = str(int(r.get("失败次数") or 0) + 1)
                r["失败类型"] = args.fail or r.get("失败类型") or ""
                if r["失败类型"]:
                    hist = (r.get("失败历史") or "").split(";")
                    hist = [h for h in hist if h]
                    hist.append(r["失败类型"])
                    r["失败历史"] = ";".join(hist)
            elif args.status != "planned":
                r["失败类型"] = ""
            r["状态"] = args.status
            if args.note:
                r["备注"] = args.note
            r["更新时间"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            save(path, rows, order)
            print(f"{args.shot} → {args.status}" + (f"（失败:{r['失败类型']}）" if r["失败类型"] else ""))
            return 0
    raise SystemExit(f"分镜表里没有 {args.shot}")


def cmd_report(args) -> int:
    _, path = paths(args.name)
    rows, _ = load(path)
    if not rows:
        raise SystemExit(f"{path} 不存在或为空（先 qc.py init）")
    n = len(rows)
    by = {s: 0 for s in STATUSES}
    fails: dict[str, int] = {}
    passed = first_pass = 0
    rework_total = 0
    times = []
    for r in rows:
        by[r.get("状态", "planned")] += 1
        rework_total += int(r.get("失败次数") or 0)
        for h in (r.get("失败历史") or "").split(";"):
            if h:
                fails[h] = fails.get(h, 0) + 1
        if r.get("更新时间"):
            times.append(r["更新时间"])
        if r["状态"] in ("video_approved", "edited"):
            passed += 1
            if int(r.get("通过次数") or 1) == 1:
                first_pass += 1
    chain = " ".join(f"{s}:{by[s]}" for s in STATUSES if by[s])
    print(f"【{args.name}】镜头 {n} 个")
    print(f"状态分布：{chain}")
    print(f"进度：已通过 {passed}/{n}" + (f"（含 edited {by['edited']}）" if by["edited"] else ""))
    if passed:
        print(f"镜头首次通过率：{first_pass}/{passed} = {first_pass / passed:.0%}")
    cd_shots = sum(1 for r in rows if "character_drift" in (r.get("失败历史") or ""))
    cont = fails.get("continuity_error", 0)
    print(f"角色漂移镜头：{cd_shots}/{n}   连贯性失败镜次：{cont}")
    print(f"返工总次数：{rework_total}")
    if fails:
        print("失败分类：" + "  ".join(f"{k}:{v}" for k, v in
                                      sorted(fails.items(), key=lambda x: -x[1])))
    if len(times) >= 2:
        fmt = "%Y-%m-%d %H:%M"
        span = (datetime.strptime(max(times), fmt) - datetime.strptime(min(times), fmt))
        print(f"制作周期：{min(times)} → {max(times)}（{span}）")
    stuck = [r["镜号"] for r in rows if r["状态"] == "rework"]
    if stuck:
        print(f"待返工：{'、'.join(stuck)}（qc.py set 落账后消失）")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="镜头状态机与质量指标")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="按分镜表建 shots/status.csv")
    p.add_argument("name")
    p.add_argument("--script", default=None, help="分镜表路径（默认 <工程根>/videos/<名称>/script.md）")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_init)

    p = sub.add_parser("set", help="更新镜头状态")
    p.add_argument("name")
    p.add_argument("shot", help="镜号，如 S01")
    p.add_argument("status", help=f"{'/'.join(STATUSES)}")
    p.add_argument("--fail", default=None, help=f"失败类型：{'/'.join(FAIL_TYPES)}")
    p.add_argument("--note", default=None)
    p.set_defaults(fn=cmd_set)

    p = sub.add_parser("report", help="进度+指标+失败统计")
    p.add_argument("name")
    p.set_defaults(fn=cmd_report)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
