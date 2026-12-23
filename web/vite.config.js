import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Pendant le développement, les appels /api/* sont redirigés vers le backend FastAPI.
// L'application web n'a donc jamais besoin de connaître l'adresse du backend.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: process.env.TENSIFT_API_URL ?? "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
