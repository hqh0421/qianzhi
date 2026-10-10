#!/usr/bin/env python3
"""短视频流水线脚手架：init / plan / commands / check（千智平台适配版）。

与数字生命IP项目 skills/ip-character/scripts/shortvideo.py 同源（2026-10-10 适配），
差异：工程根支持 QIANZHI_SKILL_OUTPUT_DIR 环境变量覆盖（平台技能执行时产物落输出目录）。

本地用法（工程根为数字生命IP项目根）：
    python shortvideo.py init kunkun-ep01 --character kunkun --title "周一综合症"
    python shortvideo.py plan kunkun-ep01      # 校验分镜表/总时长
    python shortvideo.py commands kunkun-ep01  # 打印逐镜生成命令（本地 ipgen 用）
    python shortvideo.py check kunkun-ep01     # 出片进度
分镜表格式见 init 生成的 script.md（「## 分镜表」下的 markdown 表格）。
12 列为完整版（+机位运镜/衔接入出/参考资产/验收要点，对齐 shot-qc 质量门控）；
旧的 7 列表格仍可解析（缺省列按空处理，plan 会提示升级）。
镜头验收与状态流转用 shot-qc（status.csv 状态机）。
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

SHOTS_DIR = "shots"


def find_root() -> Path:
    env = os.environ.get("QIANZHI_SKILL_OUTPUT_DIR")
    if env:
        return Path(env)
    cur = Path(__file__).resolve().parent
    for cand in [cur, *cur.parents]:
        if (cand / "pyproject.toml").exists() and (cand / "ipgen").is_dir():
            return cand
    raise SystemExit("未找到工程根：本地请在数字生命IP项目内运行；平台模式依赖 QIANZHI_SKILL_OUTPUT_DIR")


def video_dir(name: str) -> Path:
    return find_root() / "videos" / name


def load_lock_block(character: str | None) -> str:
    """从角色资产卡读锁定块（复用 character.py 的解析）。"""
    if not character:
        return "（未指定 --character，请在画面描述里自带角色锁定块）"
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import character as charmod

    _, text = charmod._load(character)
    lines = text.splitlines()
    try:
        start = lines.index("## 锁定块（每次生成拼在 prompt 开头，一字不改）")
    except ValueError:
        raise SystemExit(f"角色卡 {character} 里没有「锁定块」段落")
    block: list[str] = []
    for line in lines[start + 1:]:
        if line.startswith("## "):
            break
        if line.strip():
            block.append(line.strip())
    return "".join(block)


SCRIPT_TEMPLATE = """# 短视频脚本：{title}

- 角色：{character}
- 画幅：{ratio}（竖屏推抖音/小红书/视频号；B站可用 16:9）
- 目标时长：约 {duration} 秒（成片，片头钩子计入）
- 状态：脚稿

## 结构备忘

钩子(0-3s，反差/悬念/共鸣提问) → 建立场景(3-8s) → 发展/铺垫 → 梗点/高潮 → 收尾记忆点。
信息类叙事按「环境→信息→反应→行动」推进。单镜生成粒度为 5s 或 10s（即梦限制），
分镜写 3-4s 的，出 5s 素材后期裁。每镜 = 一个主要运镜 + 一个主要主体动作。

## 分镜表

| 镜号 | 景别 | 机位/运镜 | 画面描述（生图用，自动拼锁定块） | 角色动作（视频用，只写动作氛围） | 台词/字幕 | 时长秒 | 音效/BGM | 衔接入（与上一镜怎么接） | 衔接出（留给下一镜什么） | 参考资产（图/URL） | 验收要点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S01 | 全景 | Locked-off 固定 | （示例）清晨工位全景，小兽趴在键盘上睡着，显示器还亮着 | 身体随呼吸轻微起伏，鼻尖气泡缓慢变大 | 周一，9:00 AM | 4 | 键盘敲击声渐弱 | 片头，无 | 趴睡姿态+屏幕亮着 | 角色卡定稿图 | 毛色一致；工位有杂物不空场 |
| S02 | 特写 | Dolly in 缓慢推进 | （示例）鼻尖睡眠气泡特写，气泡映出周五的日历 | 气泡轻晃，折射光斑 | 距离周五还有：4天 | 3 | 气泡声 | 从S01屏内光引到气泡 | 日历可见 | S01合格图(--scale 0.3) | 气泡不破；日历字清晰 |
| S03 | 中景 | Locked-off 固定 | （示例）小兽突然睁眼惊醒，头顶荷叶文件滑落一半 | 猛地抬头，眼睛瞪圆，文件飘落 | ——老板站身后了 | 4 | 惊悚音效急停 | 承接S02后气泡破裂瞬间 | 睁眼表情定格 | 角色卡定稿图 | 睁眼不崩脸；文件飘落自然 |

## 锁定块（生成时自动拼接，勿手改）

{lock}

## 选题库（换集时从这里拿）

工位系列：周一综合症 / 加班到凌晨 / 午休被吵醒 / 会议摸鱼被抓包 / 发工资日的笑容 / 周五下午的倒计时 /
需求又改了（配 R5 破防表情） / 带薪如厕的快乐 / 团建=渡劫
"""

COLS = ["镜号", "景别", "机位/运镜", "画面描述", "角色动作", "台词/字幕", "时长秒",
        "音效/BGM", "衔接入", "衔接出", "参考资产", "验收要点"]
REQUIRED_COLS = ["镜号", "画面描述", "角色动作", "时长秒"]          # 缺了直接 fail
RECOMMENDED_COLS = ["机位/运镜", "衔接入", "衔接出", "验收要点"]     # 缺了 warn（旧7列格式）


def parse_storyboard(path: Path) -> list[dict]:
    """解析「## 分镜表」下的 markdown 表格，返回行 dict 列表。"""
    lines = path.read_text(encoding="utf-8").splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if l.strip().startswith("## 分镜表"))
    except StopIteration:
        raise SystemExit(f"{path} 里没有「## 分镜表」段落")

    rows: list[list[str]] = []
    for line in lines[start + 1:]:
        if line.strip().startswith("## "):
            break
        s = line.strip()
        if s.startswith("|") and s.endswith("|"):
            rows.append([c.strip() for c in s.strip("|").split("|")])

    if len(rows) < 2:
        raise SystemExit("分镜表为空：至少要有表头 + 1 行分镜")
    header, body = rows[0], rows[1:]
    # 表头允许带括号注记（如「画面描述（生图用）」），归一化为基名
    header = [re.sub(r"（[^）]*）", "", h) for h in header]
    shots = []
    for r in body:
        if all(not c for c in r):
            continue
        if set("".join(r)) <= set("-: "):  # 分隔行
            continue
        d = dict(zip(header, r + [""] * len(header)))
        d["_cols"] = len(r)
        shots.append(d)
    return shots


def cmd_init(args) -> int:
    out = video_dir(args.name) / "script.md"
    if out.exists() and not args.force:
        print(f"已存在 {out}（--force 覆盖）")
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    (video_dir(args.name) / SHOTS_DIR).mkdir(exist_ok=True)
    out.write_text(
        SCRIPT_TEMPLATE.format(
            title=args.title or args.name,
            character=args.character or "（未指定）",
            ratio=args.ratio,
            duration=args.duration,
            lock=load_lock_block(args.character),
        ),
        encoding="utf-8",
    )
    print(f"已创建脚本工程：{out.parent}")
    print("下一步：编辑 script.md 的分镜表（示例行可改可删），然后：")
    print(f"  plan {args.name} 校验分镜表")
    return 0


def _shots(args) -> tuple[Path, list[dict]]:
    script = video_dir(args.name) / "script.md"
    if not script.exists():
        raise SystemExit(f"脚本不存在：{script}（先 init）")
    return script, parse_storyboard(script)


def cmd_plan(args) -> int:
    script, shots = _shots(args)
    total = 0
    problems = []
    warnings = []
    for s in shots:
        sid = s.get("镜号", "?")
        missing = [c for c in REQUIRED_COLS if not s.get(c)]
        if missing:
            problems.append(f"{sid}：缺必填列 {missing}")
            continue
        try:
            total += float(s["时长秒"])
        except ValueError:
            problems.append(f"{sid}：时长秒不是数字（{s['时长秒']!r}）")
        if s["_cols"] < len(COLS):
            rec = [c for c in RECOMMENDED_COLS if not s.get(c)]
            if rec:
                warnings.append(f"{sid}：{s['_cols']} 列（完整版 {len(COLS)} 列），缺推荐列 {rec}——"
                                f"shot-qc 无法全检衔接与验收")
    print(f"脚本：{script}")
    print(f"镜头数：{len(shots)}  总时长：{total:g}s  出片素材估算：{len(shots)}图 + {len(shots)}视频（5s档）")
    if warnings:
        print("提示（可带 7 列旧格式跑，但建议升级 12 列）：")
        for w in warnings:
            print(f"  - {w}")
    if problems:
        print("问题：")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("分镜表校验通过。下一步：本地环境用 commands 出逐镜命令；平台内在媒体节点就绪前由人工按分镜表生产。")
    return 0


def cmd_commands(args) -> int:
    _, shots = _shots(args)
    lock = load_lock_block(args.character)
    for s in shots:
        sid = s.get("镜号", "?")
        scene = s.get("画面描述", "")
        action = s.get("角色动作", "")
        camera = s.get("机位/运镜", "")
        assets = s.get("参考资产", "")
        checks = s.get("验收要点", "")
        link_in = s.get("衔接入", "")
        print(f"# ---- {sid}（{s.get('时长秒','?')}s）台词/字幕：{s.get('台词/字幕','')} ----")
        if link_in:
            print(f"# 衔接入：{link_in}")
        if assets:
            print(f"# 参考资产：{assets}")
        if checks:
            print(f"# 验收要点：{checks}")
        print(f'# 生图 → Read 检查后存 videos/{args.name}/{SHOTS_DIR}/{sid}.png（验收不过先返工，勿烧视频）')
        print(f'ipgen -p "{lock.rstrip("。")}。{scene}" --ratio {args.ratio} --force-single')
        if args.video:
            vp = f"{action}。运镜：{camera}" if camera else action
            print(f'# 生视频（首帧URL用 latest_url.py 从上一步取）→ {SHOTS_DIR}/{sid}.mp4')
            print(f'ipgen --model jimeng-video-3.0-720p --first-frame "<{sid}图URL>" '
                  f'-p "{vp}" --duration 5')
        print()
    print("# 提示：分镜时长≠生成时长，5s/10s 素材后期裁剪；每镜生成后跑 shot-qc 连贯性检查，")
    print("# 图过→video_generated→shot-qc 质量门控；状态记入 shots/status.csv（见 shot-qc 技能）。")
    print("# 本命令依赖本地 ipgen CLI（即梦），千智平台内不可执行——平台内生成走平台媒体能力。")
    return 0


def cmd_check(args) -> int:
    _, shots = _shots(args)
    base = video_dir(args.name) / SHOTS_DIR
    status: dict[str, dict] = {}
    status_path = base / "status.csv"
    if status_path.exists():
        import csv
        with open(status_path, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                status[row.get("镜号", "")] = row
    done_img = done_vid = 0
    for s in shots:
        sid = s.get("镜号", "")
        has_img = (base / f"{sid}.png").exists()
        has_vid = (base / f"{sid}.mp4").exists()
        done_img += has_img
        done_vid += has_vid
        st = status.get(sid, {})
        flag = f"  状态:{st['状态']}" if st.get("状态") else ""
        fail = f"（失败:{st['失败类型']}）" if st.get("失败类型") else ""
        print(f"{sid}: 图{'✓' if has_img else '✗'} 片{'✓' if has_vid else '✗'}"
              f"{flag}{fail}  {s.get('台词/字幕','')}")
    n = len(shots)
    print(f"\n进度：图片 {done_img}/{n}  视频 {done_vid}/{n}")
    if status:
        print(f"状态明细与指标：report {args.name}（shot-qc）")
    if done_vid == n and n:
        print("素材齐了。后期：本地 ffmpeg 拼接（见 references/shortvideo-playbook.md），")
        print("或交 jianying-auto 生成剪映草稿。")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="短视频流水线脚手架")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="创建脚本工程 videos/<名称>/script.md")
    p.add_argument("name")
    p.add_argument("--character", default="kunkun", help="角色名（读其资产卡锁定块）")
    p.add_argument("--title", default="")
    p.add_argument("--ratio", default="9:16")
    p.add_argument("--duration", type=int, default=15, help="成片目标秒数")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_init)

    p = sub.add_parser("plan", help="校验分镜表并汇总时长")
    p.add_argument("name")
    p.add_argument("--character", default=None)
    p.set_defaults(fn=cmd_plan)

    p = sub.add_parser("commands", help="打印逐镜生成命令（本地 ipgen 用）")
    p.add_argument("name")
    p.add_argument("--character", default="kunkun")
    p.add_argument("--ratio", default="9:16")
    p.add_argument("--video", action="store_true", help="连带打印图生视频命令")
    p.set_defaults(fn=cmd_commands)

    p = sub.add_parser("check", help="检查逐镜素材产出进度")
    p.add_argument("name")
    p.add_argument("--character", default=None)
    p.set_defaults(fn=cmd_check)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
