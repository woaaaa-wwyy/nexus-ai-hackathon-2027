/* global require, __dirname, process, console */
/* eslint-disable @typescript-eslint/no-require-imports */
const { _electron } = require(process.argv[2] || 'playwright');
const path = require('node:path');
const fs = require('node:fs');
const portable = process.argv[3] && path.resolve(process.argv[3]);
const root = portable ? path.join(portable, 'desktop') : path.resolve(__dirname, '..');
const tmp = fs.mkdtempSync(path.join(require('node:os').tmpdir(), 'deal-electron-'));
async function launch(second) {
  const app = await _electron.launch({
    executablePath: portable
      ? path.join(portable, 'runtime/electron.exe')
      : path.join(root, 'node_modules/electron/dist/electron.exe'),
    cwd: root,
    args: ['scripts/offline.cjs', portable ? '--portable' : '--demo-test'],
    env: {
      SystemRoot: process.env.SystemRoot,
      USERPROFILE: process.env.USERPROFILE,
      TEMP: tmp,
      TMP: tmp,
      LOCALAPPDATA: tmp,
      Path: portable ? path.join(process.env.SystemRoot, 'System32') : process.env.Path,
    },
    timeout: 15000,
  });
  try {
    const w = await app.firstWindow({ timeout: 10000 });
    w.setDefaultTimeout(6000);
    w.on('pageerror', (e) => console.error(e.message));
    const click = (name) => w.getByRole('button', { name, exact: true }).click();
    const check = (text) => w.getByText(text, { exact: true }).first().waitFor();
    const analyze = async (text) => {
      await w.getByLabel('买家消息').fill(text);
      await click('作为新消息分析');
      await check('已识别 · 未申请审批');
      await click('校验并申请审批');
      await check('待店主确认');
    };
    try {
      await click('启动离线演示');
      if (second) {
        await check('已模拟批准');
        if (portable && !fs.existsSync(path.join(tmp, 'XianXiaoYuDemo-r2/data/desktop-demo.sqlite3')))
          throw Error('user database missing');
        if (await w.getByRole('button', { name: '模拟批准' }).count())
          throw Error('reused approval');
        return;
      }
      await check('等待消息');
      await analyze('185包邮');
      await click('模拟买家撤价');
      await check('买家已撤回出价');
      await analyze('180包邮');
      await click('模拟复核故障');
      await click('模拟批准');
      await w.getByRole('alert').waitFor();
      await click('人工接管');
      await check('人工接管中');
      await click('停止并返回');
      await click('启动离线演示');
      await check('人工接管中');
      await click('恢复模拟');
      await check('已恢复 · 等待新消息');
      await analyze('187包邮');
      await click('模拟批准');
      await check('已模拟批准');
      await w.screenshot({
        path: portable ? 'portable-deal.png' : 'desktop-deal.png',
        fullPage: true,
      });
    } catch (e) {
      console.error(
        await w
          .locator('body')
          .innerText({ timeout: 1000 })
          .catch(() => w.url()),
      );
      throw e;
    }
  } finally {
    await app.close();
  }
}
launch(false)
  .then(() => launch(true))
  .then(() =>
    console.log(
      'PASS Electron cold start, withdrawal, failed approval, takeover, stop/start, acceptance, relaunch',
    ),
  )
  .catch((e) => {
    console.error(e);
    process.exitCode = 1;
  });
