/**
 * 外汇场景种子数据
 * 迁移自 forex-poc 的 MySQL 初始数据
 */

export interface Customer {
  id: string;
  name: string;
  risk_level: '低' | '中' | '高';
  is_aml_blocked: boolean;
}

export interface Operator {
  id: string;
  name: string;
  role: string;
  permission_level: number;
  max_amount: number; // 万元，0 表示不限
}

export interface FxRate {
  currency: string;
  tenor: string;
  mid_price: number;
}

export interface RiskRule {
  rule_code: string;
  threshold: number;
  action: 'review' | 'block';
  enabled: boolean;
}

// ── 客户数据 ──
export const customers: Customer[] = [
  { id: 'client_001', name: '宁波海畅外贸有限公司', risk_level: '低', is_aml_blocked: false },
  { id: 'client_002', name: '宁波科达电器有限公司', risk_level: '低', is_aml_blocked: false },
  { id: 'client_003', name: '上海中信国际贸易有限公司', risk_level: '中', is_aml_blocked: false },
  { id: 'client_004', name: '杭州联合进出口有限公司', risk_level: '低', is_aml_blocked: false },
  { id: 'client_005', name: '深圳前海贸易有限公司', risk_level: '高', is_aml_blocked: true },
  { id: 'client_006', name: '宁波奥克斯电气有限公司', risk_level: '低', is_aml_blocked: false },
  { id: 'client_007', name: '宁波均胜电子股份有限公司', risk_level: '中', is_aml_blocked: false },
  { id: 'client_008', name: '宁波美康药业股份有限公司', risk_level: '低', is_aml_blocked: false },
  { id: 'client_009', name: '温州正泰电器进出口有限公司', risk_level: '低', is_aml_blocked: false },
  { id: 'client_010', name: '浙江吉利控股集团有限公司', risk_level: '低', is_aml_blocked: false },
  { id: 'badcorp', name: 'XX受限实体(黑名单)', risk_level: '高', is_aml_blocked: true },
  { id: 'sanctioned_entity', name: 'YY制裁实体(黑名单)', risk_level: '高', is_aml_blocked: true },
];

// ── 操作员数据 ──
export const operators: Operator[] = [
  { id: 'op_001', name: '张伟', role: '初级交易员', permission_level: 1, max_amount: 500 },
  { id: 'op_002', name: '李娜', role: '高级交易员', permission_level: 2, max_amount: 5000 },
  { id: 'op_003', name: '王强', role: '主管', permission_level: 3, max_amount: 0 },
  { id: 'op_004', name: '赵敏', role: '交易员', permission_level: 1, max_amount: 1000 },
  { id: 'op_005', name: '钱鑫', role: '交易员', permission_level: 1, max_amount: 800 },
];

// ── 外汇基准中间价 ──
export const fxRates: FxRate[] = [
  // USD/CNY
  { currency: 'USD/CNY', tenor: 'SPOT', mid_price: 7.1850 },
  { currency: 'USD/CNY', tenor: '1M', mid_price: 7.1900 },
  { currency: 'USD/CNY', tenor: '3M', mid_price: 7.2000 },
  { currency: 'USD/CNY', tenor: '6M', mid_price: 7.2150 },
  { currency: 'USD/CNY', tenor: '1Y', mid_price: 7.2400 },
  // EUR/CNY
  { currency: 'EUR/CNY', tenor: 'SPOT', mid_price: 7.8800 },
  { currency: 'EUR/CNY', tenor: '1M', mid_price: 7.8900 },
  { currency: 'EUR/CNY', tenor: '3M', mid_price: 7.9050 },
  { currency: 'EUR/CNY', tenor: '6M', mid_price: 7.9200 },
  { currency: 'EUR/CNY', tenor: '1Y', mid_price: 7.9350 },
  // JPY/CNY
  { currency: 'JPY/CNY', tenor: 'SPOT', mid_price: 0.04852 },
  // GBP/CNY
  { currency: 'GBP/CNY', tenor: 'SPOT', mid_price: 9.2150 },
  // HKD/CNY
  { currency: 'HKD/CNY', tenor: 'SPOT', mid_price: 0.9215 },
];

// ── 风控规则 ──
export const riskRules: RiskRule[] = [
  { rule_code: 'R-DEV-WARN', threshold: 30, action: 'review', enabled: true },
  { rule_code: 'R-DEV-BLOCK', threshold: 80, action: 'block', enabled: true },
  { rule_code: 'R-AMT', threshold: 1000, action: 'review', enabled: true },
  { rule_code: 'R-AML', threshold: 0, action: 'block', enabled: true },
  { rule_code: 'R-CLIENT', threshold: 0, action: 'block', enabled: true },
];

// ── 辅助函数 ──
export function findCustomer(idOrName: string): Customer | undefined {
  // 精确匹配 ID
  const byId = customers.find((c) => c.id === idOrName);
  if (byId) return byId;
  // 模糊匹配名称
  return customers.find((c) => c.name.includes(idOrName) || idOrName.includes(c.name));
}

export function findOperator(id: string): Operator | undefined {
  return operators.find((o) => o.id === id);
}

export function getBaseRate(currency: string, tenor: string): number | undefined {
  const rate = fxRates.find((r) => r.currency === currency && r.tenor === tenor);
  if (rate) return rate.mid_price;
  // 回退到 SPOT
  return fxRates.find((r) => r.currency === currency && r.tenor === 'SPOT')?.mid_price;
}

export function getRule(code: string): RiskRule | undefined {
  return riskRules.find((r) => r.rule_code === code && r.enabled);
}

export function getLargeAmountThreshold(): number {
  return getRule('R-AMT')?.threshold ?? 1000;
}
