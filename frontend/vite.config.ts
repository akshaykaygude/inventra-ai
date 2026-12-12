import react from "@vitejs/plugin-react";
import tailwind from "@tailwindcss/vite";
import { defineConfig, loadEnv } from "vite";
export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwind()],
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          "schema-validation": ["zod"],
          "react-runtime": ["react", "react-dom"],
        },
      },
    },
  },
  server: {
    host: "127.0.0.1",
    proxy: {
      "/api":
        loadEnv(mode, process.cwd(), "").INVENTRA_API_TARGET ||
        "http://127.0.0.1:8000",
    },
  },
}));
