/**
 * 模板变量替换引擎
 * 支持 {{变量名}} 语法，可引用请求参数和内置假数据生成器
 */

import { faker } from './faker';
import type { Request } from 'express';

/**
 * 解析并替换模板中的 {{变量}}
 * 支持嵌套对象和数组的递归替换
 */
export function renderTemplate(template: unknown, req: Request): unknown {
  if (template === null || template === undefined) return template;
  if (typeof template === 'string') return renderString(template, req);
  if (Array.isArray(template)) return template.map((item) => renderTemplate(item, req));
  if (typeof template === 'object') {
    const result: Record<string, unknown> = {};
    for (const [key, value] of Object.entries(template as Record<string, unknown>)) {
      result[key] = renderTemplate(value, req);
    }
    return result;
  }
  return template;
}

function renderString(str: string, req: Request): string | number | boolean {
  // 检查是否整个字符串就是一个变量引用（返回原始类型）
  const fullMatch = str.match(/^\{\{(.+)\}\}$/);
  if (fullMatch) {
    const value = resolveVariable(fullMatch[1].trim(), req);
    if (value !== undefined && value !== null) return value as string | number | boolean;
  }

  // 否则做字符串内替换
  return str.replace(/\{\{(.+?)\}\}/g, (_match, expr: string) => {
    const value = resolveVariable(expr.trim(), req);
    return value !== undefined ? String(value) : _match;
  });
}

function resolveVariable(expr: string, req: Request): unknown {
  // 引用请求参数: query.xxx / body.xxx / headers.xxx / params.xxx
  if (expr.startsWith('query.')) {
    const key = expr.slice(6);
    return req.query[key] ?? '';
  }
  if (expr.startsWith('body.')) {
    const key = expr.slice(5);
    return getNestedValue(req.body, key) ?? '';
  }
  if (expr.startsWith('headers.')) {
    const key = expr.slice(8);
    return req.headers[key.toLowerCase()] ?? '';
  }
  if (expr.startsWith('params.')) {
    const key = expr.slice(7);
    return req.params[key] ?? '';
  }

  // 内置变量
  switch (expr) {
    case 'chineseName':
      return faker.chineseName();
    case 'phoneNumber':
      return faker.phoneNumber();
    case 'companyName':
      return faker.companyName();
    case 'email':
      return faker.email();
    case 'idCard':
      return faker.idCard();
    case 'address':
      return faker.address();
    case 'uuid':
    case '$uuid':
      return faker.uuid();
    case 'datetime':
    case '$datetime':
      return faker.datetime();
    case 'timestamp':
    case '$timestamp':
      return Math.floor(Date.now() / 1000);
    case 'increment':
    case '$increment':
      return faker.increment();
    default:
      break;
  }

  // 函数式变量
  const numberMatch = expr.match(/^number:(\d+),(\d+)$/);
  if (numberMatch) {
    return faker.randInt(Number(numberMatch[1]), Number(numberMatch[2]));
  }

  if (expr.startsWith('enum:')) {
    const options = expr.slice(5).split(',');
    return faker.pick(options);
  }

  const datetimeMatch = expr.match(/^\$?datetime:(-?\d+)d$/);
  if (datetimeMatch) {
    return faker.randomDatetimeInRange(Math.abs(Number(datetimeMatch[1])));
  }

  const incMatch = expr.match(/^increment:(.+)$/);
  if (incMatch) {
    return faker.increment(incMatch[1]);
  }

  return undefined;
}

function getNestedValue(obj: unknown, path: string): unknown {
  if (!obj || typeof obj !== 'object') return undefined;
  const keys = path.split('.');
  let current: unknown = obj;
  for (const key of keys) {
    if (current === null || current === undefined || typeof current !== 'object') return undefined;
    current = (current as Record<string, unknown>)[key];
  }
  return current;
}
