import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import fs from 'fs';
import path from 'path';
import {defineConfig} from 'vite';

export default defineConfig(() => {
  return {
    plugins: [
      react(),
      tailwindcss(),
      // Copies src/assets into dist/ so root-relative URLs like
      // "/src/assets/images/..." (e.g. generate_image output) still resolve
      // in production builds. Do not remove.
      {
        name: 'copy-unbundled-src-assets',
        apply: 'build',
        closeBundle(error?: Error): void {
          if (error) {
            return;
          }
          const distDir = path.resolve(__dirname, 'dist');
          const srcAssets = path.resolve(__dirname, 'src/assets');
          const distAssets = path.resolve(distDir, 'src/assets');
          if (fs.existsSync(distDir) && fs.existsSync(srcAssets)) {
            fs.cpSync(srcAssets, distAssets, {recursive: true, force: true});
          }
        },
      },
      {
        name: 'serve-and-copy-cesium-assets',
        configureServer(server) {
          const cesiumRoot = path.resolve(__dirname, 'node_modules/cesium/Build/Cesium');
          const mimeTypes: Record<string, string> = {
            '.js': 'application/javascript',
            '.mjs': 'application/javascript',
            '.css': 'text/css',
            '.json': 'application/json',
            '.wasm': 'application/wasm',
            '.png': 'image/png',
            '.svg': 'image/svg+xml',
            '.jpg': 'image/jpeg',
            '.woff2': 'font/woff2',
            '.glsl': 'text/plain',
          };
          server.middlewares.use('/cesium', (req, res, next) => {
            const rel = (req.url || '/').split('?')[0].replace(/^\/+/, '');
            const target = path.resolve(cesiumRoot, rel);
            if (!target.startsWith(cesiumRoot) || !fs.existsSync(target) || fs.statSync(target).isDirectory()) {
              return next();
            }
            const ext = path.extname(target).toLowerCase();
            res.setHeader('Content-Type', mimeTypes[ext] || 'application/octet-stream');
            fs.createReadStream(target).pipe(res);
          });
        },
        closeBundle(error?: Error): void {
          if (error) return;
          const cesiumRoot = path.resolve(__dirname, 'node_modules/cesium/Build/Cesium');
          const distCesium = path.resolve(__dirname, 'dist/cesium');
          for (const sub of ['Workers', 'Assets', 'Widgets', 'ThirdParty']) {
            const src = path.join(cesiumRoot, sub);
            if (fs.existsSync(src)) {
              fs.cpSync(src, path.join(distCesium, sub), {recursive: true, force: true});
            }
          }
        },
      },
    ],
    define: {
      CESIUM_BASE_URL: JSON.stringify('/cesium/'),
    },
    // Pre-bundle pre-installed React hook libraries at boot so lazy discovery
    // with HMR disabled cannot split React across mismatched .vite/deps hashes.
    optimizeDeps: {
      include: ['react', 'react-dom', 'react-dom/client', 'lucide-react'],
    },
    resolve: {
      dedupe: ['react', 'react-dom'],
      alias: {
        '@': path.resolve(__dirname, '.'),
      },
    },
    server: {
      // HMR is disabled in AI Studio via DISABLE_HMR env var.
      // Do not modify—file watching is disabled to prevent flickering during agent edits.
      hmr: process.env.DISABLE_HMR !== 'true',
      // Disable file watching when DISABLE_HMR is true to save CPU during agent edits.
      watch: process.env.DISABLE_HMR === 'true' ? null : { ignored: ['**/backend/**'] },
      proxy: {
        '/api': {
          target: 'http://127.0.0.1:8010',
          changeOrigin: true,
        },
      },
    },
  };
});
