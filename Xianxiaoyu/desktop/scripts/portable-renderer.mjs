import { build } from 'vite';
import react from '@vitejs/plugin-react';
import { writeFile, mkdir } from 'node:fs/promises';
import { resolve } from 'node:path';
import { argv } from 'node:process';
const root = resolve(argv[2], 'desktop/out/renderer');
const [bundle] = await build({
  configFile: false,
  plugins: [react()],
  define: { 'process.env.NODE_ENV': '"production"' },
  build: {
    write: false,
    lib: { entry: 'scripts/portable-entry.tsx', name: 'OfflineDemo', formats: ['iife'] },
  },
});
await mkdir(resolve(root, 'assets'), { recursive: true });
await writeFile(
  resolve(root, 'assets/offline.js'),
  bundle.output.find((x) => x.type === 'chunk').code,
);
await writeFile(
  resolve(root, 'assets/offline.css'),
  bundle.output.find((x) => x.fileName.endsWith('.css')).source,
);
await writeFile(
  resolve(root, 'index.html'),
  `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'self';connect-src 'self';object-src 'none'"><title>闲小鱼 · 离线议价演示</title><link rel="stylesheet" href="./assets/offline.css"></head><body><div id="root"></div><script src="./assets/offline.js"></script></body></html>`,
);
