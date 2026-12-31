import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  base: "./",
  plugins: [react()],
  server: {
    port: 5273,
    proxy: {
      "/api": { target: "http://127.0.0.1:8848", changeOrigin: true },
      "/charts": { target: "http://127.0.0.1:8848", changeOrigin: true },
    },
  },
  build: { outDir: "dist", assetsDir: "assets", sourcemap: false },
});
