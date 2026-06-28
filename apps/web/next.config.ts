import type { NextConfig } from 'next'
import { backendApiUrl } from './lib/api-config'

const nextConfig: NextConfig = {
  reactStrictMode: true,
  output: 'standalone',
  transpilePackages: ['elkjs'],

  webpack: (config) => {
    // elkjs 尝试 require('web-worker')，浏览器端不需要
    config.resolve.fallback = { ...config.resolve.fallback, 'web-worker': false }
    return config
  },

  async rewrites() {
    return [
      {
        source: '/api/v1/:path*',
        destination: `${backendApiUrl()}/:path*`,
      },
    ]
  },
}

export default nextConfig
