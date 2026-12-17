import { existsSync, readFileSync } from "node:fs";
import { parseEnv } from "node:util";
import type { NextConfig } from "next";

// The project keeps its keys in one .env file, one folder up. The dashboard takes only the one it needs.
const envFile = "../.env";
if (!process.env.API_SECRET && existsSync(envFile)) {
  process.env.API_SECRET = parseEnv(readFileSync(envFile, "utf8")).API_SECRET;
}

const nextConfig: NextConfig = {
  poweredByHeader: false,
  devIndicators: false, // the badge covered the Log out button
  turbopack: {
    rules: { "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" } },
  },
};

export default nextConfig;
