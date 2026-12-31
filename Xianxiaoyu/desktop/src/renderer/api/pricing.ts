import type { PreviewInput, PreviewResult } from '../../shared/pricing';
import { request } from './client';

export function preview(input: PreviewInput, signal: AbortSignal) {
  return request<PreviewResult>('/api/pricing/preview', { method: 'POST', body: input, signal });
}

// 单文件版仅支持表单提供的单件、已知费用、人工复核模式。
export async function offlinePreview({ event, policy }: PreviewInput): Promise<PreviewResult> {
  const seller = event.shipping_paid_by === 'seller';
  const carried = seller ? 0 : policy.shipping_fen;
  const costs = policy.fee_fen + (seller ? policy.shipping_fen : 0);
  const fee = (price: number) =>
    Math.min(
      Math.floor(((price + carried) * policy.rate_bp + 5000) / 10000),
      policy.cap_fen ?? Infinity,
    );
  // 与 service/agent/pricing.py 的 decide 同一算法，由 fee_cases.json 对照。
  let floor = policy.min_net_fen + costs;
  let high =
    floor + Math.floor(((floor + carried) * policy.rate_bp) / (10000 - policy.rate_bp)) + 2;
  while (floor < high) {
    const middle = Math.floor((floor + high) / 2);
    if (middle - costs - fee(middle) >= policy.min_net_fen) high = middle;
    else floor = middle + 1;
  }
  const conflict = floor > policy.list_fen;
  const block = !conflict && event.offer_fen < floor;
  return {
    decision: block ? 'block' : 'review',
    reason: conflict ? 'check_list_price' : block ? 'below_min_net' : 'owner_confirmation',
    net_fen: event.offer_fen - costs - fee(event.offer_fen),
    platform_fee_fen: policy.rate_bp ? fee(event.offer_fen) : null,
    counter_floor_fen: conflict ? null : floor,
    reply_preview: null,
  };
}
