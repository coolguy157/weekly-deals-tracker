import { copyFileSync, cpSync, existsSync, mkdirSync } from 'node:fs';
import { resolve } from 'node:path';
import { defineConfig } from 'vite';

/**
 * Copy static runtime artifacts produced by Python CLI (`deals.json`, `stores.json`,
 * `deals/*.json`, `manifest.json`) into `dist/` without relocating where
 * `deals_tracker.src.cli export` writes them.
 */
function copyRuntimeAssets() {
  return {
    name: 'copy-runtime-assets',
    closeBundle() {
      const outDir = resolve(__dirname, 'dist');
      mkdirSync(outDir, { recursive: true });
      for (const file of ['deals.json', 'stores.json', 'manifest.json']) {
        const src = resolve(__dirname, file);
        if (existsSync(src)) {
          copyFileSync(src, resolve(outDir, file));
        }
      }
      const dealsSrc = resolve(__dirname, 'deals');
      if (existsSync(dealsSrc)) {
        cpSync(dealsSrc, resolve(outDir, 'deals'), { recursive: true });
      }
    },
  };
}

export default defineConfig({
  base: './',
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    sourcemap: true,
  },
  plugins: [copyRuntimeAssets()],
});
