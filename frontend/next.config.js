/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  async rewrites() {
    // Dev proxy: /api/* và /health -> backend FastAPI :8000 (same-origin, no CORS)
    const api = process.env.INTERNAL_API_URL || "http://backend:8000";
    return [
      { source: "/api/:path*", destination: `${api}/api/:path*` },
      { source: "/health", destination: `${api}/health` },
    ];
  },
};
module.exports = nextConfig;
