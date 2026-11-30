export default {
  devIndicators: false,
  allowedDevOrigins: ["localhost", "127.0.0.1"],
  skipTrailingSlashRedirect: true,
  experimental: { cpus: 2 },
  async redirects() {
    return ["/workspace", "/account", "/onboarding", "/books/:path*"].map(source => ({
      source,
      missing: [{ type: "cookie", key: "sessionid" }],
      destination: "/login",
      permanent: false,
    }));
  },
  async rewrites() {
    const apiUrl = (process.env.API_INTERNAL_URL || "http://api:8000").replace(/\/+$/, "");
    return [{ source: "/api/:path*", destination: `${apiUrl}/api/:path*/` }];
  },
};
