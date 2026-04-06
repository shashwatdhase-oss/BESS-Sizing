/** @type {import('next').NextConfig} */
const nextConfig = {
  async rewrites() {
    return [
      {
        source: '/api/calculate',
        destination: 'http://localhost:5050/calculate',
      },
      {
        source: '/api/export',
        destination: 'http://localhost:5050/export',
      },
    ];
  },
};

module.exports = nextConfig;
