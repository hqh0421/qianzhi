---
name: shot-qc
description: 镜头质检与质量门控技能。对逐镜生成的图片/视频做连贯性检查（人设锁/场景锁/衔接锁对照）和统一验收打分（通过/重生成/人工修复），用状态机（status.csv）跟踪每个镜头从 planned 到 edited 的流转，按失败分类（character_drift/motion_artifact/camera_mismatch/continuity_error/style_mismatch）归因，并统计首次通过率、返工率等指标。当用户要检查镜头一致性、验收素材、决定哪个镜头要重生成、统计制作质量指标、或说"画面不对要返工"时使用。
execution:
  runtime: python
  entrypoint: scripts/main.py
  timeoutSeconds: 30
---

# 镜头质检与质量门控（Shot QC & Quality Gate）

**镜头是最小生产单元，镜头清单（script.md 分镜表）是整个系统的事实来源**。
本技能是流水线的守门工序：图烧完先过连贯性检查再烧视频（省 API 钱），视频出来过质量
门控再进剪辑（省剪辑工）。只重做出问题的镜头，不推翻整条。

流水线位置：`director-script`（编导）→ 素材生产（平台媒体节点 / 本地 ipgen）→
**`shot-qc`（本技能，两道门）** → 剪辑交付（本地 jianying-auto）。

## 平台执行方式

通过 `run_user_skill` 调用，body 传 JSON：

| 动作 | body |
| --- | --- |
| 建状态台账（按分镜表镜号） | `{"command": "init", "episode": "ep01"}` |
| 落账镜头状态 | `{"command": "set", "episode": "ep01", "shot": "S01", "status": "image_approved", "note": "毛色/光源一致"}` |
| 记返工 | `{"command": "set", "episode": "ep01", "shot": "S02", "status": "rework", "fail": "character_drift", "note": "领结漂移"}` |
| 进度与指标 | `{"command": "report", "episode": "ep01"}` |

- `status`：planned / image_ready / image_approved / video_generated / video_approved / edited / rework；
- `fail`（rework 时）：character_drift / motion_artifact / camera_mismatch / continuity_error / style_mismatch；
- 台账落在本次运行产物目录的 `videos/<集>/shots/status.csv`；
- 分镜表：分镜工程由 `ip-character` 技能 init 产出（同在产物目录）；跨运行续用时可用
  `{"command": "init", "episode": "ep01", "script": "<工作区内分镜表路径>"}` 指定。

**每次验收立刻落账——没有记录的验收等于没验收。**

## 工序一：连贯性检查（图阶段门，image_ready → image_approved）

每张出图对照分镜表「验收要点」列逐项过：

1. **人设锁**：毛色/服装/道具/比例 vs 角色卡锁定块与定稿图——漂移即重跑（带合格参考图
   降权锚风格，姿势靠文字写死）；
2. **场景锁**：窗户/桌子/屏幕/道具相对位置、主光源方向与色温 vs 上一镜合格图与场景圣经
   ——同集必须像同一个世界；
3. **衔接锁**：分镜表「衔接入」列的条件是否满足（承接上一镜动作结果/视线方向/屏幕内容）；
4. **动作与物理合理**：坐姿在椅子上不坐桌上、爪/手比例正常、重心合理；
5. **场景真实感**：办公室/会议室必须有环境人口（虚化同事剪影/背影/电脑），不得空场；
6. **构图符合景别与机位设计**：分镜表写的全景别出成特写 = 不合格；
7. **留白适配**：台词/字幕区域不被主体挡死（竖屏下三分之一）。

检查结论写进状态：过 → `image_approved`；不过 → 按失败分类记 `rework` 并附失败类型。

## 工序二：质量门控（视频阶段门，video_generated → video_approved）

每条 5s 视频过完看三遍（动作/连贯/可用性），按统一口径判定：

- **pass**：人物不变脸、动作完整自然、运镜符合设计、与前后镜衔接成立 → `video_approved`；
- **fail**：命中失败分类 → 记类型，**先简化动作或换关键帧重跑，2 次失败必须换策略**
  （降动作幅度/降参考图权重/改运镜模板），不要第三次盲重；
- **human-fix**：能剪救的（入点/出点裁掉瑕疵、速度微调）交剪辑处理，不算重生成——
  勾选「剪辑点设计」里预案的处理方式。

**失败分类（5 类，写进 status.csv 的失败类型列）**：

| 类型 | 含义 | 常见修法 |
| --- | --- | --- |
| `character_drift` | 人物外观漂移（毛色/脸/服装/比例） | 换合格参考图重跑生图；锁定块补写漂移特征 |
| `motion_artifact` | 动作异常（肢体崩/变形/瞬移） | 动作拆小、减幅度；换首帧姿势 |
| `camera_mismatch` | 运镜不符合设计 | 改用固定运镜模板 |
| `continuity_error` | 前后镜不连续（方向/位置/光线跳变） | 补首尾帧链；重写衔接入条件 |
| `style_mismatch` | 视觉风格不统一（光/色/质感） | 场景圣经参考图全组重挂；统一光线描述 |

## 状态机（shots/status.csv）

```
planned → image_ready → image_approved → video_generated → video_approved → edited
              ↑ rework（记失败类型）  ↑ rework
```

- `status.csv` 由 `init` 依分镜表生成，列：`镜号,状态,失败类型,失败历史,备注,通过次数,失败次数,更新时间`；
- `report` 输出进度、状态分布与指标：镜头首次通过率、角色漂移镜头数、连贯性失败镜次、
  返工总次数、失败分类分布、制作周期、待返工清单。

## 指标口径（report 输出，每集收工看一眼）

| 指标 | 口径 | 方向 |
| --- | --- | --- |
| 镜头首次通过率 | 通过次数==1 的镜头 ÷ 已通过镜头 | 越高越好 |
| 角色一致性 | 无 character_drift 失败的镜头数 | 越高越好 |
| 连续性问题 | continuity_error 失败镜次 | 越低越好 |
| 返工次数 | 失败次数合计 | 逐步下降 |
| 制作周期 | 状态表首末更新时间差 | 逐步下降 |

首集建基线，之后只和自己比；连续 2 集 `camera_mismatch` 居高就把该类镜头全换固定运镜模板。

## 纪律

**关键镜（钩子 S01、峰值镜、收尾镜）必须人工过目**，agent 检查只是预筛；
审美拍板是人类职责，质量门控不替人做风格决定。

## 本地环境差异

本地（数字生命IP项目）用 CLI：`python skills/shot-qc/scripts/qc.py init|set|report`；
平台版脚本与之同源，工程根由运行输出目录决定，分镜表解析自包含。
