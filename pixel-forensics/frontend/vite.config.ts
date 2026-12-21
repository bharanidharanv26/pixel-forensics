import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwind from "@tailwindcss/vite";
export default defineConfig({
  plugins: [react(), tailwind()],
  envDir: "..",
  optimizeDeps: {
    include: [
      "recharts",
      "zustand",
      "@radix-ui/react-slot",
      "class-variance-authority",
      "tailwind-merge",
      "clsx",
    ],
  },
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
