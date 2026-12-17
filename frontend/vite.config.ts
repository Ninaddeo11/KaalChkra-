import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwind from "@tailwindcss/vite";
export default defineConfig({
  plugins: [react(), tailwind()],
  // Vercel routes /v1 before Vite. This proxy is only for standalone development.
  server: process.env.VERCEL ? {} : {
    proxy: { "/v1": { target: process.env.LOCAL_API_ORIGIN || "http://127.0.0.1:8000", ws: true } },
  },
});
