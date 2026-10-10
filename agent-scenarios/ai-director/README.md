# AI 编导场景包

把数字生命IP项目验证过的编导方法论（`director-script` / `ip-character` / `shot-qc` 三个 skill）
沉淀为千智平台的 AI 编导智能体。V2 期一（零平台开发）交付物，验收判据见
[产品文档](../../doc/prd/v2/15-ai-video-production.md)。

## 结构

```text
agent-scenarios/ai-director/
├── agent.yaml            # AI 编导智能体定义（模型/执行模式/提示词）
├── prompts/system.md     # 编导系统提示词（方法论蒸馏版，自含）
├── demo.yaml             # 本地自动验证脚本（harness 场景演示）
└── skills/               # 平台工作区技能包（导入用，与本地 skills 同源适配）
    ├── director-script/  # 编导方法论（纯知识技能）
    ├── ip-character/     # 角色卡 + R1~R8 配方 + 分镜工程脚手架（可执行：shortvideo/character）
    └── shot-qc/          # 镜头状态机与质量门控（可执行：qc init/set/report）
```

与本地原版的差异（数字生命IP项目 `skills/` 为原版，保持不动）：

1. 脚本工程根支持 `QIANZHI_SKILL_OUTPUT_DIR` 覆盖（平台执行时产物落输出目录），本地 CLI 用法不变；
2. `shot-qc/qc.py` 分镜表解析自包含（平台包之间不能跨包导入）；
3. 平台包不含 `env_check.py` / `latest_url.py` / ipgen 生成命令（依赖本地 venv 与即梦密钥，
   平台技能沙箱不可注入密钥——媒体生成等平台媒体节点上线后迁移）；
4. `jianying-auto`（剪映草稿）未打包：依赖 pyJianYingDraft 与本机剪映，保留在本地项目，
   平台化走期三服务化路线。

## 本地验证（两条路径）

### 路径 A：harness 场景演示（自动，验证智能体提示词与输出契约）

```bash
cd backend
uv run python ../scripts/run-scenario.py ../agent-scenarios/ai-director
```

前置：backend 可用模型配置（`default-llm`）。demo 两步断言：第一步输出「创意阐述 + 节拍表」，
拍板后第二步输出含「衔接入 / 验收要点」的 12 列分镜表。

### 路径 B：技能脚本双模式（验证工程脚手架）

```bash
# 平台模式模拟（产物落指定目录，等价 skill_runner 行为）
QIANZHI_SKILL_OUTPUT_DIR=/tmp/qc-test \
  python agent-scenarios/ai-director/skills/shot-qc/scripts/main.py   # 入口需 QIANZHI_SKILL_INPUT，见下
QIANZHI_SKILL_OUTPUT_DIR=/tmp/sv-test QIANZHI_SKILL_INPUT='{"tool":"shortvideo","argv":["init","ep01","--character","kunkun","--title","周一综合症"]}' \
  python agent-scenarios/ai-director/skills/ip-character/scripts/main.py

# 本地 CLI 模式（在数字生命IP项目内，行为与原版一致）
cd /d/AI/数字生命IP
python skills/shot-qc/scripts/qc.py init ep01
```

### 平台部署（工作区导入）

1. 分别打包上传工作区技能库（每技能一个 zip，目录名即包根）：

   ```powershell
   cd agent-scenarios/ai-director/skills
   Compress-Archive -Path director-script -Destination director-script.zip
   Compress-Archive -Path ip-character -Destination ip-character.zip
   Compress-Archive -Path shot-qc -Destination shot-qc.zip
   ```

2. 工作区审核通过（trust=verified）后创建「AI 编导」智能体：系统提示词用
   `prompts/system.md`，绑定上述三个技能；
3. 验证对话：一句话选题 → 创意阐述 + 节拍表 → 拍板 → 12 列分镜表 → `run_user_skill`
   建 shot-qc 台账。

## 期一验收对照（A1）

- 一句话选题 → 创意阐述 + 节拍表 → 拍板 → 12 列分镜表（含逐镜双提示词列）全流程跑通；
- 分镜表列名与 `shortvideo.py` 解析器一致（plan 校验通过）；
- shot-qc 台账 init/set/report 可在平台技能通道执行。
