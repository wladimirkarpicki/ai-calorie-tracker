import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  // base ./ : собранный Mini App должен рендериться по file:// (render-гейты
  // и статическая раздача без веб-сервера), иначе index.html тянет /assets.
  base: "./",
  plugins: [react()],
  build: {
    outDir: "dist",
    sourcemap: false,
  },
  server: {
    port: 5173,
  },
});
