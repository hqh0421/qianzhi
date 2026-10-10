# 短视频脚本与生产手册

配套 `scripts/shortvideo.py` 使用。目标：从「一句话选题」到「成片素材齐」的固定流水线，
单集成本与耗时可控（4镜15s ≈ 4张图 + 4条5s视频）。

> **前置纪律**：工程分镜表之前必须先有编导脚本（`director-script` 技能：创意阐述→节拍表→
> 分镜头脚本→声音设计），经拍板后蒸馏成本手册的 script.md 格式。连贯性三锁（场景锁/
> 衔接锁/人设锁）在编导阶段就要设计好，见 `director-script/SKILL.md`。

## 一、脚本结构（竖屏 9:16，10~30s）

| 段落 | 时间 | 任务 | 困困示例 |
| --- | --- | --- | --- |
| 钩子 | 0-3s | 反差/悬念/共鸣提问，决定完播率 | 「周一早上9点，工位已经阵亡」 |
| 建立场景 | 3-8s | 交代地点+状态，锚定人设 | 趴键盘熟睡，睡眠气泡 |
| 发展/铺垫 | 8-15s | 蓄势，埋梗 | 气泡里映出周五日历 |
| 梗点/高潮 | 15-25s | 情绪爆发或反转（睁眼=大杀器） | 老板出现，瞪眼破防 |
| 收尾 | 25-30s | 记忆点+互动钩子 | 字幕「关注困困，带薪做梦」 |

**钩子三公式**：①反差（睡得越死，事情越大）②悬念（它为什么还没被开除？）③共鸣提问（你们的工位睡神是谁？）。

## 二、分镜表规范（script.md，12 列完整版）

- 12 列固定：`镜号|景别|机位/运镜|画面描述|角色动作|台词/字幕|时长秒|音效/BGM|衔接入|衔接出|参考资产|验收要点`
  （2026-10 升级；旧的 7 列表格仍可跑，`plan` 会提示升级——缺衔接/验收列时 `shot-qc` 无法全检）；
- **机位/运镜**：每镜一个主运镜（术语见 director-script 运镜速查），`commands` 会自动拼进视频 prompt；
- **画面描述**只写构图+场景+道具（锁定块由 `commands` 自动拼，不要在分镜里重复外貌）；
- **角色动作**只写动作与氛围（给图生视频的 prompt，首帧已带形象）；
- **衔接入/衔接出**：写清与上一镜怎么接（承接哪个动作结果/视线方向/帧链关系）——这是
  `shot-qc` 连贯性检查的验收基准；
- **参考资产**：本镜要挂的参考图（角色卡定稿图/场景圣经图/上一镜合格图 + 权重建议）；
- **验收要点**：本镜最重要的 1~2 个质量条件，出图后先对照它再决定烧不烧视频；
- 分镜时长写**成片时长**（3~4s/镜），生成粒度固定 5s/10s，后期裁剪；
- 台词/字幕短句化，每镜 ≤15 字；竖屏字幕放中下部安全区。

## 三、生产命令流

```bash
python skills/ip-character/scripts/shortvideo.py init ep01 --character kunkun --title "周一综合症"
python skills/shot-qc/scripts/qc.py init ep01       # 建镜头状态台账（全 planned）
# 人工/agent 填分镜表 →
python skills/ip-character/scripts/shortvideo.py plan ep01          # 校验
python skills/ip-character/scripts/shortvideo.py commands ep01 --video   # 逐镜命令
# 逐镜循环：出图 → shot-qc 连贯性检查（过=qc.py set image_approved）→ 烧视频 →
#            shot-qc 质量门控（过=qc.py set video_approved；败=--fail 记类型后返工）
python skills/ip-character/scripts/shortvideo.py check ep01         # 进度（带状态）
python skills/shot-qc/scripts/qc.py report ep01                     # 指标+失败统计
```

一致性要点：同集所有分镜都挂同一角色卡锁定块；每张出图后 Read 对比上一镜，
发现毛色/道具漂移立刻带参考图重跑（`--image <上一镜合格图URL> --scale 0.4`）。
失败归类与重试策略见 `skills/shot-qc/SKILL.md`（2 次失败必须换策略，不许盲重三次）。

## 四、后期合成（ffmpeg）

本机若无 ffmpeg：`winget install Gyan.FFmpeg`（或官方构建解压加 PATH）。
素材齐后（shots/S01.mp4 ... S04.mp4，均为带音轨或无声 5s）：

```bash
cd videos/ep01
# 1) 顺序拼接（先各裁到分镜时长，-t 按分镜表填）
for f in S01 S02 S03 S04; do ffmpeg -y -i shots/$f.mp4 -t 4 -c copy cuts/$f.cut.mp4; done
printf "file 'cuts/S01.cut.mp4'\nfile 'cuts/S02.cut.mp4'\nfile 'cuts/S03.cut.mp4'\nfile 'cuts/S04.cut.mp4'\n" > cuts/list.txt
ffmpeg -y -f concat -safe 0 -i cuts/list.txt -c copy cut.mp4
# 2) 铺 BGM（loop 到片长，音量压到 0.25，保留原声若）
ffmpeg -y -stream_loop -1 -i bgm.mp3 -i cut.mp4 -filter_complex \
  "[0:a]volume=0.25,atrim=0:15[a]" -map 1:v -map "[a]" -shortest final.mp4
# 3) 字幕（可选，srt → 硬字幕）
ffmpeg -y -i final.mp4 -vf "subtitles=ep01.srt:force_style='FontSize=16,MarginV=60'" final.sub.mp4
```

## 五、什么时候嵌套官方 skill

| 场景 | 调用 |
| --- | --- |
| 多素材精剪（多机位/花絮挑选、保台词、成片结构） | `video-agent-kit:video-edit-assembly`（官方插件，本机已装） |
| 语音/配音相关处理 | `video-agent-kit:video-speech-workflows` |
| 环境准备（ffmpeg/剪辑工具链） | `video-agent-kit:env-setup` |

我们的流水线负责「脚本→分镜→逐镜素材」；进入后期若镜头数多、有配音/字幕等复杂需求，
直接交棒给上面的 skill（把 `videos/<集名>/shots/` 作为素材目录传入）。

## 六、配音与 BGM 现状（重要）

即梦视频 3.0 接口**不保证出声音**（实测 720P 无音轨）。所以：
- BGM：后期铺（上面 ffmpeg 第2步），音量 0.2~0.3 别盖过字幕节奏；
- 人声旁白：火山 TTS 或 `video-speech-workflows` 生成语音轨再混；
- 让困困开口说话（对口型）：文档库有 OmniHuman 1.5 数字人接口，需单独接入（未来 provider）。

## 七、发布检查单

- [ ] 首帧即钩子（前3秒有信息量/冲突）
- [ ] 全片角色一致（逐镜对比过，status.csv 无未闭环 rework）
- [ ] 镜头衔接成立（方向/位置/视线合理，衔接锁逐对过）
- [ ] 运镜平滑且符合设计（R8 模板或文字运镜二选一，不混用）
- [ ] 声音帮助连续（音效桥/声音先于画面，BGM 无跳变）
- [ ] 字幕无错别字、在安全区
- [ ] BGM 音量 ≤0.3，无版权风险（用可商用曲库）
- [ ] 片尾有记忆点+关注钩子
- [ ] 导出 1080×1920、≤60s、封面用 S01 或单独出（R1 配方加"封面构图，留标题位"）
- [ ] 本集指标归档（qc.py report 截图/贴到 post-notes：首次通过率、失败分类）
