import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": { target: process.env.SS_API ?? "http://localhost:8000", ws: true, changeOrigin: true } } },
  build: { chunkSizeWarningLimit: 700, assetsInlineLimit: 0 },
});
