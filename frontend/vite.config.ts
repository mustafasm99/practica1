import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

// In development the API is proxied, so the session cookie is same-origin.
// Settings come from .env / .env.local (see .env.example) or the shell environment.
export default defineConfig(({ mode }) => {
  // "" loads every variable, not only VITE_*: these configure the dev server and
  // never reach the browser bundle.
  const env = loadEnv(mode, ".", "");
  return {
    plugins: [react()],
    server: {
      port: Number(env.PORT) || 5173,
      strictPort: true,
      proxy: { "/api": env.API_URL || "http://localhost:8000" },
    },
  };
});
