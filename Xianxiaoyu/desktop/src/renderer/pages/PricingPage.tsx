import { useEffect, useState } from 'react';
import type { ItemKnowledgeDetail } from '../../shared/api';
import type { PreviewInput, PreviewResult } from '../../shared/pricing';
import { preview, offlinePreview } from '../api/pricing';

const initial = {
  offer: '160',
  list: '199',
  min: '160',
  shipping: '12',
  fee: '0',
  rate: '0',
  cap: '',
  seller: true,
};
const labels = {
  offer: '买家出价',
  list: '商品标价',
  min: '最低到手',
  shipping: '运费',
  fee: '固定费用',
  rate: '平台费率 %',
  cap: '单笔封顶，留空不封顶',
};
const money = (v: number) => '¥' + (v / 100).toFixed(2).replace(/\.00$/, '');
type Product = Pick<ItemKnowledgeDetail, 'item_id' | 'title' | 'price'>;
type Form = Omit<typeof initial, 'seller'> & { seller: boolean | null };

function fromProduct(product?: Product): Form {
  if (!product) return initial;
  const price = product.price.trim().match(/^[¥￥]?\s*(\d{1,7}(?:\.\d{1,2})?)\s*元?$/)?.[1];
  return {
    list: price && Number(price) > 0 ? price : '',
    offer: '',
    min: '',
    shipping: '',
    fee: '',
    rate: '',
    cap: '',
    seller: null,
  };
}

function parse(form: Form, itemId = 'keyboard'): PreviewInput | null {
  if (form.seller === null) return null;
  const values = [
    form.offer,
    form.list,
    form.min,
    form.shipping,
    form.fee,
    form.rate,
    form.cap || '0',
  ];
  if (values.some((v) => !/^\d{1,7}(?:\.\d{1,2})?$/.test(v))) return null;
  const [offer, list, min, shipping, fee, rate, cap] = values.map((v) =>
    Math.round(Number(v) * 100),
  );
  if (!offer || !list || !min || rate > 3000 || (form.cap && !cap)) return null;
  return {
    event: {
      item_id: itemId,
      session_id: 'preview',
      message_id: 'sample',
      quantity: 1,
      state: 'auto',
      offer_fen: offer,
      shipping_paid_by: form.seller ? 'seller' : 'buyer',
    },
    policy: {
      item_id: itemId,
      version: 1,
      mode: 'review',
      list_fen: list,
      min_net_fen: min,
      shipping_fen: shipping,
      fee_fen: fee,
      rate_bp: rate,
      cap_fen: cap || null,
    },
  };
}

function Keyboard() {
  return (
    <svg aria-hidden="true" viewBox="0 0 300 145" className="hidden w-56 shrink-0 sm:block">
      <g transform="rotate(-9 150 75) skewX(5)">
        <rect x="14" y="29" width="260" height="100" rx="12" fill="#719b94" />
        <rect x="14" y="22" width="260" height="100" rx="12" fill="#d4ebe3" />
        {Array.from({ length: 5 }, (_, y) =>
          Array.from({ length: 14 }, (_, x) =>
            y === 4 && x > 3 && x < 10 ? null : (
              <g key={x} transform={'translate(' + (23 + x * 17.5) + ' ' + (30 + y * 17) + ')'}>
                <rect
                  y="2"
                  width={y === 4 && x === 3 ? 138 : 15}
                  height="14"
                  rx="3"
                  fill="#7ea39d"
                />
                <rect
                  width={y === 4 && x === 3 ? 138 : 15}
                  height="14"
                  rx="3"
                  fill={
                    (!x && !y) || (x === 13 && y === 2)
                      ? '#ffb941'
                      : y === 0 || x === 0 || x === 13
                        ? '#61b4a4'
                        : '#fffdf3'
                  }
                />
              </g>
            ),
          ),
        )}
      </g>
    </svg>
  );
}

export default function PricingPage({
  offline = false,
  product,
}: {
  offline?: boolean;
  product?: Product;
}) {
  const [form, set] = useState<Form>(() => fromProduct(product));
  const [log, record] = useState<string[]>([]);
  const [attempt, retry] = useState(0);
  const [output, show] = useState<{ form: Form; result: PreviewResult | null }>();
  useEffect(() => {
    const input = parse(form, product?.item_id);
    if (!input) return;
    const controller = new AbortController();
    const timer = setTimeout(
      () => {
        const run = offline ? offlinePreview : preview;
        run(input, controller.signal)
          .then((result) => {
            if (!controller.signal.aborted) show({ form, result });
          })
          .catch(() => {
            if (!controller.signal.aborted) show({ form, result: null });
          });
      },
      offline ? 0 : 180,
    );
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [form, offline, attempt, product?.item_id]);
  const input = parse(form, product?.item_id);
  const result = output?.form === form ? output.result : undefined;
  const floor = result?.counter_floor_fen;
  const ready = result?.reason === 'owner_confirmation' && result.decision === 'review';
  const blocked = result?.decision === 'block';
  const row = 'flex items-center justify-between gap-3 py-2';
  const action =
    'rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold hover:bg-slate-50';
  function save(choice: string) {
    if (!input || !result || result.net_fen === null) return;
    record((old) =>
      [
        choice +
          '  ·  出价 ' +
          money(input.event.offer_fen) +
          '  /  到手 ' +
          money(result.net_fen!) +
          '  /  底线 ' +
          money(input.policy.min_net_fen),
        ...old,
      ].slice(0, 10),
    );
  }
  return (
    <div className="mx-auto max-w-5xl space-y-5 pb-8 text-slate-800">
      <header className="flex flex-wrap items-center justify-between gap-3">
        {product ? (
          <h3 className="font-semibold">单件议价试算</h3>
        ) : (
          <h1 className="text-2xl font-bold tracking-tight">议价工作台</h1>
        )}
        <div className="flex items-center gap-3 text-xs text-slate-500">
          仅模拟
          <button className={action} onClick={() => set({ ...fromProduct(product) })}>
            重置报价
          </button>
        </div>
      </header>
      <section className="flex items-center justify-between rounded-3xl bg-teal-950 px-7 py-5 text-white">
        <div className="space-y-3">
          <span className="text-xs font-medium tracking-widest text-teal-200">
            {product ? `商品 ${product.item_id}` : '闲小鱼 / 模拟商品 01'}
          </span>
          <h2 className="text-xl font-semibold sm:text-2xl">
            {product ? product.title || '未提供标题' : '无线机械键盘 · 青轴'}
          </h2>
          <p className="text-sm text-teal-100">
            标价{' '}
            {/^[0-9]{1,7}(?:\.\d{1,2})?$/.test(form.list)
              ? money(Math.round(Number(form.list) * 100))
              : '未提供'}{' '}
            · 单件 · {product ? '只读试算' : '店主确认'}
          </p>
        </div>
        {!product && <Keyboard />}
      </section>
      <div className={product ? 'grid gap-4' : 'grid gap-5 md:grid-cols-2'}>
        <section className="space-y-5 rounded-3xl border border-slate-200 bg-white p-6 shadow-card">
          <h2 className="font-bold">
            交易条件 <span className="text-xs font-normal text-slate-500"> / 元</span>
          </h2>
          {!product && (
            <div className="flex flex-wrap gap-2">
              {['160', '172', '185'].map((v) => (
                <button
                  key={v}
                  className="rounded-full bg-teal-50 px-4 py-2 text-sm font-medium text-teal-800 hover:bg-teal-100"
                  onClick={() => set({ ...initial, rate: form.rate, cap: form.cap, offer: v })}
                >
                  ¥{v} 包邮
                </button>
              ))}
            </div>
          )}
          <div className="grid grid-cols-2 gap-4">
            {(Object.keys(labels) as (keyof typeof labels)[]).map((k) => (
              <label
                key={k}
                className={'block text-sm text-slate-600 ' + (k === 'offer' ? 'col-span-2' : '')}
              >
                {labels[k]}
                <input
                  inputMode="decimal"
                  maxLength={10}
                  disabled={!product && k === 'shipping' && !form.seller && !Number(form.rate)}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-lg font-semibold tabular-nums text-slate-900 focus:bg-white disabled:opacity-40"
                  value={form[k]}
                  onChange={(e) => set({ ...form, [k]: e.target.value })}
                />
              </label>
            ))}
          </div>
          {product ? (
            <label className="flex items-center gap-3 text-sm">
              运费承担方
              <select
                className="input"
                value={form.seller === null ? '' : form.seller ? 'seller' : 'buyer'}
                onChange={(e) =>
                  set({ ...form, seller: e.target.value ? e.target.value === 'seller' : null })
                }
              >
                <option value="">请选择</option>
                <option value="seller">卖家</option>
                <option value="buyer">买家</option>
              </select>
            </label>
          ) : (
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={form.seller === true}
                onChange={(e) =>
                  set({ ...form, seller: e.target.checked, shipping: form.shipping || '0' })
                }
              />
              卖家承担运费
            </label>
          )}
          <p className="text-xs leading-5 text-slate-500">
            {product
              ? '请核对标价并填写实际费用，免费项目填 0。试算不会发送消息、修改价格或写入台账。'
              : '点上方报价会恢复示例费用，平台费率保留。'}
            平台服务费按成交额计算，买家付运费时运费也算进去。
          </p>
        </section>
        <section
          aria-live="polite"
          className="rounded-3xl border border-slate-200 bg-white p-6 shadow-card"
        >
          {product &&
          (form.seller === null ||
            [form.list, form.offer, form.min, form.fee, form.shipping, form.rate].includes('')) ? (
            <p className="text-sm text-slate-600">
              填完标价、报价、最低到手和费用，选择运费承担方后自动试算。
            </p>
          ) : !input ? (
            <p role="alert">
              请填写有效金额，最多两位小数。出价、标价和底线需大于零，费率不超过 30。
            </p>
          ) : result === undefined ? (
            <p>正在核算…</p>
          ) : result === null ? (
            <button
              className={action}
              onClick={() => {
                show(undefined);
                retry(attempt + 1);
              }}
            >
              试算失败，点击重试
            </button>
          ) : (
            <>
              <div className={row}>
                <h2 className="font-bold">预计到手</h2>
                <span
                  className={
                    'rounded-full px-3 py-1 text-sm font-medium ' +
                    (ready ? 'bg-teal-50 text-teal-800' : 'bg-amber-100 text-amber-900')
                  }
                >
                  {ready
                    ? product
                      ? '达到底线'
                      : '等待店主确认'
                    : blocked
                      ? '低于底线'
                      : '请核对条件'}
                </span>
              </div>
              <strong className="block py-3 text-5xl tracking-tight">
                {result.net_fen === null ? '—' : money(result.net_fen)}
              </strong>
              <div className="my-3 divide-y divide-dashed text-sm tabular-nums text-slate-600">
                <p className={row}>
                  买家出价 <b>{money(input.event.offer_fen)}</b>
                </p>
                <p className={row}>
                  卖家运费及固定费用{' '}
                  <b>
                    − {money((form.seller ? input.policy.shipping_fen : 0) + input.policy.fee_fen)}
                  </b>
                </p>
                {result.platform_fee_fen !== null && (
                  <p className={row}>
                    平台服务费 <b>− {money(result.platform_fee_fen)}</b>
                  </p>
                )}
                <p className={row}>
                  最低可接受报价 <b>{floor ? money(floor) : '待核实'}</b>
                </p>
              </div>
              <div className="rounded-xl bg-slate-50 p-4 text-sm leading-6">
                {floor
                  ? blocked
                    ? '报价还差 ' +
                      money(floor - input.event.offer_fen) +
                      '，建议拒绝原价或重新报价。'
                    : '到手已达到底线，可由店主决定是否接受。'
                  : '费用与标价可能冲突，请核对后再决定。'}
              </div>
              <div className="mt-5 flex flex-wrap gap-2">
                {blocked && floor && (
                  <button
                    className="rounded-xl bg-teal-800 px-4 py-3 text-sm font-semibold text-white hover:bg-teal-900"
                    onClick={() => set({ ...form, offer: String(floor / 100) })}
                  >
                    按 {money(floor)} 重新试算
                  </button>
                )}
                {!product && ready && (
                  <button
                    className="rounded-xl bg-teal-800 px-4 py-3 text-sm font-semibold text-white hover:bg-teal-900"
                    onClick={() => save('模拟批准')}
                  >
                    模拟批准
                  </button>
                )}
                {!product && (
                  <button className={action} onClick={() => save('拒绝报价')}>
                    模拟拒绝
                  </button>
                )}
              </div>
              <p className="mt-4 text-xs text-slate-500">
                仅供店主查看。不会发送消息或修改平台价格。
              </p>
            </>
          )}
        </section>
      </div>
      {!product && (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 text-sm">
          <div className={row}>
            <h2 className="font-bold">本次模拟记录</h2>
            <button
              disabled={!log.length}
              className="text-teal-800 disabled:text-slate-400"
              onClick={() => record([])}
            >
              清空记录
            </button>
          </div>
          {log.length ? (
            log.map((line, i) => (
              <p key={i} className="border-t py-3">
                {line}
              </p>
            ))
          ) : (
            <p className="text-slate-500">批准或拒绝后在此显示，离开页面后清空。</p>
          )}
        </section>
      )}
    </div>
  );
}
