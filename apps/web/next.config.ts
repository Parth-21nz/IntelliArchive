import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  experimental: {
    // Three provider attempts at up to 90 seconds each, plus backoff and saving.
    // Next's default rewrite-proxy timeout is only 30 seconds.
    proxyTimeout: 300_000,
  },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${process.env.API_URL || "http://127.0.0.1:8000"}/api/:path*`,
      },
    ];
  },
};
export default nextConfig;
