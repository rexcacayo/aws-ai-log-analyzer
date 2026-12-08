const api = process.env.AI_LOG_ANALYZER_API_URL || "http://127.0.0.1:8000";

const config = {
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${api}/api/:path*` }];
  },
};

export default config;
