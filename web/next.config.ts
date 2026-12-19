import type { NextConfig } from "next";

// The interface is built once into static files (web/out) and served by the Python server,
// so the demo needs no Node process and nothing from the internet at run time.
const nextConfig: NextConfig = {
  output: "export",
  images: { unoptimized: true },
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
