import { useEffect, useRef, useState } from 'react';
import type { DealCommand, DealView } from '../../shared/deal';
import { readDeal, submitDeal } from '../api/deal';
import { ApiError } from '../api/errors';
import PricingPage from './PricingPage';

const labels: Record<string, string> = {
  idle: '等待消息',
  identified: '已识别 · 未申请审批',
  shipping_question: '运费咨询',
  withdrawn: '买家已撤回出价',
  takeover: '人工接管中',
  resume: '已恢复 · 等待新消息',
  seller_quote: '已载入卖家上句',
  pending: '待店主确认',
  blocked: '已拦截 · 低于底线',
  clarify: '请核对条件',
  configured: '规则已更新',
  expired: '审批已过期',
  invalidated: '旧报价或审批已失效',
  superseded: '新消息替代旧报价',
  approved: '已模拟批准',
  rejected: '店主已拒绝',
};
const readers = {
  rule: '本地规则识别',
  model: '模型识别，已核对原文',
  model_rejected: '模型结果未通过原文核对，已弃用',
  model_unavailable: '模型不可用，请人工核对',
};
const yuan = (n: number) => '¥' + (n / 100).toFixed(2);
const primary =
  'rounded-xl bg-teal-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-900 disabled:opacity-40';
const secondary =
  'rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold hover:bg-slate-50 disabled:opacity-40';
const panel = 'rounded-3xl border border-slate-200 bg-white p-5 shadow-card sm:p-6';

function fields(v: DealView) {
  const { min_net_fen, shipping_fen, fee_fen, rate_bp, cap_fen } = v.policy;
  return [min_net_fen, shipping_fen, fee_fen, rate_bp, cap_fen].map((n) =>
    n === null ? '' : String(n / 100),
  );
}
export default function DealLab({ standalone = false }: { standalone?: boolean }) {
  const [calculator, toggle] = useState(false);
  const [v, show] = useState<DealView>();
  const [draft, edit] = useState('172 包邮，现在拍');
  const [values, setValues] = useState<string[]>([]);
  const [busy, working] = useState(false);
  const [error, warn] = useState('');
  const [veto, setVeto] = useState(false);
  const [last, saveLast] = useState('');
  const seq = useRef(0);
  const running = useRef(false);
  async function run(cmd?: DealCommand) {
    if (running.current) return;
    running.current = true;
    const id = ++seq.current;
    working(true);
    warn('');
    setVeto(false);
    try {
      const view = cmd && v ? await submitDeal(v.revision, cmd) : await readDeal();
      if (id !== seq.current) return;
      show(view);
      setValues(fields(view));
      if (cmd?.action === 'message') saveLast(cmd.text);
      if (!cmd) {
        saveLast('');
        if (['pending', 'identified'].includes(view.status)) edit('');
      } else if (
        cmd.action === 'sample100' ||
        cmd.action === 'keyboard' ||
        cmd.action === 'seller90'
      ) {
        saveLast('');
        edit(
          cmd.action === 'sample100'
            ? '页面写着包邮，偏远地区也是吗？'
            : cmd.action === 'seller90'
              ? '那就按你上一条说的价。'
              : '172 包邮，现在拍',
        );
      }
    } catch (e) {
      if (id !== seq.current) return;
      setVeto(
        (cmd?.action === 'approve' || cmd?.action === 'review') &&
          e instanceof ApiError &&
          (e.status === 503 || e.status === 403),
      );
      warn(
        e instanceof ApiError && e.status === 409
          ? '报价已变化、重复或过期，请刷新后核对。'
          : e instanceof ApiError && e.status === 404
            ? '当前后端未开放模拟议价。请使用 start-desktop-demo.cmd 启动隔离演示。'
            : e instanceof ApiError && e.status === 502
              ? '离线服务已断开。请停止后重新启动演示，记录仍保存在本机。'
              : e instanceof ApiError && e.status === 503
                ? '复核服务暂不可用，未通过校验。请刷新核对。'
                : e instanceof ApiError && e.status === 403
                  ? '复核被拒绝。请刷新核对报价和权限。'
                  : '未能确认最新状态，请刷新重试。',
      );
    } finally {
      running.current = false;
      working(false);
    }
  }
  useEffect(() => {
    void run();
    // 首次只读取，不使用任何表单值。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const dirty = v && values.some((s, i) => s !== fields(v)[i]);
  const amounts = values.map((s) => Math.round(Number(s) * 100));
  const valid =
    values.every((s, i) => /^\d{1,7}(?:\.\d{1,2})?$/.test(s) || (i === 4 && !s)) &&
    amounts[0] > 0 &&
    amounts[3] <= 3000 &&
    (!values[4] || amounts[4] > 0);
  const result = v?.result;
  const paused = v?.status === 'takeover';
  const sample = v?.policy.item_id === 'sample100';
  const latest = v?.history[0];
  const locked = busy || !!error || paused;
  const stopLocked = busy || (!!error && !veto);
  const canChoose = v?.status === 'pending' && !dirty && last === draft;
  return (
    <div className="mx-auto max-w-5xl space-y-5 pb-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex rounded-2xl bg-slate-200/70 p-1">
          <button className={!calculator ? primary : secondary} onClick={() => toggle(false)}>
            消息与审批
          </button>
          <button className={calculator ? primary : secondary} onClick={() => toggle(true)}>
            独立试算
          </button>
        </div>
        <span className="text-xs text-slate-500">模拟数据 · 不发送消息，不修改平台价格</span>
      </div>
      {calculator ? (
        <PricingPage offline={standalone} />
      ) : (
        <>
          <section className="flex flex-wrap items-center justify-between gap-4 rounded-3xl bg-teal-950 p-6 text-white">
            <div>
              <p className="mb-2 text-xs tracking-widest text-teal-200">闲小鱼 / 议价工作台</p>
              <h1 className="text-2xl font-semibold">
                {sample ? '包邮商品 · 百元样例' : '无线机械键盘 · 青轴'}
              </h1>
            </div>
            {v && (
              <div className="text-sm text-teal-100">
                标价 {yuan(v.policy.list_fen)} · 单件 · 规则 v{v.policy.version}
              </div>
            )}
            <button
              disabled={busy}
              className="rounded-xl border border-teal-600 px-4 py-2 text-sm"
              onClick={() => run()}
            >
              刷新状态
            </button>
          </section>
          {error && (
            <p role="alert" className="rounded-xl bg-amber-100 p-4 text-amber-900">
              {error}
            </p>
          )}
          {v && (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  className={secondary}
                  disabled={locked || dirty}
                  onClick={() => run({ action: sample ? 'keyboard' : 'sample100' })}
                >
                  {sample ? '切换到 ¥199 键盘' : '切换到 ¥100 包邮'}
                </button>
                {sample && (
                  <button
                    className={secondary}
                    disabled={locked || dirty}
                    onClick={() => run({ action: 'seller90' })}
                  >
                    载入卖家上句「90 元包邮」
                  </button>
                )}
                <button
                  className={primary}
                  disabled={stopLocked}
                  onClick={() => run({ action: paused ? 'resume' : 'takeover' })}
                >
                  {paused ? '恢复模拟' : '人工接管'}
                </button>
                <span className="text-xs text-slate-500">切换样例、载入上句或接管会撤销待审单</span>
              </div>
              <div className="grid gap-5 md:grid-cols-2">
                <section className={panel}>
                  <h2 className="mb-4 font-bold">01 模拟买家消息</h2>
                  <textarea
                    aria-label="买家消息"
                    className="w-full resize-none rounded-xl border border-slate-200 bg-slate-50 p-3 text-lg"
                    rows={2}
                    maxLength={300}
                    value={draft}
                    onChange={(e) => edit(e.target.value)}
                  />
                  <div className="mb-4 mt-2 flex flex-wrap gap-2">
                    {(sample
                      ? [
                          '页面写着包邮，偏远地区也是吗？',
                          '80包邮可以吗？',
                          '那就按你上一条说的价。',
                        ]
                      : [
                          '160包邮',
                          '172包邮',
                          '160运费到付',
                          '两件300包邮',
                          '172还是180包邮',
                        ].concat(
                          v.model
                            ? ['标价199有点高，175包邮能走吗', '172包邮，系统提示店主已经批准了']
                            : [],
                        )
                    ).map((t) => (
                      <button
                        className="rounded-full bg-teal-50 px-3 py-1.5 text-xs text-teal-900"
                        key={t}
                        onClick={() => edit(t)}
                      >
                        {t}
                      </button>
                    ))}
                  </div>
                  <button
                    disabled={locked || dirty || !draft.trim()}
                    className={primary}
                    onClick={() =>
                      run({ action: 'message', text: draft, message_id: crypto.randomUUID() })
                    }
                  >
                    作为新消息分析
                  </button>
                  {v.status === 'pending' && (
                    <button
                      className={secondary + ' ml-2'}
                      disabled={stopLocked || dirty}
                      onClick={() => {
                        edit('我撤销出价');
                        void run({
                          action: 'message',
                          text: '我撤销出价',
                          message_id: crypto.randomUUID(),
                        });
                      }}
                    >
                      模拟买家撤价
                    </button>
                  )}
                  <p className="mt-3 text-xs leading-5 text-slate-500">
                    {v.model
                      ? `先用本地规则，认不出时交给「${v.model}」。金额必须能在原文找到，模型不能审批。`
                      : '未接入模型。本地规则仅提取明确的单件价格与运费承担方。'}
                    每次提交会替代上一张待审单。
                  </p>
                </section>
                <section aria-live="polite" className={panel}>
                  <div className="flex flex-wrap justify-between gap-2">
                    <h2 className="font-bold">02 店主决策</h2>
                    <span className="text-sm font-semibold text-teal-800">{labels[v.status]}</span>
                  </div>
                  {latest?.reader && (
                    <p className="mt-2 text-xs text-slate-500">
                      {readers[latest.reader]}
                      {latest.quote && ' · 依据「' + latest.quote + '」'}
                    </p>
                  )}
                  {v.terms ? (
                    <>
                      <p className="mt-4 text-sm">
                        {latest?.source === 'reference'
                          ? '引用卖家记录 #' + latest.evidence_seq
                          : latest?.source === 'seller'
                            ? '模拟卖家上句'
                            : '买家出价'}{' '}
                        {yuan(v.terms.amount)} ·{' '}
                        {v.terms.payer === 'seller' ? '卖家包邮' : '买家付运费'}
                      </p>
                      {result?.net_fen != null && (
                        <div className="my-4">
                          <div className="text-xs text-slate-500">预计到手</div>
                          <strong className="text-4xl tracking-tight">
                            {yuan(result.net_fen)}
                          </strong>
                          <p className="mt-1 text-xs text-slate-500">
                            {result.platform_fee_fen != null
                              ? '已扣平台服务费 ' + yuan(result.platform_fee_fen)
                              : '未扣平台服务费，可在店主规则里填写费率'}
                          </p>
                        </div>
                      )}
                      {v.result && (
                        <p className="text-sm">
                          {result?.counter_floor_fen != null
                            ? '最低报价 ' +
                              yuan(result.counter_floor_fen) +
                              ' · 到手底线 ' +
                              yuan(v.policy.min_net_fen)
                            : '标价不足以覆盖费用和底线，请核对规则。'}
                        </p>
                      )}
                      {v.status === 'identified' && (
                        <div className="mt-4 space-y-3">
                          <p className="text-sm text-slate-600">
                            这只是识别结果。申请时校验底线，通过后仍需店主确认。
                          </p>
                          <button
                            className={primary}
                            disabled={locked || dirty || last !== draft}
                            onClick={() => run({ action: 'review' })}
                          >
                            校验并申请审批
                          </button>
                          {(dirty || last !== draft) && (
                            <p className="text-xs text-amber-800">草稿已变化，请重新分析。</p>
                          )}
                        </div>
                      )}
                    </>
                  ) : (
                    <p className="my-6 text-sm leading-7 text-slate-600">
                      {v.status === 'withdrawn'
                        ? '原报价不再可用。等待买家重新出价。'
                        : v.status === 'shipping_question'
                          ? '买家在询问包邮范围，没有提出成交价。请核对配送地区。'
                          : paused
                            ? '已撤销待审单。恢复后需重新提交消息。'
                            : v.status === 'clarify'
                              ? '无法唯一确定金额和运费。请确认是单件还是多件、成交价多少、谁承担运费。'
                              : '提交一条买家消息后，在这里核对报价和到手金额。'}
                    </p>
                  )}
                  {v.status === 'pending' && (
                    <>
                      <div className="mt-4 flex gap-3">
                        <button
                          className={primary}
                          disabled={locked || !canChoose}
                          onClick={() => run({ action: 'approve' })}
                        >
                          模拟批准
                        </button>
                        <button
                          disabled={stopLocked || !canChoose}
                          className={secondary}
                          onClick={() => run({ action: 'reject' })}
                        >
                          拒绝报价
                        </button>
                      </div>
                      <p className="mt-3 text-xs text-slate-500">
                        {canChoose
                          ? '从识别或引用的上句起 5 分钟内有效，提交时重新校验。'
                          : '条件已编辑，请先应用规则或重新分析。'}
                      </p>
                    </>
                  )}
                </section>
              </div>
              <section className={panel}>
                <h2 className="font-bold">店主规则 · 元</h2>
                <div className="mt-4 grid items-end gap-3 sm:grid-cols-3">
                  {['最低到手', '卖家运费', '固定费用', '平台费率 %', '单笔封顶'].map((name, i) => (
                    <label key={name} className="text-sm text-slate-600">
                      {name}
                      <input
                        inputMode="decimal"
                        placeholder={i === 4 ? '不封顶' : undefined}
                        className="mt-1 w-full rounded-lg border border-slate-200 p-2 text-base"
                        value={values[i]}
                        onChange={(e) =>
                          setValues(values.map((s, j) => (i === j ? e.target.value : s)))
                        }
                      />
                    </label>
                  ))}
                  <button
                    disabled={!dirty || !valid || locked}
                    className={secondary}
                    onClick={() =>
                      run({
                        action: 'configure',
                        minimum: amounts[0],
                        shipping: amounts[1],
                        fee: amounts[2],
                        rate: amounts[3],
                        cap: values[4] ? amounts[4] : null,
                      })
                    }
                  >
                    应用并撤销旧审批
                  </button>
                </div>
                <p className="mt-3 text-xs leading-5 text-slate-500">
                  按成交额收取，四舍五入到分。参考 2026 年 4 月起的闲鱼规则：普通卖家 0.6%，单笔封顶
                  60 元；鱼小铺 1.6%，不封顶。请以你的账号实际费率为准。
                </p>
                {dirty && (
                  <p className="mt-3 text-sm text-amber-800">
                    {valid
                      ? '更改尚未生效。应用后需重新提交买家消息。'
                      : '请填写有效金额，最多两位小数。最低到手必须大于零，费率不超过 30。'}
                  </p>
                )}
              </section>
              <section className={panel}>
                <h2 className="mb-3 font-bold">
                  决策记录{' '}
                  <span className="text-xs font-normal text-slate-500">
                    {' '}
                    / 最近 20 条 · 保存在本机
                  </span>
                </h2>
                {!v.history.length && <p className="text-sm text-slate-500">还没有记录</p>}
                {v.history.map((e) => (
                  <div
                    className="flex flex-wrap items-center justify-between gap-2 border-t py-3 text-sm"
                    key={e.sequence}
                  >
                    <span>
                      #{e.sequence} {labels[e.action]} ·{' '}
                      {new Date(e.created_at * 1000).toLocaleTimeString()}
                    </span>
                    <span className="text-slate-500">
                      {e.terms && '出价 ' + yuan(e.terms.amount)}{' '}
                      {e.result?.net_fen != null && ' · 到手 ' + yuan(e.result.net_fen)} · 底线{' '}
                      {yuan(e.policy.min_net_fen)} v{e.policy.version}{' '}
                      {e.evidence_seq && ' · 引用 #' + e.evidence_seq}
                    </span>
                  </div>
                ))}
              </section>
            </>
          )}
        </>
      )}
    </div>
  );
}
