import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The API (FastAPI) runs on :8000; in dev the browser talks to Vite and Vite proxies /api.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  build: { sourcemap: false, chunkSizeWarningLimit: 700 },
});
