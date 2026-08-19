/**
 * Mock 服务核心类型定义
 */

/** 场景元信息 — 对应 scenarios/<name>/scenario.json */
export interface ScenarioMeta {
  name: string;
  description?: string;
  version?: string;
  baseDelay?: number;
  baseUrl?: string;
  headers?: Record<string, string>;
}

/** 请求参数定义 */
export interface ParamDef {
  type: 'string' | 'number' | 'boolean' | 'array';
  default?: unknown;
  optional?: boolean;
  enum?: string[];
}

/** 路由请求定义 */
export interface RouteRequest {
  query?: Record<string, ParamDef>;
  body?: Record<string, ParamDef>;
  headers?: Record<string, ParamDef>;
}

/** 匹配条件 — 用于在多个 response 中选择 */
export interface MatchCondition {
  [key: string]: string | number | boolean | null;
}

/** 单个响应定义 */
export interface RouteResponse {
  name?: string;
  match?: MatchCondition;
  status: number;
  delay?: number;
  headers?: Record<string, string>;
  body: unknown;
}

/** 路由定义 — 对应 routes/*.json */
export interface RouteDefinition {
  name?: string;
  method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  path: string;
  description?: string;
  request?: RouteRequest;
  responses: RouteResponse[];
}

/** 自定义处理器 — 场景可注册编程式路由（用于复杂业务逻辑） */
export type CustomHandler = (router: import('express').Router) => void;

/** 已加载的场景 */
export interface LoadedScenario {
  meta: ScenarioMeta;
  routes: RouteDefinition[];
  customHandler?: CustomHandler;
  dir: string;
}
