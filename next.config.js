/** @type {import('next').NextConfig} */
const nextConfig = {
  // Stable React Compiler support (v16)
  experimental: {
    reactCompiler: true,
  },
  // Rewrite /api calls to the Railway-hosted Python worker
  async rewrites() {
    const workerUrl = process.env.WORKER_URL || 'http://localhost:8000';
    return {
      beforeFiles: [
        {
          source: '/api/:path*',
          destination: `${workerUrl}/api/:path*`,
        },
      ],
    };
  },
  // Enable image optimization for the Makie glyph and other assets
  images: {
    unoptimized: true, // For static export; remove if using dynamic rendering
  },
};

export default nextConfig;
