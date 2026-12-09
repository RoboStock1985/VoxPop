import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { resolve } from 'node:path';
import { defineConfig } from 'vite';

/**
 * The engine serves ui/dist itself in production. In development the Vite
 * server (port 8695, strictPort) proxies /api (JSON, SSE and WebSockets) to an
 * engine started with --dev-no-auth, or to the mock in ui/mock.
 * VOXPOP_ENGINE_URL overrides the target. There is no `vite preview` (SPEC 1.7).
 */
const engineUrl = process.env['VOXPOP_ENGINE_URL'] ?? 'http://127.0.0.1:8690';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: '127.0.0.1',
    port: 8695,
    strictPort: true,
    proxy: {
      '/api': {
        target: engineUrl,
        // Host and Origin must name the engine's own port, not Vite's, so the
        // dev server also works against an engine with auth enabled.
        changeOrigin: true,
        headers: { origin: new URL(engineUrl).origin },
        ws: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    // The app only ever runs in the installed Chrome --app window (minimum 129).
    target: 'chrome129',
    sourcemap: true,
    // Two entries: the app and the fixtures-only gallery (SPEC 18.11.1).
    rollupOptions: {
      input: {
        main: resolve(import.meta.dirname, 'index.html'),
        gallery: resolve(import.meta.dirname, 'gallery.html'),
      },
    },
  },
});
