import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(import.meta.dirname, "src") } },
  // e2e-тесты Playwright запускаются отдельно, не через Vitest.
  test: { exclude: ["e2e/**", "node_modules/**"] },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: process.env.API_URL || "http://127.0.0.1:8000",
        rewrite: (url) => url.replace(/^\/api/, ""),
      },
    },
  },
});
