/** @type {import('next').NextConfig} */
const nextConfig = {
  agentRules: false,
  devIndicators: false,
  experimental: { agentUpgrade: false },
  serverExternalPackages: ["@electric-sql/pglite", "pyodide", "pg"],
  outputFileTracingIncludes: {
    "/api/lint": ["./vendor/**/*"],
  },
};

export default nextConfig;
