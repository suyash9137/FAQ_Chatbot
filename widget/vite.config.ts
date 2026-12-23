import { defineConfig } from "vite";

export default defineConfig({
  build: {
    lib: {
      entry: "src/widget.ts",
      name: "CiteFAQWidget",
      formats: ["iife"],
      fileName: () => "citefaq-widget.js",
    },
    outDir: "dist",
    emptyOutDir: true,
    target: "es2020",
    minify: "esbuild",
  },
});
