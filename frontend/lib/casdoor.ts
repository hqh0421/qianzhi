/**
 * Casdoor 统一登录发起（P25 试点）：授权码 + PKCE(S256)，纯前端生成挑战。
 * verifier 只存 sessionStorage——回调页取回后随 code 一起 POST 给后端换会话。
 * 与千智云 web/src/api/oidc.ts 同构（统一登录改造方案 §1，六步骨架）。
 */

const OIDC_STORAGE_KEY = 'qianzhi-casdoor-oidc';
const STATE_TTL_MS = 10 * 60_000;

export interface StoredOidcState {
  verifier: string
  state: string
  redirectUri: string
  ts: number
}

function toB64Url(bytes: Uint8Array): string {
  let bin = ''
  for (const b of bytes) bin += String.fromCharCode(b)
  return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

function randomB64Url(len = 48): string {
  const bytes = new Uint8Array(len)
  crypto.getRandomValues(bytes)
  return toB64Url(bytes)
}

async function sha256B64Url(input: string): Promise<string> {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(input))
  return toB64Url(new Uint8Array(digest))
}

/** Casdoor 配置是否齐全（NEXT_PUBLIC_CASDOOR_ORIGIN + NEXT_PUBLIC_CASDOOR_CLIENT_ID） */
export function casdoorConfigured(): boolean {
  return Boolean(
    process.env.NEXT_PUBLIC_CASDOOR_ORIGIN && process.env.NEXT_PUBLIC_CASDOOR_CLIENT_ID,
  )
}

/**
 * 跳转 Casdoor 授权页。配置缺失返回 false（调用方提示走密码登录）。
 * redirectUri 固定为本站 /login/callback（需与 Casdoor 应用 redirectUris 一致）。
 */
export async function startCasdoorRedirect(): Promise<boolean> {
  const origin = process.env.NEXT_PUBLIC_CASDOOR_ORIGIN?.replace(/\/$/, '')
  const clientId = process.env.NEXT_PUBLIC_CASDOOR_CLIENT_ID
  if (!origin || !clientId) return false

  const verifier = randomB64Url(64)
  const state = randomB64Url(16)
  const redirectUri = `${window.location.origin}/login/callback`
  sessionStorage.setItem(
    OIDC_STORAGE_KEY,
    JSON.stringify({ verifier, state, redirectUri, ts: Date.now() } satisfies StoredOidcState),
  )

  const query = new URLSearchParams({
    client_id: clientId,
    response_type: 'code',
    scope: 'openid profile',
    state,
    code_challenge: await sha256B64Url(verifier),
    code_challenge_method: 'S256',
    redirect_uri: redirectUri,
  })
  window.location.href = `${origin}/login/oauth/authorize?${query.toString()}`
  return true
}

/** 回调页取回并发起时存的 PKCE 状态（校验 state 一致 + 未过期；取后即焚） */
export function consumeOidcState(state: string | null): StoredOidcState | null {
  try {
    const raw = sessionStorage.getItem(OIDC_STORAGE_KEY)
    if (!raw || !state) return null
    const stored = JSON.parse(raw) as StoredOidcState
    if (stored.state !== state || Date.now() - stored.ts > STATE_TTL_MS) return null
    return stored
  } catch {
    return null
  } finally {
    sessionStorage.removeItem(OIDC_STORAGE_KEY)
  }
}
