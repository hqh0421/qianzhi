# 千智 Mock Server

独立的轻量级 Mock HTTP 服务，用于模拟客户业务系统接口。

## 快速开始

```bash
# 安装依赖
pnpm install

# 开发模式（热重载）
pnpm dev

# 构建 + 生产启动
pnpm build && pnpm start
```

默认端口 `4100`，可通过 `PORT` 环境变量修改。

## 场景切换

调用方通过以下方式指定场景：

```
Header:  X-Mock-Scenario: nbyh_whxjfz
Query:   ?_scenario=nbyh_whxjfz
```

不指定时使用 `_default` 场景。

## 管理接口

| 接口 | 说明 |
|------|------|
| `GET /_mock/health` | 健康检查 |
| `GET /_mock/scenarios` | 列出所有场景 |
| `GET /_mock/scenarios/:name/routes` | 列出场景的所有接口 |

## 目录结构

```
mock-server/
├── src/                  # 通用框架代码
│   ├── index.ts          # 入口
│   ├── router.ts         # 路由加载器
│   ├── types.ts          # 类型定义
│   ├── middleware/        # 中间件
│   └── utils/            # 工具（模板引擎、假数据）
├── scenarios/            # 业务场景（按文件夹隔离）
│   ├── _default/         # 默认兜底
│   ├── nbyh_whxjfz/            # 宁波银行外汇询价辅助
│   └── ...               # 按客户/行业扩展
└── docs/                 # 使用指南
```

## 添加新场景

1. 在 `scenarios/` 下创建新目录
2. 添加 `scenario.json`（场景元信息）
3. 在 `routes/` 下添加 JSON 文件定义接口
4. 如需复杂逻辑，添加 `handler.ts` 编程式路由

详见 `docs/how-to-add-scenario.md`。

## Docker 部署

```bash
docker build -t qianzhi-mock-server .
docker run -p 4100:4100 qianzhi-mock-server
```

或在千智 docker-compose 中添加 mock-server 服务。
