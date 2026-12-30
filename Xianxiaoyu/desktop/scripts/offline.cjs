/* global require, __dirname, process, Response, URL, clearTimeout, setTimeout */
/* eslint-disable @typescript-eslint/no-require-imports */
const { app, BrowserWindow, protocol, net } = require('electron');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { spawn } = require('node:child_process');
const { createInterface } = require('node:readline');
const fs = require('node:fs');
const desktop = path.resolve(__dirname, '..');
const portable = process.argv.includes('--portable');
const service = path.resolve(desktop, '../service');
const dataHome = portable
  ? path.join(process.env.LOCALAPPDATA || app.getPath('appData'), 'XianXiaoYuDemo-r2')
  : service;
const root = path.join(desktop, 'out/renderer');
const profile = portable
  ? path.join(dataHome, 'profile')
  : path.join(app.getPath('temp'), 'xianxiaoyu-offline-profile');
fs.mkdirSync(profile, { recursive: true });
app.setPath('userData', profile);
protocol.registerSchemesAsPrivileged([
  { scheme: 'app', privileges: { standard: true, secure: true, supportFetchAPI: true } },
]);
let worker,
  fault = false;
const waiting = [];
function stop() {
  const child = worker;
  worker = undefined;
  child?.stdin.end();
  for (const finish of waiting.splice(0)) finish(Response.json(null, { status: 502 }));
  fault = false;
}
function start() {
  if (worker) return;
  const python = portable
    ? path.join(desktop, 'worker', 'deal-worker.exe')
    : path.join(
        service,
        '.venv',
        process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python',
      );
  const env = { PYTHONUTF8: '1', PYTHONNOUSERSITE: '1' };
  for (const key of ['SystemRoot', 'TEMP', 'TMP', 'HOME', 'USERPROFILE', 'LANG'])
    if (process.env[key]) env[key] = process.env[key];
  const args = portable ? [] : ['-m', 'scripts.deal_stdio'];
  if (process.argv.includes('--demo-test')) args.push('--demo-test');
  const child = spawn(python, args, {
    cwd: dataHome,
    windowsHide: true,
    env,
    stdio: ['pipe', 'pipe', 'ignore'],
  });
  worker = child;
  const failed = () => {
    if (child === worker) stop();
  };
  child.once('error', failed);
  child.once('exit', failed);
  child.stdin.on('error', failed);
  createInterface({ input: child.stdout }).on('line', (line) => {
    if (child !== worker) return;
    try {
      const { status, data } = JSON.parse(line);
      const reply = Response.json(data, { status, headers: { 'Cache-Control': 'no-store' } });
      waiting.shift()?.(reply);
    } catch {
      failed();
    }
  });
}
async function handle(req) {
  const url = new URL(req.url);
  if (url.host !== 'demo') return new Response(null, { status: 403 });
  if (req.method === 'POST' && url.pathname === '/demo/control') {
    const { action } = await req.json();
    if (action === 'start') start();
    else if (action === 'stop') stop();
    else if (action === 'fail' || action === 'recover') fault = action === 'fail';
    else return new Response(null, { status: 400 });
    return Response.json({ running: !!worker, fault });
  }
  if (url.pathname === '/api/pricing/lab' && ['POST', 'GET'].includes(req.method)) {
    const child = worker;
    const body = req.method === 'POST' ? await req.json() : undefined;
    if (!child || child !== worker) return Response.json(null, { status: 502 });
    return new Promise((resolve) => {
      const timer = setTimeout(() => {
        if (child === worker) stop();
      }, 8500);
      waiting.push((response) => {
        clearTimeout(timer);
        resolve(response);
      });
      // 冻结版 Python 在 Windows 上可能按本地代码页读取标准输入。
      const line = JSON.stringify({ method: req.method, body, fault }).replace(
        /[^\x20-\x7e]/g,
        (c) => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'),
      );
      child.stdin.write(line + '\n');
    });
  }
  if (req.method !== 'GET' || !/^\/(index\.html|assets\/[\w.-]+\.(js|css))$/.test(url.pathname))
    return new Response(null, { status: 404 });
  return net.fetch(pathToFileURL(path.join(root, url.pathname.slice(1))).href);
}
app.whenReady().then(async () => {
  const win = new BrowserWindow({
    width: 1230,
    height: 930,
    minWidth: 850,
    minHeight: 620,
    autoHideMenuBar: true,
    webPreferences: {
      sandbox: true,
      nodeIntegration: false,
      contextIsolation: true,
      partition: 'demo',
    },
  });
  const session = win.webContents.session;
  session.protocol.handle('app', handle);
  session.setPermissionRequestHandler((_wc, _permission, callback) => callback(false));
  session.webRequest.onBeforeRequest(
    { urls: ['http://*/*', 'https://*/*', 'ws://*/*', 'wss://*/*'] },
    (_details, cb) => cb({ cancel: true }),
  );
  win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  win.webContents.on('will-navigate', (e) => e.preventDefault());
  win.on('closed', () => app.quit());
  await win.loadURL('app://demo/index.html');
});
app.on('before-quit', stop);
