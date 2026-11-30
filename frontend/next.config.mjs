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
    return [{ source: "/api/:path*", destination: "http://api:8000/api/:path*/" }];
  },
};
