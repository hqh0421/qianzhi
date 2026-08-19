# 文件页无样式重构清单

更新时间：2026-08-16
适用阶段：FR-070-02
基线提交：`249c414`

## 1. 当前边界

入口 `frontend/app/files/page.tsx` 共 496 行，配套 `page.css` 共 758 行。当前页面同时承担：

- `FileItem`、列表响应、排序字段/方向和筛选项定义；
- 文件大小、扩展名、文件夹判断、文件类型/颜色、图标和可编辑性判断；
- 22 组页面 state 与 1 个文件 input ref；
- 文件列表加载、250ms 搜索防抖、归属/类型过滤、文件夹优先排序和统计；
- 8 类列表/上传/新建文件/新建文件夹/删除/内容读取/内容保存/下载入口；
- 文件夹进入/面包屑返回及搜索重置；
- 顶部导航、标题、统计、筛选、列表、空态、编辑/创建/删除弹窗全部 JSX；
- `fetch`、CSRF header、FormData、alert、window timer 和文件 input reset 副作用。

当前不存在 `features/files`，也没有文件页专属 Playwright 截图或关键交互测试。FR-070-02 必须先建立保护，再迁移代码。

## 2. 请求与行为冻结

| 行为 | 方法与路径 | 参数/body | 时序与错误语义 |
| :--- | :--- | :--- | :--- |
| 列表 | `GET /api/v1/files/workspace/list` | 固定 `limit=300`；可选 `folder_id`、trim 后的 `search` | `cache: no-store`；开始 loading；异常清空列表；finally 结束 loading；当前未按 `res.ok` 分支 |
| 上传 | `POST /api/v1/files/workspace/upload` | 可选 query `folder_id`；FormData 字段 `file`；仅 CSRF headers | 成功 reload；失败读取 `detail`/alert；finally 清 uploading 并重置 input value |
| 新建文件 | `POST /api/v1/files/workspace/create` | JSON `{name, content:'', folder_id, resource_scope}` | trim 名称；成功 reload 后关闭弹窗；错误 alert；finally 清 creating |
| 新建文件夹 | `POST /api/v1/files/workspace/folder` | 与新建文件相同 body | 同上 |
| 删除 | `DELETE /api/v1/files/workspace/:id` | CSRF headers | 成功 reload 后清 deleteTarget；错误读取 detail/alert |
| 读取内容 | `GET /api/v1/files/workspace/:id/content` | `cache: no-store` | 成功按 id/name/content 打开编辑器；失败固定 alert |
| 保存内容 | `PUT /api/v1/files/workspace/:id/content` | JSON `{content}` + JSON/CSRF headers | 成功先关编辑器再 reload；失败固定 alert；finally 清 saving |
| 下载 | 浏览器导航 `GET /api/v1/files/workspace/:id/download` | anchor href | 仅非文件夹展示，不改为 fetch/Blob |

其他冻结行为：

- 搜索输入 250ms 后 trim 写入 `debouncedSearch`，由 `loadFiles` 依赖触发服务端查询；类型、归属仅客户端过滤。
- 所有排序均保持文件夹优先；名称/类型使用 `zh-Hans-CN`，时间按时间戳，方向只作用于同类项目比较结果。
- `resource_scope` 缺省按 team；chat 类型由 `metadata.source === 'chat_attachment'` 判断。
- 进入文件夹把当前 `{id,name}` 压栈并清搜索；根/面包屑返回保持现有 slice 规则和搜索重置。
- 创建文件/文件夹每次重置名称、scope 为 team；overlay 在 creating 时不可通过背景关闭。
- 编辑 overlay 点击关闭、modal stopPropagation；删除 overlay/background 与 alertdialog 语义保持。
- 文件夹行继续支持 click、Enter、Space；actions 区 stopPropagation，避免下载/编辑/删除触发进入文件夹。

## 3. CSS、DOM 与视觉冻结

FR-070-02 禁止修改 `frontend/app/files/page.css`、任何 public 资源、可见文案、className 和响应式行为。以下 DOM 约束尤其敏感：

- `.filesPage > .filesShell` 与 editor/create/delete overlays 均为页面根直接子级；
- `.filesCards.filesList .filesCard` 使用七列固定 grid，`.filesCardTop` 和 `.filesCardFooter` 依赖 `display: contents` 把后代放入父 grid；
- footer 三个 span 依赖 `:nth-child(1..3)` 固定到第 4、5、6 列，元素数量与顺序不得变化；
- actions 显隐依赖 `.filesCard:hover/.filesCard:focus-within .filesCardActions`，actions wrapper 不得删除或移动；
- header、controls、stats、列表和弹窗在 760/900px media query 下有固定折行/grid 规则；
- editor overlay z-index 200，create/delete overlay z-index 90，不能调整层级；
- create scope 的 active class、radio checked 与 label/input/span/small 邻接结构必须保持。

FR-070-02-02 建立基线时至少冻结桌面 `/files` 列表截图，并覆盖搜索防抖 query、筛选/排序、文件夹导航、创建 overlay、编辑 overlay、删除确认和请求路径/方法。

## 4. 最小迁移顺序

| 步骤 | 迁移单元 | 允许范围 | 主要门禁 |
| :--- | :--- | :--- | :--- |
| FR-070-02-01 | 页面审计 | 本清单、依赖清单、进度台账 | 只改文档 |
| FR-070-02-02 | 文件页冻结基线 | 文件页 mock、截图和关键交互测试 | TypeScript、文件页视觉/交互、现有完整基线 |
| FR-070-02-03 | 纯 model/types | DTO、filters、size/kind/type/editable、过滤排序统计；不动 JSX/state/API | 纯函数测试、API/视觉/交互 |
| FR-070-02-04 | files API 门面 | 路径/请求 helper 与页面等价调用；不移动 state/JSX | API 契约、mock 请求次数/参数、视觉 |
| FR-070-02-05 | Header/Stats/Controls | 只搬运顶部、统计、面包屑和 controls 展示；props/callbacks 注入 | DOM/截图/搜索筛选交互 |
| FR-070-02-06 | FileList | 原样搬运 loading/empty/header/items 与 folder/action callbacks | grid DOM、键盘、下载/edit/delete、视觉 |
| FR-070-02-07 | 三个 Dialog | editor/create/delete DOM 与 props/callbacks；不移动 controller | overlay/stopPropagation/disabled/视觉 |
| FR-070-02-08-00 | controller 审计 | 复核 22 组 state、load/effects/actions 闭包，决定单一 hook 输入输出 | 只改文档 |
| FR-070-02-08-01 | files controller | 仅在审计证明等价后整体搬运数据/副作用闭包 | API 次数/参数、交互、视觉 |
| FR-070-02-09 | 阶段收口 | 职责、行数、依赖、CSS/public、全量门禁复扫 | 纯文档提交 |

每步独立提交并推送。若组件抽离需要新增 wrapper 或修改 CSS 才能保持布局，立即回退该步并缩小边界。

## 5. 所有权目标

目标结构为：

```text
app/files/page.tsx
  -> features/files/components/*
  -> features/files/hooks/use-files-controller.ts
features/files/hooks
  -> features/files/api/files.ts
  -> features/files/model/files.ts
features/files/components
  -> props + features/files/model types/helpers
```

页面最终只保留 feature 组合和浏览器输入边界。API 门面必须继续请求现有 `/api/v1/files/workspace/**` 路径，不迁移代理/后端协议，不引入新依赖。

## 6. 迁移记录

- FR-070-02-02：已在生产代码零改动前提下新增稳定文件/文件夹 mock、1440×900 `files-page.png` 和 4 项文件页交互/请求测试；文件页专项 `4 passed`，完整视觉/交互套件提升至 `16 passed`。覆盖下载 href、搜索 query、筛选排序、键盘导航、文件/文件夹创建、上传、编辑和删除；CSS/public 零改动。
- FR-070-02-03：DTO、filters、size/extension/folder/kind/type/editable、filter-sort 与 stats 已迁入 116 行纯 model；页面仅改 import/useMemo 调用并降至 410 行，JSX/state/effect/API 不变。model `6 passed`、完整视觉/交互 `16 passed`，CSS/public 零改动。
- FR-070-02-04：8 类直接 fetch/download 路径已迁入 68 行 files API 门面；页面降至 400 行并无直接 fetch/CSRF/硬编码 files path，action/state/error/reload 时序不变。model/API `9 passed`、完整视觉/交互 `16 passed`，CSS/public 零改动。
- FR-070-02-05：顶部 breadcrumb/header/actions/stats 以 Fragment 原样迁入 `FilesPageHeader`，panel options/controls 原样迁入 `FilesOptions`；页面降至 347 行，直接子级、file input ref 与所有 state/actions 不变。model/API `9 passed`、完整视觉/交互 `16 passed`，CSS/public 零改动。
- FR-070-02-06：loading/empty/list 三个互斥分支已原样迁入无 wrapper 的 `FilesList`；filesList 直接子级、display:contents 后代、footer span 顺序与 folder/actions 事件保持，页面降至 262 行。model/API `9 passed`、完整视觉/交互 `16 passed`，CSS/public 零改动。
- FR-070-02-07：editor/create/delete overlay/modal 已分别迁入三个无状态 Dialog；条件根仍为 filesPage 直接子级，页面保留全部 state/actions。model/API `9 passed`、完整视觉/交互 `16 passed`，CSS/public 零改动。
- FR-070-02-08-01：22 组 state、ref、load/debounce effects、memos 与全部 actions 已整体迁入唯一无入参 `useFilesController`；页面降至 97 行纯组合层，不再直接依赖 React state/effect、files API/model。新增文件夹内 create/upload `folder_id` 与 upload input reset 断言；model/API `9 passed`、完整视觉/交互 `17 passed`，CSS/public 零改动。
- FR-070-02-09：最终复扫确认 97 行页面只组合六个 components 与单一 controller，所有请求集中于 files API，model/components/hook 依赖方向符合目标。当前 `frontend` 新路径 TypeScript、model/API `9 passed`、完整视觉/交互 `17 passed`；文件页 CSS 与 `249c414` 初始 blob 完全一致，阶段正式收口。

## 7. Controller 审计结论

展示边界稳定后，文件页为 262 行，剩余逻辑是一个连续闭包：22 组 state、1 个 file input ref、`loadFiles`、load/search 两个 effect、display/stats 两个 memo，以及上传、创建、删除、文件夹导航、编辑读写 actions。

禁止拆成 upload/navigation/editor/dialog 等多个相互调用的 hook。它们共同依赖 `loadFiles`、`currentFolderId`、搜索复位和弹窗 state；upload 还依赖同一 file input ref 的 finally reset。FR-070-02-08-01 采用唯一且无外部输入的 `useFilesController()`，整体搬运：

- 原顺序声明的 22 组 state 与 file input ref；
- load callback、load effect、250ms debounce effect；
- displayItems/stats memo；
- upload/new file/new folder/create/delete；
- folder push、breadcrumb slice 与 search/debouncedSearch 复位；
- editor open/read/content/save/close；
- 组件所需 setters/open/close/toggle callbacks。

页面最终只组合 `FilesPageHeader`、`FilesOptions`、`FilesList` 和三个 Dialog，不直接依赖 files API/model 或 React state hooks。controller 迁移必须保持 load dependencies、setter 顺序、reload/close 顺序、finally/ref reset 和错误文案，禁止同时增加 AbortController、reducer 或请求竞争修复。

代码步骤需在既有门禁上增强文件夹内 create/upload 的 `folder_id` 和 upload input reset 断言，以证明迁移后的 actions 捕获当前 folder/ref，而非旧闭包。

## 8. 阶段收口结论

FR-070-02 十步已全部完成。最终所有权与第 5 节目标一致：route page 只组合，controller 持有浏览器状态与副作用，API 门面独占网络契约，model 持有确定性规则，components 保留原 DOM。文件页不再需要结构迁移；任何 stale request、错误策略、可访问性或视觉调整都必须作为独立功能项目处理，不能混入后续无样式重构。
