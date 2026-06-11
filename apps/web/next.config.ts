import type { NextConfig } from 'next'

const nextConfig: NextConfig = {
  reactStrictMode: true,

  async rewrites() {
    // Proxy /api/v1/* to Python FastAPI backend
    // TS Route Handlers remain at /api/* as backup
    return [
      {
        source: '/api/v1/:path*',
        destination: 'http://localhost:8000/api/v1/:path*',
      },
    ]
  },
}

export default nextConfig
