const api = process.env.LEXSENTINEL_API || "http://127.0.0.1:8000";

/** @type {import('next').NextConfig} */
const nextConfig = {
  async rewrites() {
    return [{ source: "/lex/:path*", destination: `${api}/:path*` }];
  },
};

export default nextConfig;
