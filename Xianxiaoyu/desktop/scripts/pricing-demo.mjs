import { writeFile, mkdir } from 'node:fs/promises';
import { build } from 'vite';
import react from '@vitejs/plugin-react';
const [bundle] = await build({
  configFile: false,
  plugins: [react()],
  define: { 'process.env.NODE_ENV': '"production"' },
  build: {
    write: false,
    lib: { entry: 'src/renderer/pricing-demo.tsx', name: 'PricingDemo', formats: ['iife'] },
  },
});
const js = bundle.output.find((x) => x.type === 'chunk').code;
const css = bundle.output.find((x) => x.fileName.endsWith('.css')).source;
await mkdir('release', { recursive: true });
await writeFile(
  'release/闲小鱼-议价工作台.html',
  `<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'"><title>闲小鱼 · 议价工作台</title><style>${css}</style><body><div id="root"></div><script>${js.replace(/<\/script/gi, '<\\/script')}</script></body></html>`,
);
