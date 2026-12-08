import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dos vistas React (horario del socio y panel de gerencia) compiladas en static/app/
// con nombres fijos para que las plantillas de Django las enlacen con {% static %}.
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: "../static/app",
    emptyOutDir: true,
    rollupOptions: {
      input: { schedule: "src/schedule/main.jsx", dashboard: "src/dashboard/main.jsx" },
      output: {
        entryFileNames: "[name].js",
        chunkFileNames: "[name].js",
        assetFileNames: "[name][extname]",
        manualChunks: (id) => (id.includes("node_modules") ? "vendor" : undefined),
      },
    },
  },
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
