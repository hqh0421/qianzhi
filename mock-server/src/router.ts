/**
 * 动态路由加载器
 * 从 scenarios/ 目录扫描并加载所有场景，支持热更新
 */

import { Router } from 'express';
import type { Request, Response } from 'express';
import * as fs from 'fs';
import * as path from 'path';
import type { ScenarioMeta, RouteDefinition, LoadedScenario, CustomHandler, MatchCondition } from './types';
import { renderTemplate } from './utils/template';
import { simulateDelay } from './middleware/delay';

const SCENARIOS_DIR = path.resolve(__dirname, '../scenarios');

/** 场景注册表 */
const scenarios = new Map<string, LoadedScenario>();

/** 获取已加载的场景 */
export function getScenario(name: string): LoadedScenario | undefined {
  return scenarios.get(name);
}

/** 获取所有已加载的场景名称 */
export function listScenarios(): string[] {
  return Array.from(scenarios.keys());
}

/**
 * 扫描并加载所有场景
 */
export function loadAllScenarios(): void {
  scenarios.clear();

  if (!fs.existsSync(SCENARIOS_DIR)) {
    console.warn(`[mock-server] scenarios 目录不存在: ${SCENARIOS_DIR}`);
    return;
  }

  const dirs = fs.readdirSync(SCENARIOS_DIR, { withFileTypes: true })
    .filter((d) => d.isDirectory())
    .map((d) => d.name);

  for (const dirName of dirs) {
    try {
      loadScenario(dirName);
      console.log(`[mock-server] ✓ 已加载场景: ${dirName}`);
    } catch (err) {
      console.error(`[mock-server] ✗ 加载场景失败 [${dirName}]:`, err);
    }
  }

  console.log(`[mock-server] 共加载 ${scenarios.size} 个场景`);
}

/**
 * 加载单个场景
 */
function loadScenario(dirName: string): void {
  const scenarioDir = path.join(SCENARIOS_DIR, dirName);
  const metaPath = path.join(scenarioDir, 'scenario.json');

  // 读取 scenario.json
  let meta: ScenarioMeta;
  if (fs.existsSync(metaPath)) {
    meta = JSON.parse(fs.readFileSync(metaPath, 'utf-8'));
  } else {
    meta = { name: dirName, description: '未配置描述' };
  }

  // 读取 routes/*.json
  const routes: RouteDefinition[] = [];
  const routesDir = path.join(scenarioDir, 'routes');
  if (fs.existsSync(routesDir)) {
    const files = fs.readdirSync(routesDir).filter((f) => f.endsWith('.json'));
    for (const file of files) {
      try {
        const route: RouteDefinition = JSON.parse(
          fs.readFileSync(path.join(routesDir, file), 'utf-8'),
        );
        routes.push(route);
      } catch (err) {
        console.error(`[mock-server]  路由文件解析失败 [${file}]:`, err);
      }
    }
  }

  // 检查是否有编程式处理器（优先 handler.ts，其次 handler.js）
  let customHandler: CustomHandler | undefined;
  const tsHandler = path.join(scenarioDir, 'handler.ts');
  const jsHandler = path.join(scenarioDir, 'handler.js');
  const handlerPath = fs.existsSync(tsHandler) ? tsHandler : (fs.existsSync(jsHandler) ? jsHandler : null);
  if (handlerPath) {
    // eslint-disable-next-line @typescript-eslint/no-var-requires
    const handlerModule = require(handlerPath);
    if (typeof handlerModule.default === 'function') {
      customHandler = handlerModule.default;
    } else if (typeof handlerModule === 'function') {
      customHandler = handlerModule;
    }
  }

  scenarios.set(meta.name || dirName, {
    meta,
    routes,
    customHandler,
    dir: scenarioDir,
  });
}

/**
 * 创建 Express Router，将所有已加载场景注册为路由
 */
export function createRouter(): Router {
  const router = Router();

  // 管理端点：列出所有场景
  router.get('/_mock/scenarios', (_req: Request, res: Response) => {
    const list = Array.from(scenarios.entries()).map(([name, s]) => ({
      name,
      description: s.meta.description,
      version: s.meta.version,
      routes: s.routes.length,
      hasCustomHandler: !!s.customHandler,
    }));
    res.json({ scenarios: list });
  });

  // 管理端点：列出指定场景的所有接口
  router.get('/_mock/scenarios/:name/routes', (req: Request, res: Response) => {
    const scenario = scenarios.get(req.params.name as string);
    if (!scenario) {
      res.status(404).json({ error: `场景不存在: ${req.params.name}` });
      return;
    }
    res.json({
      scenario: scenario.meta.name,
      routes: scenario.routes.map((r) => ({
        method: r.method,
        path: r.path,
        name: r.name,
        description: r.description,
      })),
    });
  });

  // 为每个场景注册路由
  for (const [, scenario] of scenarios) {
    const baseUrl = scenario.meta.baseUrl || '';

    // JSON 配置式路由
    for (const route of scenario.routes) {
      const fullPath = baseUrl + route.path;
      const method = route.method.toLowerCase() as 'get' | 'post' | 'put' | 'patch' | 'delete';

      router[method](fullPath, async (req: Request, res: Response) => {
        try {
          // 选择匹配的响应
          const matched = selectResponse(route.responses, req);
          if (!matched) {
            res.status(404).json({ error: '无匹配的响应规则' });
            return;
          }

          // 延迟
          const delay = matched.delay ?? scenario.meta.baseDelay ?? 0;
          if (delay > 0) await simulateDelay(delay);

          // 模板渲染
          const body = renderTemplate(matched.body, req);

          // 设置自定义 headers
          if (matched.headers) {
            for (const [k, v] of Object.entries(matched.headers)) {
              res.setHeader(k, String(renderTemplate(v, req)));
            }
          }
          // 场景级默认 headers
          if (scenario.meta.headers) {
            for (const [k, v] of Object.entries(scenario.meta.headers)) {
              if (!res.getHeader(k)) {
                res.setHeader(k, String(renderTemplate(v, req)));
              }
            }
          }

          res.status(matched.status).json(body);
        } catch (err) {
          console.error(`[mock-server] 路由处理失败: ${route.method} ${fullPath}`, err);
          res.status(500).json({ error: 'Mock 路由处理内部错误' });
        }
      });
    }

    // 编程式自定义路由
    if (scenario.customHandler) {
      const subRouter = Router();
      scenario.customHandler(subRouter);
      router.use(baseUrl, subRouter);
    }
  }

  // 兜底 404
  router.use((req: Request, res: Response) => {
    res.status(404).json({
      error: 'Mock 接口未匹配',
      method: req.method,
      path: req.originalUrl,
      hint: '访问 GET /_mock/scenarios 查看可用场景',
    });
  });

  return router;
}

/**
 * 从多个响应定义中选择匹配项
 */
function selectResponse(responses: RouteDefinition['responses'], req: Request): typeof responses[0] | undefined {
  // 优先选择有 match 条件且匹配的
  for (const resp of responses) {
    if (resp.match && matchCondition(resp.match, req)) {
      return resp;
    }
  }
  // 回退到第一个无 match 条件的（默认响应）
  return responses.find((r) => !r.match) || responses[0];
}

/**
 * 检查请求是否满足匹配条件
 */
function matchCondition(match: MatchCondition, req: Request): boolean {
  for (const [key, expected] of Object.entries(match)) {
    let actual: unknown;

    if (key.startsWith('query.')) {
      actual = req.query[key.slice(6)] ?? null;
    } else if (key.startsWith('body.')) {
      actual = req.body?.[key.slice(5)] ?? null;
    } else if (key.startsWith('headers.')) {
      actual = req.headers[key.slice(8).toLowerCase()] ?? null;
    } else if (key.startsWith('params.')) {
      actual = req.params[key.slice(7)] ?? null;
    } else {
      actual = req.query[key] ?? req.body?.[key] ?? null;
    }

    // 特殊值
    if (expected === 'notEmpty') {
      if (!actual || (typeof actual === 'string' && actual.trim() === '')) return false;
      continue;
    }
    if (expected === 'empty' || expected === null) {
      if (actual && actual !== '' && actual !== null) return false;
      continue;
    }

    // 值比较
    if (String(actual) !== String(expected)) return false;
  }
  return true;
}
