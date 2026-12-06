import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// `npm run build` writes the finished site into the back-end's static folder, which the back-end
// serves at "/". The build is committed, so running Wearwise needs Python only, not Node.
export default defineConfig({
  plugins: [react()],
  base: './',
  build: { outDir: '../backend/app/static', emptyOutDir: true },
  // `npm run dev` serves the page with hot reload and forwards /api to the back-end on port 8000.
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
  test: { environment: 'node' },
});
