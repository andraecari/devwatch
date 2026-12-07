import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

// `npm run dev` proxies the API to a running server. Set DEVWATCH_SERVER in web/.env.local.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "DEVWATCH_");
  return {
    plugins: [react(), tailwindcss()],
    server: {
      proxy: { "/api": { target: env.DEVWATCH_SERVER ?? "http://localhost:8420", changeOrigin: true } },
    },
  };
});
