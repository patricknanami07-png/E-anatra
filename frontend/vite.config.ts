import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// En développement, l'API Django (port 8000) est appelée à travers le serveur Vite : pas de CORS à gérer.
const backend = process.env.VITE_BACKEND_URL || "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": backend,
      "/media": backend,
      "/static": backend,
    },
  },
  build: { sourcemap: false, chunkSizeWarningLimit: 600 },
});
