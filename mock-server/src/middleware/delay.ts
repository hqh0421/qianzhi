/**
 * 延迟模拟工具
 * 根据场景配置或响应定义添加随机抖动延迟
 */

export function simulateDelay(delayMs: number): Promise<void> {
  if (delayMs <= 0) return Promise.resolve();
  // ±20% 随机抖动
  const jitter = delayMs * 0.2 * (Math.random() * 2 - 1);
  const actual = Math.max(0, Math.round(delayMs + jitter));
  return new Promise((resolve) => setTimeout(resolve, actual));
}
