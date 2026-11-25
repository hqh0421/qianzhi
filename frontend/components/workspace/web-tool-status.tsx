'use client'

import type { WorkflowCopilotToolCall } from '@/lib/workflows'

/**
 * 联网抓取失败态与升级轨迹展示（模块 10 W5）。
 *
 * 数据契约（10/W1~W4 后端，只增不改）：
 * - 失败：result.ok=false + data.errorCode（稳定枚举）/ data.stage / data.outcome；
 *   web_retrieve 包装结果已把 errorCode/stage 透传到顶层（data.result 内保留全量证据）。
 * - 升级：data.route.escalations[]（from/to/reasonCode/evidence）+ data.route.outcomeCode。
 * - 应用壳：data.requiresBrowser=true（静态壳提示，可附 data.candidateApis）。
 * 展示目标（W5 验收）：用户可判断"搜索到了什么、打开了什么、为何失败或升级"，
 * 并看到下一步动作；未登记的新码原样透出，不猜测语义。
 */

const STAGE_LABELS: Record<string, string> = {
  validate: '参数校验',
  dns_connect: '连接/DNS',
  tls: 'TLS 握手',
  redirect: '重定向',
  read: '读取响应',
  status: 'HTTP 状态',
  decode: '解码/解析',
  extract: '正文提取',
}

const FETCH_ERROR_LABELS: Record<string, string> = {
  invalid_url: '仅支持 http/https 完整链接',
  private_host_blocked: '拒绝访问本地或内网地址',
  redirect_insecure: '重定向目标不是公网地址',
  redirect_loop: '重定向次数超过上限',
  response_too_large: '响应体积超过抓取上限',
  http_auth_blocked: '站点要求登录',
  http_forbidden: '站点拒绝抓取（403）',
  http_not_found: '目标页面不存在',
  http_rate_limited: '站点限流（429）',
  http_server_error: '站点服务端错误',
  http_client_error: '站点返回客户端错误',
  unsupported_content_type: '内容类型不支持抽取',
  connect_timeout: '连接目标站点超时',
  read_timeout: '等待站点响应超时',
  pool_timeout: '联网请求并发繁忙',
  request_timeout: '联网请求超时',
  tls_error: 'TLS/证书握手失败',
  connect_error: '无法连接目标站点',
  request_error: '联网请求失败',
  unexpected_fetch_error: '网页读取失败',
  sensitive_params_blocked: '请求包含凭据或敏感参数，已拦截',
  unsafe_request_header: '包含不允许的请求头',
  invalid_method_body: '请求方法与参数组合不合法',
  redirect_missing_location: '重定向缺少目标地址',
  non_json_response: '接口响应不是有效 JSON',
  content_extraction_failed: '未能获取有效正文：静态抓取与动态降级链均未通过质量门槛',
}

const SKILL_ERROR_LABELS: Record<string, string> = {
  skill_runner_disabled: 'Skill Runner 未启用',
  skill_trust_not_verified: '该 Skill 未经验证，不能执行',
  skill_execution_not_declared: 'Skill 没有可执行的 execution 声明',
  skill_package_not_stored: 'Skill 尚未存储完整执行包',
  skill_package_too_large: 'Skill 包超过执行大小限制',
  skill_package_hash_mismatch: 'Skill 包哈希校验失败',
  skill_params_too_large: 'Skill 执行参数超过大小限制',
  skill_runner_unreachable: '无法连接 Skill Runner',
  skill_runner_timeout: 'Skill Runner 响应超时',
  skill_runner_http_error: 'Skill Runner 请求失败',
  skill_runner_invalid_response: 'Skill Runner 返回了无效响应',
  skill_runner_run_id_mismatch: 'Skill Runner 返回的 runId 不匹配',
  skill_runner_unknown_status: 'Skill Runner 返回了未知状态',
  skill_execution_failed: 'Skill 脚本执行失败',
  skill_artifact_limit_exceeded: 'Skill Runner 返回的产物数量超过限制',
  skill_artifact_invalid: 'Skill Runner 产物格式错误',
  skill_artifact_path_unsafe: 'Skill Runner 返回了不安全的产物路径',
  skill_artifact_checksum_mismatch: '产物完整性校验失败',
  skill_artifact_too_large: '产物超过大小限制',
  skill_artifact_persist_failed: '产物持久化失败（已回滚已注册文件）',
  skill_artifact_registry_unavailable: '产物持久化需要数据库会话',
  skill_run_unexpected_error: 'Skill 执行失败',
}

const OUTCOME_NEXT_STEP: Record<string, string> = {
  retry_later: '站点侧临时问题，建议稍后重试该来源',
  source_skipped: '该来源本次不可用，建议换其他来源或调整链接',
  policy_blocked: '平台安全策略拦截，已停止访问',
}

const NODE_LABELS: Record<string, string> = {
  simple_fetch: '静态抓取',
  complex_path: '动态降级链',
  site_api: '站内接口',
  browser_discovery: '浏览器发现',
  read_only_rpa: '只读浏览',
  stop: '终止',
}

const REASON_LABELS: Record<string, string> = {
  javascript_render_required: 'JS 应用壳需动态渲染',
  low_quality_extraction: '静态提取质量不足',
  search_adapter_not_found: '未发现站内搜索接口',
  ui_state_required: '需要页面交互态',
  no_site_api_candidates: '无站内接口候选',
  site_api_failed: '站内接口复现失败',
  dynamic_leg_exhausted: '浏览器渲染未达标',
  read_only_rpa_failed: '只读浏览兜底失败',
}

const OUTCOME_CODE_LABELS: Record<string, string> = {
  site_api_replayed: '站内接口复现成功',
  public_api_discovered: '发现并复现公开接口',
  dynamic_render_sufficient: '浏览器渲染正文达标',
  ai_browser_fallback: '只读 AI 浏览兜底完成',
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null
}

function asStringArray(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : []
}

export type WebFailureInfo = {
  code: string
  stage: string
  outcome: string
  url: string
}

export type WebEscalationHop = {
  from: string
  to: string
  reasonCode: string
}

export type WebToolStatusInfo = {
  failure: WebFailureInfo | null
  escalations: WebEscalationHop[]
  outcomeCode: string
  shellNotice: string
}

export function extractWebToolStatus(call: WorkflowCopilotToolCall): WebToolStatusInfo {
  const data = asRecord(call.result?.data)
  if (!data) return { failure: null, escalations: [], outcomeCode: '', shellNotice: '' }
  // web_retrieve 包装层：内层工具结果在 data.result；route 在包装层顶层
  const inner = asRecord(data.result)
  const route = asRecord(data.route)
  const ok = call.result?.ok !== false
  const errorCode = typeof data.errorCode === 'string' ? data.errorCode : ''
  const innerErrorCode = typeof inner?.errorCode === 'string' ? inner.errorCode : ''
  const code = errorCode || innerErrorCode
  const stage = typeof data.stage === 'string' ? data.stage : typeof inner?.stage === 'string' ? inner.stage : ''
  const outcome =
    typeof data.outcome === 'string' ? data.outcome : typeof inner?.outcome === 'string' ? inner.outcome : ''
  const url =
    typeof data.finalUrl === 'string'
      ? data.finalUrl
      : typeof data.url === 'string'
        ? data.url
        : typeof inner?.finalUrl === 'string'
          ? inner.finalUrl
          : ''
  const failure = !ok && code ? { code, stage, outcome, url } : null
  const rawEscalations = Array.isArray(route?.escalations) ? route.escalations : []
  const escalations: WebEscalationHop[] = rawEscalations
    .map((item) => asRecord(item))
    .filter((item): item is Record<string, unknown> => Boolean(item))
    .map((item) => ({
      from: typeof item.from === 'string' ? item.from : '',
      to: typeof item.to === 'string' ? item.to : '',
      reasonCode: typeof item.reasonCode === 'string' ? item.reasonCode : '',
    }))
  const outcomeCode = typeof route?.outcomeCode === 'string' ? route.outcomeCode : ''
  let shellNotice = ''
  if (ok && data.requiresBrowser === true) {
    const hintCount = asStringArray(data.candidateApis).length
    shellNotice = hintCount
      ? `静态提取可能不完整：页面为动态加载壳，已发现 ${hintCount} 个站内接口候选`
      : '静态提取可能不完整：页面为动态加载壳，可升级浏览器渲染获取完整正文'
  }
  return { failure, escalations, outcomeCode, shellNotice }
}

function stageLabel(stage: string) {
  return STAGE_LABELS[stage] || stage || '未知阶段'
}

function errorCodeLabel(code: string) {
  return FETCH_ERROR_LABELS[code] || SKILL_ERROR_LABELS[code] || code
}

function nextStepLabel(outcome: string) {
  return OUTCOME_NEXT_STEP[outcome] || OUTCOME_NEXT_STEP.source_skipped
}

function nodeLabel(node: string) {
  return NODE_LABELS[node] || node
}

function reasonLabel(reason: string) {
  return REASON_LABELS[reason] || reason
}

export function WebToolStatus({ call }: { call: WorkflowCopilotToolCall }) {
  const status = extractWebToolStatus(call)
  if (!status.failure && !status.escalations.length && !status.shellNotice) return null
  return (
    <div className="webToolStatus" aria-label="联网抓取状态">
      {status.failure ? (
        <>
          <div className="webToolStatusLine">
            <span className="webToolStatusBadge">失败</span>
            <span>
              {stageLabel(status.failure.stage)} · {errorCodeLabel(status.failure.code)}
            </span>
            {status.failure.url ? (
              <span className="webToolStatusSource" title={status.failure.url}>
                来源：{status.failure.url}
              </span>
            ) : null}
          </div>
          <div className="webToolStatusLine muted">
            下一步：{nextStepLabel(status.failure.outcome)}
            <span className="webToolStatusCode">（{status.failure.code}）</span>
          </div>
        </>
      ) : null}
      {status.escalations.length ? (
        <div className="webToolStatusChain">
          <span className="webToolStatusChainTitle">升级轨迹</span>
          {status.escalations.map((hop, index) => (
            <div className="webToolStatusHop" key={`${hop.from}-${hop.to}-${index}`}>
              {nodeLabel(hop.from)}
              <span className="webToolStatusArrow">→</span>
              {nodeLabel(hop.to)}
              {hop.reasonCode ? <span className="webToolStatusReason">（{reasonLabel(hop.reasonCode)}）</span> : null}
            </div>
          ))}
          {status.outcomeCode ? (
            <div className="webToolStatusHop outcome">
              结果：{OUTCOME_CODE_LABELS[status.outcomeCode] || status.outcomeCode}
            </div>
          ) : null}
        </div>
      ) : null}
      {status.shellNotice ? <div className="webToolStatusLine muted">{status.shellNotice}</div> : null}
    </div>
  )
}
