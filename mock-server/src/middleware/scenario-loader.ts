/**
 * 场景加载中间件
 * 从请求中识别当前场景，并将场景信息附加到 req 对象
 */

import type { Request, Response, NextFunction } from 'express';
import type { LoadedScenario } from '../types';

declare global {
  namespace Express {
    interface Request {
      scenario?: LoadedScenario;
      scenarioName?: string;
    }
  }
}

const SCENARIO_HEADER = 'x-mock-scenario';
const SCENARIO_QUERY = '_scenario';

/**
 * 创建场景加载中间件
 * @param getScenario 根据名称获取已加载的场景
 * @param defaultName 默认场景名称
 */
export function createScenarioLoader(
  getScenario: (name: string) => LoadedScenario | undefined,
  defaultName: string,
) {
  return (req: Request, _res: Response, next: NextFunction) => {
    const name =
      (req.headers[SCENARIO_HEADER] as string) ||
      (req.query[SCENARIO_QUERY] as string) ||
      defaultName;

    const scenario = getScenario(name);
    if (scenario) {
      req.scenario = scenario;
      req.scenarioName = name;
    } else {
      req.scenarioName = name;
    }

    next();
  };
}
