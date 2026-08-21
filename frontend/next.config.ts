import type { NextConfig } from 'next'
import { backendApiUrl } from './lib/api-config'

const nextConfig: NextConfig = {
  reactStrictMode: true,
  output: 'standalone',
  // Keep development artifacts separate from `next build`. Running a build
  // while the local dev server is alive otherwise rewrites `.next` underneath
  // it, leaving refreshed pages with 404s for bootstrap chunks and no hydration.
  distDir: process.env.NODE_ENV === 'development' ? '.next-dev' : '.next',
  transpilePackages: ['elkjs'],

  // Turbopack dev 模式（--turbopack）：持久化缓存，重启后冷启动快 5-10x
  experimental: {
    turbo: {
      resolveAlias: {
        // elkjs 尝试 require('web-worker')，浏览器端不需要
        'web-worker': './lib/empty-module.ts',
      },
    },
  },

  webpack: (config) => {
    // elkjs 尝试 require('web-worker')，浏览器端不需要
    // 仅生产构建（next build）时生效
    config.resolve.fallback = { ...config.resolve.fallback, 'web-worker': false }
    return config
  },

  async rewrites() {
    return [
      {
        source: '/conversations/:conversationId',
        destination: '/?module=chat&conversationId=:conversationId',
      },
      {
        source: '/workflows/:workflowId',
        destination: '/?module=workflow&workflowId=:workflowId',
      },
      {
        source: '/logs/:runId',
        destination: '/?module=logs&runId=:runId',
      },
      {
        source: '/api/v1/:path*',
        destination: `${backendApiUrl()}/:path*`,
      },
    ]
  },
}

export default nextConfig
