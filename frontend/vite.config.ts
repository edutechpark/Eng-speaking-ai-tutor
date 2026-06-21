import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: "autoUpdate",
      manifest: {
        name: "English Conversation Tutor",
        short_name: "EngTutor",
        description: "성인 학습자를 위한 음성 영어 회화 튜터",
        theme_color: "#0ea5e9",
        background_color: "#ffffff",
        display: "standalone",
        start_url: "/",
        icons: [],
      },
      // Cache the SRS review shell for offline daily review (DEVELOPMENT_PLAN §5).
      workbox: { navigateFallback: "/index.html" },
    }),
  ],
  server: {
    port: 5173,
    proxy: {
      // Port 8001 picked to avoid clashing with other backends on :8000.
      "/api": "http://localhost:8001",
      "/ws": { target: "ws://localhost:8001", ws: true },
    },
  },
});
