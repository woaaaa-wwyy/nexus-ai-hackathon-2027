import { useEffect, useState } from 'react';
import type { DemoAction } from '../../shared/deal';
import { controlDemo, readDeal } from '../api/deal';
import PageHeader from '../components/ui/PageHeader';
import DealLab from './DealLab';

export default function OfflineWorkbench() {
  const [running, setRunning] = useState(false);
  const [fault, setFault] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const [key, refresh] = useState(0);
  useEffect(() => {
    document.title = '闲小鱼 · 离线议价演示';
  }, []);
  async function command(action: DemoAction) {
    setBusy(true);
    try {
      const state = await controlDemo(action);
      if (action !== 'stop') {
        if (!state.running) throw new Error();
        await readDeal();
      }
      setRunning(state.running);
      setFault(state.fault);
      if (action === 'recover') refresh((k) => k + 1);
      setFailed(false);
    } catch {
      await controlDemo('stop').catch(() => undefined);
      setRunning(false);
      setFault(false);
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="mx-auto max-w-6xl p-6">
      <PageHeader
        eyebrow="闲小鱼 / 本机离线模式"
        title="Agent 工作台"
        description="本机运行，不联网，不需要账号"
        actions={
          running ? (
            <>
              <button
                disabled={busy}
                className="btn btn-secondary"
                onClick={() => command(fault ? 'recover' : 'fail')}
              >
                {fault ? '恢复复核' : '模拟复核故障'}
              </button>
              <button className="btn btn-secondary" disabled={busy} onClick={() => command('stop')}>
                停止并返回
              </button>
            </>
          ) : undefined
        }
      />
      {fault && running && (
        <div className="mb-4 rounded-xl bg-amber-100 p-3 text-sm" role="status">
          模拟故障中 · 校验与批准会被阻止。恢复复核后请重新核对，系统不会自动重试。
        </div>
      )}
      {running ? (
        <DealLab standalone key={key} />
      ) : (
        <section className="mx-auto mt-14 max-w-3xl overflow-hidden rounded-3xl bg-white shadow-card">
          <div className="bg-teal-950 p-9 text-white">
            <span className="text-sm text-teal-200">模拟服务 · {busy ? '正在连接' : '已停止'}</span>
            <h2 className="mt-3 text-3xl font-bold">议价与审批</h2>
            <p className="mt-4 text-sm text-teal-100">
              从买家出价到店主决定，试试在审批前撤价或更改运费。
            </p>
          </div>
          <div className="space-y-5 p-9 text-sm leading-7">
            <p>启动后会恢复上次的演示记录。请只输入虚构对话。</p>
            {failed && (
              <p role="alert" className="text-rose-700">
                无法启动本地服务。请检查演示数据目录写入权限。便携版请重新完整解压，源码版请检查
                service 虚拟环境。
              </p>
            )}
            <button
              disabled={busy}
              onClick={() => command('start')}
              className="rounded-xl bg-teal-800 px-6 py-3 font-semibold text-white disabled:opacity-50"
            >
              {busy ? '正在启动…' : '启动离线演示'}
            </button>
          </div>
        </section>
      )}
    </main>
  );
}
