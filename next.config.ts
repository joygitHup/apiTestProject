import type { NextConfig } from 'next';

const nextConfig: NextConfig = {
  // outputFileTracingRoot: path.resolve(__dirname, '../../'),  // Uncomment and add 'import path from "path"' if needed
  /* config options here */
  serverExternalPackages: ['coze-coding-dev-sdk'],
  // 允许通过局域网 IP 访问开发服务，避免 HMR/调试端点被 Next 判定为跨源
  allowedDevOrigins: [
    '*.dev.coze.site',
    'localhost',
    '127.0.0.1',
    '192.168.77.86',
  ],
  images: {
    remotePatterns: [
      {
        protocol: 'https',
        hostname: '*',
        pathname: '/**',
      },
    ],
  },
};

export default nextConfig;
