/**
 * 千智 Mock 服务入口
 *
 * 启动方式:
 *   pnpm dev        — 开发模式（tsx watch 热重载）
 *   pnpm build && pnpm start — 生产模式
 */

import express from 'express';
import cors from 'cors';
import { loadAllScenarios, createRouter, getScenario, listScenarios } from './router';
import { createScenarioLoader } from './middleware/scenario-loader';
import { requestLogger } from './middleware/logger';

const PORT = Number(process.env.PORT) || 4100;
const DEFAULT_SCENARIO = process.env.DEFAULT_SCENARIO || '_default';

function main() {
  const app = express();

  // 基础中间件
  app.use(cors());
  app.use(express.json());
  app.use(express.urlencoded({ extended: true }));

  // 加载所有场景
  loadAllScenarios();

  // 场景识别中间件
  app.use(createScenarioLoader(getScenario, DEFAULT_SCENARIO));

  // 请求日志
  app.use(requestLogger);

  // 健康检查
  app.get('/_mock/health', (_req, res) => {
    res.json({
      status: 'ok',
      scenarios: listScenarios(),
      uptime: process.uptime(),
    });
  });

  // 动态路由
  app.use(createRouter());

  app.listen(PORT, () => {
    console.log(`
╔══════════════════════════════════════════╗
║  千智 Mock Server                        ║
║  http://localhost:${PORT}                  ║
║                                          ║
║  管理接口:                               ║
║  GET /_mock/health    — 健康检查         ║
║  GET /_mock/scenarios — 场景列表         ║
║                                          ║
║  场景切换:                               ║
║  Header: X-Mock-Scenario: <name>         ║
║  Query:  ?_scenario=<name>               ║
╚══════════════════════════════════════════╝
    `);
  });
}

main();
