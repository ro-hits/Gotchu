/// <reference types="vitest/config" />
import { defineConfig } from 'vite';

export default defineConfig({
  oxc: {
    jsx: { runtime: 'automatic', importSource: 'preact' },
  },
  server: {
    // The demo store lives at http://localhost:5173/demo/
    // API calls go to the Python server.
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
  build: {
    // One self-contained file a store can load with a script tag.
    lib: {
      entry: 'src/loader.ts',
      name: 'Gotchu',
      formats: ['iife'],
      fileName: () => 'gotchu.js',
    },
    outDir: 'dist',
    emptyOutDir: true,
  },
  test: {
    environment: 'jsdom',
  },
});
