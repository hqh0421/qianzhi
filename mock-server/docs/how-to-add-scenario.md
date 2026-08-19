# 如何添加新的 Mock 场景

## 必须：编写场景 README

每个业务场景完成后，必须在场景目录下编写 `README.md`，包含以下三部分内容：

1. **业务场景解读**：业务背景、核心流程、关键业务规则、数据角色说明
2. **模拟接口清单**：所有接口的列表（路径、方法、说明、请求体），附调用示例
3. **技术架构设计**：架构图、状态管理方式、与原始系统的对应关系（如有迁移）

参考示例：`scenarios/nbyh_whxjfz/README.md`

## 快速开始

在 `scenarios/` 目录下创建新文件夹，按以下两种方式之一添加接口：

### 方式一：JSON 配置（简单接口）

适用于静态响应、简单模板替换的场景。

**1. 创建场景目录和元信息**

```
scenarios/crm-demo/
├── scenario.json          # 场景元信息
└── routes/
    ├── customer.list.json
    └── customer.detail.json
```

**scenario.json:**

```json
{
  "name": "crm-demo",
  "description": "CRM 客户关系管理演示",
  "version": "1.0.0",
  "baseDelay": 200,
  "baseUrl": "/api/crm"
}
```

**routes/customer.list.json:**

```json
{
  "name": "查询客户列表",
  "method": "GET",
  "path": "/customers",
  "description": "分页查询客户列表",
  "request": {
    "query": {
      "page": { "type": "number", "default": 1 },
      "pageSize": { "type": "number", "default": 10 }
    }
  },
  "responses": [
    {
      "name": "成功",
      "status": 200,
      "body": {
        "code": 0,
        "data": {
          "total": 100,
          "items": [
            {
              "id": "CUST-{{increment}}",
              "name": "{{companyName}}",
              "contact": "{{chineseName}}",
              "phone": "{{phoneNumber}}"
            }
          ]
        }
      }
    }
  ]
}
```

### 方式二：编程式路由（复杂业务逻辑）

适用于需要内存状态、条件判断、多步骤流程的场景。

**1. 创建 handler.ts**

```typescript
// scenarios/my-scenario/handler.ts
import { Router } from 'express';
import type { Request, Response } from 'express';

// 内存状态
const orders: any[] = [];

export default function registerRoutes(router: Router): void {
  router.get('/orders', (req: Request, res: Response) => {
    res.json({ code: 0, data: orders });
  });

  router.post('/orders', (req: Request, res: Response) => {
    const order = { id: orders.length + 1, ...req.body, status: 'created' };
    orders.push(order);
    res.json({ code: 0, data: order });
  });
}
```

**2. 同时可以有 JSON 路由**

`handler.ts` 和 `routes/*.json` 可以共存。JSON 路由先注册，handler 路由后注册。

### 方式三：混合使用

复杂场景可以同时使用两种方式：
- `routes/*.json` — 简单查询、静态数据
- `handler.ts` — 有状态操作（创建、修改、流程控制）

## 模板变量

在 JSON 路由的 `body` 中可以使用以下变量：

| 变量 | 说明 | 示例 |
|------|------|------|
| `{{chineseName}}` | 随机中文姓名 | 张伟 |
| `{{phoneNumber}}` | 随机手机号 | 13812345678 |
| `{{companyName}}` | 随机公司名 | 杭州星辰科技有限公司 |
| `{{email}}` | 随机邮箱 | user123@example.com |
| `{{idCard}}` | 随机身份证号 | 330106199001011234X |
| `{{address}}` | 随机地址 | 浙江省杭州市某某路123号 |
| `{{uuid}}` | UUID | 550e8400-e29b... |
| `{{datetime}}` | 当前时间 | 2026-08-19T10:30:00Z |
| `{{$timestamp}}` | Unix 时间戳 | 1755612600 |
| `{{increment}}` | 自增序号 | 1, 2, 3... |
| `{{number:100,9999}}` | 随机数 | 4523 |
| `{{enum:A,B,C}}` | 枚举随机 | B |
| `{{query.xxx}}` | 引用请求参数 | 透传 |
| `{{body.xxx}}` | 引用请求体 | 透传 |

## 响应匹配规则

`responses` 数组中可以定义多个响应，通过 `match` 条件选择：

```json
{
  "responses": [
    {
      "name": "按关键词搜索",
      "match": { "query.keyword": "notEmpty" },
      "status": 200,
      "body": { "data": "搜索结果..." }
    },
    {
      "name": "默认返回全部",
      "status": 200,
      "body": { "data": "全部数据..." }
    }
  ]
}
```

**match 条件语法：**

| 条件 | 含义 |
|------|------|
| `"query.keyword": "notEmpty"` | 参数非空 |
| `"query.keyword": null` | 参数为空/不存在 |
| `"query.type": "vip"` | 参数等于指定值 |
| `"body.action": "submit"` | 请求体字段等于指定值 |

## 场景切换

调用方通过以下方式指定场景：

```bash
# Header 方式
curl -H "X-Mock-Scenario: crm-demo" http://localhost:4100/api/crm/customers

# Query 参数方式
curl http://localhost:4100/api/crm/customers?_scenario=crm-demo
```

## 开发调试

```bash
# 启动开发模式（自动热重载）
cd mock-server
pnpm dev

# 查看已加载的场景
curl http://localhost:4100/_mock/scenarios

# 查看某场景的接口列表
curl http://localhost:4100/_mock/scenarios/nbyh_whxjfz/routes
```
