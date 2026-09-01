import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The dev server proxies /api to the FastAPI backend so the SPA and API share an origin.
export default defineConfig({
  // Served under /app/ both by the Vite dev server and by the FastAPI
  // StaticFiles mount in production (single-origin, no CORS, WS just works).
  base: "/app/",
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: process.env.VITE_API_TARGET || "http://localhost:8123",
        changeOrigin: true,
        ws: true,
      },
    },
  },
});
