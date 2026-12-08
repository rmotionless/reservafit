import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// El build se escribe en static/schedule/ para que Django lo sirva con WhiteNoise.
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: "../static/schedule",
    emptyOutDir: true,
    rollupOptions: {
      input: "src/main.jsx",
      output: {
        entryFileNames: "schedule.js",
        assetFileNames: (a) => (a.name && a.name.endsWith(".css") ? "schedule.css" : "[name][extname]"),
      },
    },
  },
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
