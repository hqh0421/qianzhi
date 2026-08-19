# 模型设置页无样式重构专项清单

基线提交：`78f3bb6`

范围：`frontend/app/settings/models`、`frontend/lib/model-catalog.ts` 及后续新增的 `frontend/features/model-settings`。本阶段只重组前端所有权，不改变模型目录接口、凭据掩码语义、自动测试队列、DOM、样式或图标资源。

## 1. 当前结构与职责

- 路由 `app/settings/models/page.tsx`：24 行，只组合返回链接、`/ragflow/iconfont.js` Script 与 `ModelProviderSettings`。
- 主组件 `components/model-provider-settings.tsx`：820 行，集中 13 组 state、1 个 ref、2 个 effect、4 个 memo、8 个请求调用点、目录持久化、连接测试、默认/启停、表单动作及三块页面展示。
- 既有展示组件：`provider-card.tsx` 137 行、`default-model-select.tsx` 39 行、`provider-icon.tsx` 78 行。
- 既有弹窗集合：`provider-modals.tsx` 574 行，包含 model/credential/delete 以及当前主组件未调用的 custom provider modal；迁移只能整体保留导出，不在本阶段删除兼容能力。
- 样式 `page.css`：425 行，基线 blob `e05e793e3253d42fd28d7cf3fd4453833831c770`。
- 模型目录源 `lib/model-catalog.ts`：持有 DTO、内置供应商集合、labels/default catalog 与 deep clone；现有 workflow/knowledge 等消费者要求保留兼容出口。

## 2. 状态、副作用与派生边界

主组件的 13 组 state：catalog、loading、saving、error、query、modelTypeFilter、modelForm、credentialForm、pendingModelDelete、pendingProviderDelete、testingModelId、testResults、autoTestTrigger。

`pendingAutoTests` ref 与 autoTestTrigger effect 组成不可拆散的顺序队列：保存凭据会排入供应商全部模型，保存模型会排入持久化后的目标模型；effect 逐个 shift、写 testing/error/results，遇 `thinkingDisabled` 更新 catalog 并发 toast，cleanup 只设置 cancelled，不能改为并行、Promise.all 或 AbortController。

mount effect 只调用 `loadCatalog()`。四个 memo 分别负责 searchedProviders、availableProviders、providerTypeCounts、defaultModels；configuredProviders/enabledModels/modelsForType 仍是 render 派生。迁移不得改变 trim/lowercase 字段集合、filter 次序、enabled/default 条件或 type counts 基准。

## 3. API 与动作契约

当前 8 个请求调用点收敛到四类路径：

- GET/PUT `/model/catalog`：读取与整体持久化；
- POST `/model/providers/test`：手动、silent 前置校验与自动队列测试；payload 必须保留 providerId/modelType/baseUrl/fullUrl/model/apiKey/thinkingMode/modelId；
- PUT `/model/catalog/default`：设置或以空 modelId 清除默认；
- PATCH `/model/catalog/models/${model.id}/enabled`：启停，启用前必须 silent test。

必须冻结 built-in provider 清空与 custom provider 删除差异、provider/model credential 继承与 opaque mask、fullUrl null/boolean 三态、create ID/createdAt 时机、头部插入与原位 map、save 成功才关 modal/排自动测试、test result key、thinking 自动关闭/toast、默认模型与启用前测试顺序。

## 4. DOM、CSS 与资源冻结

FR-070-04 禁止修改 `app/settings/models/page.css`、`public/ragflow`/iconfont、可见文案、Lucide/iconfont 图标及尺寸、className、DOM 直接子级和响应式行为。重点冻结：

- route 的 `.modelSettingsPage.settingsShell > .settingsWorkspace`、top bar 与 Script；
- fragment 下 page notices、`.providerWorkspace > .providerContent + aside.providerCatalog` 及弹窗顺序；
- default panel rows/help/select、configured ProviderCard、catalog search/type filters/article 键盘语义；
- provider/model actions 的 stopPropagation、disabled/title/aria；
- modal overlay click/stopPropagation、dialog role、字段次序与 disabled；
- provider SVG symbol/img fallback 和 `/ragflow/iconfont.js` 加载策略。

当前没有模型设置专项 screenshot 或 API/交互 characterization，不能先迁移主组件。

## 5. 十一步最小迁移顺序

| 步骤 | 迁移单元 | 允许范围 | 主要门禁 |
| :--- | :--- | :--- | :--- |
| FR-070-04-01 | 页面审计 | 本清单与进度台账 | 只改文档 |
| FR-070-04-02 | 冻结基线 | auth/model API mock、桌面截图、搜索/筛选、CRUD/default/toggle/test/modal 交互 | TypeScript、模型页与完整视觉/交互 |
| FR-070-04-03 | 纯 model/types | 搜索/统计/default/options、catalog update、form/payload 纯转换；兼容 re-export | 纯函数与视觉/API |
| FR-070-04-04 | model settings API 门面 | 四类 path、8 个调用点、typed payload；不动 state/JSX | path/body/method 契约 |
| FR-070-04-05 | 叶子组件归属 | 原样迁移 ProviderIcon、DefaultModelSelect、ProviderCard 到 feature | DOM/图标/select/card 交互 |
| FR-070-04-06 | 弹窗归属 | 原样迁移完整 provider-modals 与全部导出 | modal DOM/overlay/form/disabled |
| FR-070-04-07 | 页面展示壳 | 抽 notices/default/configured/catalog 和 modal composition，无状态 props | 搜索/筛选/键盘/视觉 |
| FR-070-04-08-00 | controller 审计 | 13 state、ref、2 effect、4 memo、actions 完整闭包 | 只改文档 |
| FR-070-04-08-01 | controller | 审计证明等价后整体搬运 | queue 时序、CRUD/default/toggle/test、完整视觉 |
| FR-070-04-09 | 路由/feature 所有权复扫 | route 只组合 Script/back link/feature；清理 app-local import，不删兼容出口 | 依赖方向、TypeScript/视觉 |
| FR-070-04-10 | 阶段收口 | 职责、API、行数、CSS/public、完整门禁复扫 | 纯文档提交 |

每步独立提交并推送。若需要修改 CSS、资源、浏览器 DOM wrapper，或修复队列/error/mask 行为才能迁移，立即回退并缩小边界。

## 6. 目标所有权

```text
app/settings/models/page.tsx
  -> features/model-settings/components/*
  -> features/model-settings/hooks/use-model-settings-controller.ts
features/model-settings/hooks
  -> features/model-settings/api/model-settings.ts
  -> features/model-settings/model/model-settings.ts
features/model-settings/components
  -> props + model types/constants
lib/model-catalog.ts
  -> temporary compatibility re-exports/default catalog consumers
```

该阶段不改后端，不引入依赖，不改凭据安全策略，不提前触碰知识库、node panel 或 workflow 的 model catalog 消费者；无调用兼容出口留到 FR-080 统一清理。

## 7. 迁移记录

- FR-070-04-01：已完成 24 行路由、820 行主组件、13 state/1 ref/2 effect/4 memo、8 请求点、既有 4 个组件文件、425 行 CSS 与资源/消费者审计；确定上述十一步顺序，运行代码零改动。
- FR-070-04-02：已新增稳定 auth/model catalog mock、1440×900 `model-settings-page` 截图与 5 项 characterization tests；覆盖搜索/筛选/modal、create/persist/auto-test、manual/default/toggle、credential/delete 契约。模型专项 `5 passed`、联合视觉/交互 `27 passed`，生产 TS/TSX、CSS/public 零改动。
- FR-070-04-03：form/pending types、表单 mapping、provider/catalog 查找更新、搜索/筛选/type count/enabled/default/options 已迁入 126 行纯 model；主组件 820→768 行，app-local modals 暂保 type re-export。纯 model `6 passed`、模型合计 `11 passed`、联合 `27 passed`，CSS/public 零改动。
- FR-070-04-04：四类 model settings path、test/default/enabled payload 与 typed response 已集中到 48 行 API facade，主组件 8 个调用点等价切换且不再直连 `lib/api`。model/API/页面 `14 passed`、联合 `27 passed`，CSS/public 零改动。
- FR-070-04-05：ProviderIcon 78 行、DefaultModelSelect 39 行、ProviderCard 137 行已原样迁入 feature components；主组件与共享 ModelCatalogSelect 消费者更新为单向 feature import，内部 JSX/state/props 零改动。定向 `14 passed`、联合 `27 passed`，CSS/public 零改动。
- FR-070-04-06：FR-070-04-03 迁出 form types 后剩余的 546 行 provider-modals 已原样迁入 feature components；五个 modal、三类 compatibility type export、preset effect、overlay/role/form/disabled 全部保留。定向 `14 passed`、联合 `27 passed`，CSS/public 零改动。
- FR-070-04-07：notices/default/configured/catalog 与四类 modal composition 已以 Fragment 迁入 185 行无状态 ModelSettingsView；主组件 768→626 行，13 state/ref/effects/memo/actions 未动。定向 `14 passed`、联合 `27 passed`，CSS/public 零改动。

## 8. Controller 闭包审计（FR-070-04-08-00）

单一 `useModelSettingsController` 将整体持有 catalog/loading/saving/error、query/modelTypeFilter、modelForm/credentialForm/pendingModelDelete/pendingProviderDelete、testingModelId/testResults/autoTestTrigger 共 13 组 state，以及 pendingAutoTests ref。

两个 effect 不可拆分或优化：mount effect 无依赖调用 loadCatalog；queue effect 仅依赖 trigger，顺序 shift ref 中测试，逐项设置 testing/error/results，thinkingDisabled 更新 catalog/toast，cleanup 只设置 cancelled。保存凭据先捕获全部模型测试信息、persist 成功才关 modal并 push/trigger；保存模型在 create 分支现场生成 ID/createdAt，persist 成功后按服务端 catalog 重新解析 resultKey 再 push/trigger。

load/persist、catalog helper closure、silent/manual test、provider delete、三类 open、credential/model save、model delete、default set/clear、enable pretest/toggle 共 15 组动作与四个 memo 整体迁入。hook 无业务输入，只依赖 feature API/model、model catalog defaults 与 toast store；输出值/setters/actions供 ModelSettingsView 适配器组合，不暴露 queue ref 或通用 API。

FR-070-04-08-01 已按上述边界完成：13 state、queue ref、两个 effect、四个 memo 与 15 组动作整体迁入 625 行 `useModelSettingsController`；app-local 适配器降至 8 行且无状态/副作用/API。定向 `14 passed`、联合 `27 passed`，CSS/public 零改动。

FR-070-04-09 已把 8 行适配器迁入 feature，24 行 route 直接 import feature；app route 目录只剩 page.tsx/page.css，全前端无旧 app components 或 feature→app 反向依赖。route DOM/Script、定向 `14 passed`、联合 `27 passed` 与 CSS/public 均保持。

## 9. 阶段收口（FR-070-04-10）

FR-070-04 十一步全部完成。24 行 route 只组合原 Link/Script/DOM 与 8 行 feature adapter；feature 内由 185 行无状态 view、625 行 controller、48 行 API、126 行 model 及原样归属的 leaf/modals 组成，依赖单向且 app-local components 已清空。

阶段起点 `78f3bb6` 与最终代码基线 `5a306ba` 的模型设置 CSS blob 同为 `e05e793e3253d42fd28d7cf3fd4453833831c770`，CSS/public 零变化；最终门禁为 TypeScript、定向 `14 passed`、联合视觉/交互 `27 passed`。model catalog 与 modal compatibility 出口留待 FR-080，下一步进入 FR-070-05 集成中心审计。
