import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import pkg from "./package.json";

// K39: talaffuz fayllari versiyasi — ovoz qayta yaratilsa (manifest o'zgarsa) /audio/ manzili o'zgaradi,
// telefon WebView eski mp3 ni keshdan chalmaydi (backend versiyali manzilni uzoq keshlaydi).
const audioVersion = createHash("sha1")
  .update(readFileSync(new URL("../content/audio_manifest.json", import.meta.url)))
  .digest("hex")
  .slice(0, 10);

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // Profil pastidagi «Arabiy · v1.x» (K26)
  define: { __APP_VERSION__: JSON.stringify(pkg.version), __AUDIO_VERSION__: JSON.stringify(audioVersion) },
  server: {
    host: true,
    // cloudflared/ngrok tunnel domenlari uchun
    allowedHosts: true,
    proxy: {
      // K30: /api/v2/live/ws — jonli ovozli suhbat ham WebSocket
      "/api": { target: "http://localhost:8000", ws: true },
      // K25 Oktagon — jonli jang WebSocket orqali
      "/ws": { target: "ws://localhost:8000", ws: true },
    },
  },
});
