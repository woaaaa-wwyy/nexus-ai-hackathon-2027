import type { PreviewResult } from './pricing';
export type DemoAction = 'start' | 'stop' | 'fail' | 'recover';
export interface DemoStatus {
  running: boolean;
  fault: boolean;
}
export type DealCommand =
  | { action: 'message'; text: string; message_id: string }
  | {
      action: 'configure';
      shipping: number;
      minimum: number;
      fee: number;
      rate: number;
      cap: number | null;
    }
  | {
      action:
        | 'approve'
        | 'reject'
        | 'review'
        | 'takeover'
        | 'resume'
        | 'sample100'
        | 'keyboard'
        | 'seller90';
    };
export interface DealView {
  revision: string;
  status: string;
  policy: {
    item_id: string;
    version: number;
    list_fen: number;
    min_net_fen: number;
    shipping_fen: number;
    fee_fen: number;
    rate_bp: number;
    cap_fen: number | null;
  };
  terms: { amount: number; payer: 'seller' | 'buyer' } | null;
  result: PreviewResult | null;
  history: Array<{
    sequence: number;
    policy: DealView['policy'];
    created_at: number;
    action: string;
    source: 'buyer' | 'reference' | 'seller' | 'none';
    evidence_seq: number | null;
    expires: number | null;
    message_id: string | null;
    terms: DealView['terms'];
    result: PreviewResult | null;
    reader?: 'rule' | 'model' | 'model_rejected' | 'model_unavailable' | null;
    quote?: string | null;
  }>;
  model?: string | null;
}
