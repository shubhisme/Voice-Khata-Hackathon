import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Self-contained server for the Docker image (web/Dockerfile copies .next/standalone).
  output: "standalone",
  cacheComponents: true,
  partialPrefetching: true,
  poweredByHeader: false,
  // The /api/* proxy lives in app/api/[...path]/route.ts so its target is read at runtime.
};

export default nextConfig;
