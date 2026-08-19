/**
 * 外汇辅助交易场景 — 编程式路由处理器
 *
 * 迁移自 forex-poc 的三大模拟引擎（定价/风控/成交），
 * 使用内存状态模拟业务逻辑，无需数据库。
 *
 * 核心业务流: 询价(quote) → 锁价(lock) → 风控(risk) → 成交(deal)
 */

import { Router } from 'express';
import type { Request, Response } from 'express';
import {
  findCustomer, findOperator, getBaseRate, getRule, getLargeAmountThreshold,
  fxRates, customers, operators,
} from './data';

// ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
// 内存状态
// ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

interface Inquiry {
  id: number;
  inquiry_no: string;
  customer_id: string;
  customer_name: string;
  currency: string;
  tenor: string;
  product: string;
  direction: string;
  amount: number;
  quote_price: number;
  mid_price: number;
  spread_pips: number;
  status: 'INQUIRED' | 'LOCKED' | 'FILLED' | 'CANCELED';
  review_status: string;
  review_status_label: string;
  operator_id: string;
  thread_id: string;
  create_time: string;
}

interface LockRecord {
  inquiry_id: number;
  locked_price: number;
  lock_time: string;
  expire_time: string;
  status: 'LOCKED' | 'EXPIRED';
}

interface RiskCheckLog {
  inquiry_id: number;
  phase: 'quick' | 'post_lock';
  deviation_points: number;
  risk_level: string;
  action: 'pass' | 'review' | 'block';
  hit_rules: string[];
  issues: string[];
  check_time: string;
}

interface Trade {
  trade_no: string;
  inquiry_id: number;
  operator_id: string;
  reviewer_id: string | null;
  customer_id: string;
  currency: string;
  tenor: string;
  product: string;
  direction: string;
  amount: number;
  price: number;
  status: 'FILLED';
  confirm_time: string;
}

let inquirySeq = 0;
const inquiries: Inquiry[] = [];
const locks: LockRecord[] = [];
const riskLogs: RiskCheckLog[] = [];
const trades: Trade[] = [];

// 市场状态: {currency+tenor → {mid, base, ts, pendingJump}}
const marketState: Record<string, { mid: number; base: number; ts: number; pendingJump: number }> = {};

const PIP = 0.0001;
const VOL_PER_SEC_PIPS = 1.5;
const MEAN_REVERSION = 0.10;
const MAX_DRIFT_PIPS = 150;
const EXTREME_DRIFT_PIPS = 500;
const AUTO_JUMP_PROB = 0.001;

// ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
// 市场模拟引擎
// ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

function tickMarket(currency: string, tenor: string): { mid: number; stress: number } {
  const base = getBaseRate(currency, tenor);
  if (base === undefined) return { mid: 0, stress: 0 };

  const key = `${currency}_${tenor}`;
  const now = Date.now() / 1000;
  let st = marketState[key];

  if (!st) {
    st = { mid: base, base, ts: now - 4, pendingJump: 0 };
    marketState[key] = st;
  }

  const dt = Math.max(now - st.ts, 0);
  if (dt > 0 || st.pendingJump !== 0) {
    const sigma = VOL_PER_SEC_PIPS * PIP * Math.sqrt(dt);
    const shock = gaussRandom(0, sigma);
    const pull = -MEAN_REVERSION * (st.mid - st.base) * Math.min(dt, 1);
    let walked = st.mid + shock + pull;
    const cap = MAX_DRIFT_PIPS * PIP;
    walked = st.base + Math.max(-cap, Math.min(cap, walked - st.base));

    if (Math.random() < AUTO_JUMP_PROB) {
      st.pendingJump += (Math.random() * 150 + 50) * (Math.random() > 0.5 ? 1 : -1);
    }

    let mid = walked + st.pendingJump * PIP;
    const ecap = EXTREME_DRIFT_PIPS * PIP;
    mid = st.base + Math.max(-ecap, Math.min(ecap, mid - st.base));

    st.mid = mid;
    st.ts = now;
    st.pendingJump = 0;
  }

  const stress = Math.abs(st.mid - st.base) / PIP;
  return { mid: st.mid, stress };
}

function peekMarket(currency: string, tenor: string): { mid: number; stress: number } {
  const base = getBaseRate(currency, tenor);
  if (base === undefined) return { mid: 0, stress: 0 };
  const key = `${currency}_${tenor}`;
  const st = marketState[key];
  if (!st) return { mid: base, stress: 0 };
  return { mid: st.mid, stress: Math.abs(st.mid - st.base) / PIP };
}

function triggerShock(currency: string, tenor: string, pips: number): void {
  const base = getBaseRate(currency, tenor);
  if (base === undefined) return;
  const key = `${currency}_${tenor}`;
  if (!marketState[key]) {
    marketState[key] = { mid: base, base, ts: Date.now() / 1000, pendingJump: 0 };
  }
  marketState[key].pendingJump += pips;
}

function riskSpreadPips(stress: number): number {
  if (stress < 30) return 0;
  if (stress < 80) return (stress - 30) * 0.5;
  return 25 + (stress - 80) * 0.8;
}

function gaussRandom(mean: number, stddev: number): number {
  const u = 1 - Math.random();
  const v = Math.random();
  return mean + stddev * Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
}

// ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
// 风控引擎
// ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

interface RiskResult {
  deviation_points: number;
  risk_level: string;
  action: 'pass' | 'review' | 'block';
  hit_rules: string[];
  issues: string[];
}

function quickDeviationCheck(inquiry: Inquiry): RiskResult {
  const warnPt = getRule('R-DEV-WARN')?.threshold ?? 30;
  const blockPt = getRule('R-DEV-BLOCK')?.threshold ?? 80;
  const dev = Math.round(Math.abs(inquiry.quote_price - inquiry.mid_price) * 10000 * 10) / 10;

  const result: RiskResult = {
    deviation_points: dev, risk_level: '低', action: 'pass',
    hit_rules: [], issues: [],
  };

  if (dev >= blockPt) {
    result.risk_level = '高';
    result.action = 'block';
    result.hit_rules.push('R-DEV-BLOCK 价格偏离超拦截阈值');
    result.issues.push(`偏离 ${dev} 点 >= ${blockPt}`);
  } else if (dev >= warnPt) {
    result.risk_level = '中';
    result.action = 'review';
    result.hit_rules.push('R-DEV-WARN 价格偏离超告警阈值');
    result.issues.push(`偏离 ${dev} 点 >= ${warnPt}`);
  }

  riskLogs.push({ ...result, inquiry_id: inquiry.id, phase: 'quick', check_time: nowStr() });
  return result;
}

function fullRiskCheck(inquiry: Inquiry): RiskResult {
  const warnPt = getRule('R-DEV-WARN')?.threshold ?? 30;
  const blockPt = getRule('R-DEV-BLOCK')?.threshold ?? 80;
  const largeAmt = getLargeAmountThreshold();
  const dev = Math.round(Math.abs(inquiry.quote_price - inquiry.mid_price) * 10000 * 10) / 10;

  const result: RiskResult = {
    deviation_points: dev, risk_level: '低', action: 'pass',
    hit_rules: [], issues: [],
  };

  // 价格偏离度
  if (dev >= blockPt) {
    result.risk_level = '高'; result.action = 'block';
    result.hit_rules.push('R-DEV-BLOCK 价格偏离超拦截阈值');
    result.issues.push(`偏离 ${dev} 点 >= ${blockPt}`);
  } else if (dev >= warnPt) {
    if (result.action === 'pass') result.action = 'review';
    result.risk_level = '中';
    result.hit_rules.push('R-DEV-WARN 价格偏离超告警阈值');
    result.issues.push(`偏离 ${dev} 点 >= ${warnPt}`);
  }

  // 客户校验
  const cust = findCustomer(inquiry.customer_id);
  if (!cust) {
    result.risk_level = '高'; result.action = 'block';
    result.hit_rules.push('R-CLIENT 客户不存在');
    result.issues.push(`客户 ${inquiry.customer_id} 不存在于客户库`);
  } else {
    // AML
    if (cust.is_aml_blocked) {
      result.risk_level = '高'; result.action = 'block';
      result.hit_rules.push('R-AML 命中反洗钱名单');
      result.issues.push(`客户 ${inquiry.customer_id} 命中黑名单`);
    } else if (cust.risk_level === '高') {
      if (result.risk_level !== '高') result.risk_level = '高';
      if (result.action !== 'block') result.action = 'review';
      result.hit_rules.push('R-CLIENT 客户高风险等级');
      result.issues.push(`客户 ${inquiry.customer_id} 风险等级:高`);
    }
  }

  // 操作员额度
  const op = findOperator(inquiry.operator_id);
  if (op && op.max_amount > 0 && inquiry.amount > op.max_amount) {
    if (result.action === 'pass') result.action = 'review';
    if (result.risk_level === '低') result.risk_level = '中';
    result.hit_rules.push('R-OP-AMT 操作员交易金额超限');
    result.issues.push(`金额 ${inquiry.amount} 万 > 操作员 ${inquiry.operator_id} 额度 ${op.max_amount} 万`);
  }

  // 大额复核
  if (inquiry.amount >= largeAmt) {
    if (result.action === 'pass') result.action = 'review';
    if (result.risk_level === '低') result.risk_level = '中';
    result.hit_rules.push('R-AMT 大额交易需双人复核');
    result.issues.push(`金额 ${inquiry.amount} 万 >= ${largeAmt}`);
  }

  riskLogs.push({ ...result, inquiry_id: inquiry.id, phase: 'post_lock', check_time: nowStr() });
  return result;
}

// ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
// 工具函数
// ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

function nowStr(): string {
  return new Date().toISOString().replace('T', ' ').slice(0, 19);
}

function genInquiryNo(): string {
  const d = new Date();
  const ts = d.getFullYear().toString() +
    String(d.getMonth() + 1).padStart(2, '0') +
    String(d.getDate()).padStart(2, '0') +
    String(d.getHours()).padStart(2, '0') +
    String(d.getMinutes()).padStart(2, '0') +
    String(d.getSeconds()).padStart(2, '0');
  return `INQ${ts}${Math.floor(Math.random() * 900 + 100)}`;
}

function genTradeNo(): string {
  const d = new Date();
  const ts = d.getFullYear().toString() +
    String(d.getMonth() + 1).padStart(2, '0') +
    String(d.getDate()).padStart(2, '0') +
    String(d.getHours()).padStart(2, '0') +
    String(d.getMinutes()).padStart(2, '0') +
    String(d.getSeconds()).padStart(2, '0');
  return `FX${ts}${Math.floor(Math.random() * 900 + 100)}`;
}

function addMinutes(dateStr: string, minutes: number): string {
  const d = new Date(dateStr.replace(' ', 'T'));
  d.setMinutes(d.getMinutes() + minutes);
  return d.toISOString().replace('T', ' ').slice(0, 19);
}

// ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
// Express 路由注册
// ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

export default function registerForexRoutes(router: Router): void {

  // ── 市场快照（只读） ──
  router.get('/market/snapshot', (_req: Request, res: Response) => {
    const data = fxRates.map((r) => {
      const { mid, stress } = peekMarket(r.currency, r.tenor);
      return {
        currency: r.currency,
        tenor: r.tenor,
        mid_price: Math.round(mid * 10000) / 10000,
        base_price: r.mid_price,
        change_pips: Math.round((mid - r.mid_price) / PIP * 10) / 10,
        stress_pips: Math.round(stress * 10) / 10,
        risk_spread_pips: Math.round(riskSpreadPips(stress) * 10) / 10,
        quote_time: nowStr(),
      };
    });
    res.json({ code: 0, data });
  });

  // ── 模拟市场冲击 ──
  router.post('/market/shock', (req: Request, res: Response) => {
    const { currency, tenor, pips } = req.body;
    if (!currency || pips === undefined) {
      res.status(400).json({ code: 1, message: '缺少 currency 或 pips' });
      return;
    }
    triggerShock(currency, tenor || 'SPOT', pips);
    res.json({ code: 0, message: `已向 ${currency} ${tenor || 'SPOT'} 注入 ${pips} 点跳变` });
  });

  // ── 客户查询 ──
  router.get('/customers', (req: Request, res: Response) => {
    const keyword = (req.query.keyword as string) || '';
    let result = customers;
    if (keyword) {
      result = customers.filter(
        (c) => c.id.includes(keyword) || c.name.includes(keyword),
      );
    }
    res.json({
      code: 0,
      data: result.map((c) => ({
        id: c.id, name: c.name, risk_level: c.risk_level,
        is_aml_blocked: c.is_aml_blocked,
      })),
    });
  });

  // ── 操作员列表 ──
  router.get('/operators', (_req: Request, res: Response) => {
    res.json({
      code: 0,
      data: operators.map((o) => ({
        id: o.id, name: o.name, role: o.role,
        permission_level: o.permission_level, max_amount: o.max_amount,
      })),
    });
  });

  // ── 询价报价 ──
  router.post('/quote', (req: Request, res: Response) => {
    const { currency, tenor = 'SPOT', product = '即期', direction, amount, customer_id, operator_id = 'op_001', profit_points = 0, discount_points = 0 } = req.body;

    if (!currency || !direction || !customer_id) {
      res.status(400).json({ code: 1, message: '缺少 currency, direction 或 customer_id' });
      return;
    }

    const cust = findCustomer(customer_id);
    if (!cust) {
      res.status(400).json({ code: 1, message: `客户 '${customer_id}' 不存在` });
      return;
    }

    const base = getBaseRate(currency, tenor);
    if (base === undefined) {
      res.status(400).json({ code: 1, message: `不支持的币种/期限: ${currency} ${tenor}` });
      return;
    }

    // 市场推进
    const { mid, stress } = tickMarket(currency, tenor);
    const clientSpread = (profit_points || 0) - (discount_points || 0);
    const riskSpread = riskSpreadPips(stress);
    const effectiveSpread = clientSpread + riskSpread;
    const price = direction.toUpperCase() === 'BUY'
      ? mid + effectiveSpread / 10000
      : mid - effectiveSpread / 10000;

    const inquiry: Inquiry = {
      id: ++inquirySeq,
      inquiry_no: genInquiryNo(),
      customer_id: cust.id,
      customer_name: cust.name,
      currency,
      tenor,
      product,
      direction: direction.toUpperCase(),
      amount: amount || 0,
      quote_price: Math.round(price * 1000000) / 1000000,
      mid_price: Math.round(mid * 1000000) / 1000000,
      spread_pips: Math.round(effectiveSpread * 10) / 10,
      status: 'INQUIRED',
      review_status: 'QUOTED',
      review_status_label: '已报价',
      operator_id,
      thread_id: `mock-${Date.now()}`,
      create_time: nowStr(),
    };
    inquiries.push(inquiry);

    res.json({
      code: 0,
      data: {
        inquiry_id: inquiry.id,
        inquiry_no: inquiry.inquiry_no,
        currency: inquiry.currency,
        tenor: inquiry.tenor,
        product: inquiry.product,
        direction: inquiry.direction,
        amount: inquiry.amount,
        price: inquiry.quote_price,
        mid_price: inquiry.mid_price,
        spread_pips: inquiry.spread_pips,
        customer_id: inquiry.customer_id,
        customer_name: inquiry.customer_name,
        quote_time: inquiry.create_time,
        status: inquiry.status,
      },
    });
  });

  // ── 锁价 ──
  router.post('/lock', (req: Request, res: Response) => {
    const { inquiry_id, operator_id = 'op_001' } = req.body;
    const inquiry = inquiries.find((i) => i.id === inquiry_id);
    if (!inquiry) {
      res.status(400).json({ code: 1, message: `询价 ${inquiry_id} 不存在` });
      return;
    }

    // 幂等
    const existingLock = locks.find((l) => l.inquiry_id === inquiry_id && l.status === 'LOCKED');
    if (existingLock) {
      res.json({
        code: 0,
        message: `已锁定 ${inquiry.currency} ${inquiry.direction} ${inquiry.amount}万 价格 ${existingLock.locked_price}(幂等返回)`,
        data: { inquiry_id, locked_price: existingLock.locked_price, expire_time: existingLock.expire_time },
      });
      return;
    }

    // 快速偏离度校验
    const quickRisk = quickDeviationCheck(inquiry);
    if (quickRisk.action === 'block') {
      res.json({
        code: 1,
        message: `锁价失败: 价格偏离度过大 ${quickRisk.issues.join('; ')}`,
        data: { risk: quickRisk },
      });
      return;
    }

    const lockTime = nowStr();
    const expireTime = addMinutes(lockTime, 2);
    locks.push({
      inquiry_id,
      locked_price: inquiry.quote_price,
      lock_time: lockTime,
      expire_time: expireTime,
      status: 'LOCKED',
    });
    inquiry.status = 'LOCKED';
    inquiry.review_status = 'LOCKED';
    inquiry.review_status_label = '已锁价';

    res.json({
      code: 0,
      message: `已锁定 ${inquiry.currency} ${inquiry.direction} ${inquiry.amount}万 价格 ${inquiry.quote_price}(锁价时效 2 分钟)`,
      data: {
        inquiry_id,
        locked_price: inquiry.quote_price,
        lock_time: lockTime,
        expire_time: expireTime,
        deviation_points: quickRisk.deviation_points,
      },
    });
  });

  // ── 风控审查 ──
  router.post('/risk-check', (req: Request, res: Response) => {
    const { inquiry_id } = req.body;
    const inquiry = inquiries.find((i) => i.id === inquiry_id);
    if (!inquiry) {
      res.status(400).json({ code: 1, message: `询价 ${inquiry_id} 不存在` });
      return;
    }

    const result = fullRiskCheck(inquiry);
    if (result.action !== 'pass') {
      inquiry.review_status = 'PENDING';
      inquiry.review_status_label = '待审核';
    }

    res.json({ code: 0, data: result });
  });

  // ── 成交 ──
  router.post('/deal', (req: Request, res: Response) => {
    const { inquiry_id, reviewer_id, operator_id } = req.body;
    const inquiry = inquiries.find((i) => i.id === inquiry_id);
    if (!inquiry) {
      res.status(400).json({ code: 1, message: `询价 ${inquiry_id} 不存在` });
      return;
    }

    // 幂等
    const existingTrade = trades.find((t) => t.inquiry_id === inquiry_id);
    if (existingTrade) {
      res.json({ code: 0, data: { trade_no: existingTrade.trade_no, status: 'FILLED', message: '幂等返回已成交' } });
      return;
    }

    // 已撤回
    if (inquiry.status === 'CANCELED') {
      res.json({ code: 1, message: '已撤回的询价不允许成交', data: { status: 'REJECTED' } });
      return;
    }

    // 锁价检查
    const lock = locks.find((l) => l.inquiry_id === inquiry_id && l.status === 'LOCKED');
    if (!lock) {
      res.json({ code: 1, message: '无有效锁价记录', data: { status: 'EXPIRED' } });
      return;
    }
    if (new Date(lock.expire_time.replace(' ', 'T')) < new Date()) {
      lock.status = 'EXPIRED';
      res.json({ code: 1, message: '锁价已过期', data: { status: 'EXPIRED' } });
      return;
    }

    // 权限 & 大额复核
    const op = findOperator(operator_id || inquiry.operator_id);
    const largeAmt = getLargeAmountThreshold();
    const needReviewer = (op && op.max_amount > 0 && inquiry.amount > op.max_amount) || inquiry.amount >= largeAmt;

    if (needReviewer && !reviewer_id) {
      res.json({ code: 1, message: '大额或超权交易需要复核人', data: { status: 'REJECTED', need_reviewer: true } });
      return;
    }
    if (needReviewer && reviewer_id) {
      const rev = findOperator(reviewer_id);
      if (!rev || rev.permission_level < 3 || reviewer_id === (operator_id || inquiry.operator_id)) {
        res.json({ code: 1, message: '复核人须为主管且非操作员本人', data: { status: 'REJECTED' } });
        return;
      }
    }

    const tradeNo = genTradeNo();
    trades.push({
      trade_no: tradeNo,
      inquiry_id,
      operator_id: operator_id || inquiry.operator_id,
      reviewer_id: reviewer_id || null,
      customer_id: inquiry.customer_id,
      currency: inquiry.currency,
      tenor: inquiry.tenor,
      product: inquiry.product,
      direction: inquiry.direction,
      amount: inquiry.amount,
      price: inquiry.quote_price,
      status: 'FILLED',
      confirm_time: nowStr(),
    });
    inquiry.status = 'FILLED';
    inquiry.review_status = 'APPROVED';
    inquiry.review_status_label = '已通过';

    res.json({
      code: 0,
      data: { trade_no: tradeNo, inquiry_id, status: 'FILLED', price: inquiry.quote_price },
    });
  });

  // ── 撤回锁价 ──
  router.post('/cancel-lock', (req: Request, res: Response) => {
    const { inquiry_id } = req.body;
    let target = inquiry_id;

    if (!target) {
      // 撤回最近的 LOCKED
      const latest = [...inquiries].reverse().find((i) => i.status === 'LOCKED');
      if (!latest) {
        res.json({ code: 0, message: '没有可撤回的锁价' });
        return;
      }
      target = latest.id;
    }

    const inquiry = inquiries.find((i) => i.id === target);
    if (!inquiry || inquiry.status !== 'LOCKED') {
      res.json({ code: 1, message: `询价 ${target} 非 LOCKED 状态` });
      return;
    }

    inquiry.status = 'CANCELED';
    inquiry.review_status = 'CANCELED';
    inquiry.review_status_label = '已撤回';
    locks.filter((l) => l.inquiry_id === target && l.status === 'LOCKED')
      .forEach((l) => (l.status = 'EXPIRED'));

    res.json({ code: 0, message: `已撤回询价 ${target} 的锁价` });
  });

  // ── 审核拒绝 ──
  router.post('/reject', (req: Request, res: Response) => {
    const { inquiry_id, reviewer_id, reason } = req.body;
    const inquiry = inquiries.find((i) => i.id === inquiry_id);
    if (!inquiry) {
      res.json({ ok: false, msg: `询价 ${inquiry_id} 不存在` });
      return;
    }
    if (inquiry.status === 'CANCELED') {
      res.json({ ok: true, inquiry_id, status: 'CANCELED', msg: '已撤回，无需拒绝' });
      return;
    }

    inquiry.status = 'CANCELED';
    inquiry.review_status = 'REJECTED';
    inquiry.review_status_label = '审核拒绝';
    locks.filter((l) => l.inquiry_id === inquiry_id && l.status === 'LOCKED')
      .forEach((l) => (l.status = 'EXPIRED'));

    res.json({ ok: true, inquiry_id, status: 'CANCELED', msg: '已拒绝该笔交易' });
  });

  // ── 成交历史 ──
  router.get('/trades', (req: Request, res: Response) => {
    const limit = Number(req.query.limit) || 50;
    res.json({
      code: 0,
      data: trades.slice(-limit).reverse().map((t) => ({
        trade_no: t.trade_no,
        inquiry_id: t.inquiry_id,
        currency: t.currency,
        tenor: t.tenor,
        product: t.product,
        direction: t.direction,
        amount: t.amount,
        price: t.price,
        status: t.status,
        confirm_time: t.confirm_time,
        reviewer_id: t.reviewer_id,
      })),
    });
  });

  // ── 锁价 & 审核历史 ──
  router.get('/pending-review', (_req: Request, res: Response) => {
    const largeAmt = getLargeAmountThreshold();
    const data = inquiries
      .filter((i) => ['LOCKED', 'FILLED', 'CANCELED'].includes(i.status))
      .reverse()
      .map((i) => {
        const lock = [...locks].reverse().find((l) => l.inquiry_id === i.id);
        const risk = [...riskLogs].reverse().find((r) => r.inquiry_id === i.id && r.phase === 'post_lock');
        const trade = trades.find((t) => t.inquiry_id === i.id);
        const op = findOperator(i.operator_id);

        const reasons: string[] = [];
        if (risk?.action === 'review') reasons.push('risk_review');
        if (risk?.action === 'block') reasons.push('risk_block');
        if (i.amount >= largeAmt) reasons.push('large_amount');
        if (op && op.max_amount > 0 && i.amount > op.max_amount) reasons.push('operator_amount_limit');

        return {
          inquiry_id: i.id,
          inquiry_no: i.inquiry_no,
          customer_id: i.customer_id,
          customer_name: i.customer_name,
          currency: i.currency,
          tenor: i.tenor,
          product: i.product,
          direction: i.direction,
          amount: i.amount,
          quote_price: i.quote_price,
          mid_price: i.mid_price,
          operator_id: i.operator_id,
          operator_name: op?.name || '',
          status: i.status,
          review_status: i.review_status,
          review_status_label: i.review_status_label,
          locked_price: lock?.locked_price,
          lock_time: lock?.lock_time,
          expire_time: lock?.expire_time,
          risk: risk ? {
            risk_level: risk.risk_level,
            action: risk.action,
            hit_rules: risk.hit_rules,
            issues: risk.issues,
            check_time: risk.check_time,
          } : null,
          trade_no: trade?.trade_no || null,
          review_reasons: reasons,
          needs_review: i.status === 'LOCKED' && reasons.length > 0,
        };
      });

    res.json({ code: 0, data });
  });

  // ── 重置所有状态（演示复位用） ──
  router.post('/reset', (_req: Request, res: Response) => {
    inquiries.length = 0;
    locks.length = 0;
    riskLogs.length = 0;
    trades.length = 0;
    inquirySeq = 0;
    for (const key of Object.keys(marketState)) delete marketState[key];
    res.json({ code: 0, message: '外汇场景数据已重置' });
  });
}
