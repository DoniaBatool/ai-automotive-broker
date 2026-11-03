import type { NextConfig } from "next";

// Where FastAPI runs. The browser never calls it directly: every /api/*
// request goes to this Next.js app and is forwarded server-side, so the
// admin cookie stays first-party (CRM_SPEC.md §7.6, Q-10).
const API_BASE_URL = (process.env.API_BASE_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_BASE_URL}/api/:path*` }];
  },
};

export default nextConfig;
