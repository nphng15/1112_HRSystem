/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Proxy mặc định ngắt sau 30 giây im lặng, ngắn hơn STT + LLM cho một câu trả lời dài.
  experimental: { proxyTimeout: 600_000 },
  // Chỉ Dockerfile bật standalone; chạy tay vẫn dùng `next start`.
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
  async rewrites() {
    // Dev proxy: /api/* và /health -> backend FastAPI :8000 (same-origin, no CORS)
    const api = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
    return [
      { source: "/api/:path*", destination: `${api}/api/:path*` },
      { source: "/health", destination: `${api}/health` },
    ];
  },
};
module.exports = nextConfig;
