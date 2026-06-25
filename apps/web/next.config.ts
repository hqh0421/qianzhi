import type { NextConfig } from 'next'
import { backendApiUrl } from './lib/api-config'

const nextConfig: NextConfig = {
  reactStrictMode: true,
  output: 'standalone',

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
