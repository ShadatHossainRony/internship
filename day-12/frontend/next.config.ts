import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  agentRules: false,
  // Server Actions accept 1 MB by default; uploads may be 5 MB plus the multipart overhead.
  experimental: { agentUpgrade: false, serverActions: { bodySizeLimit: "6mb" } },
  logging: { fetches: { fullUrl: true } },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
