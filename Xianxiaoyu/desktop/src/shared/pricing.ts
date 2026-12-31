export interface PreviewInput {
  event: {
    item_id: string;
    message_id: string;
    session_id: string;
    state: 'auto';
    quantity: 1;
    offer_fen: number;
    shipping_paid_by: 'seller' | 'buyer';
  };
  policy: {
    item_id: string;
    version: number;
    mode: 'review';
    list_fen: number;
    min_net_fen: number;
    shipping_fen: number;
    fee_fen: number;
    rate_bp: number;
    cap_fen: number | null;
  };
}
export interface PreviewResult {
  decision: 'block' | 'review' | 'skip' | 'allow_decline';
  reason: string;
  net_fen: number | null;
  counter_floor_fen: number | null;
  platform_fee_fen: number | null;
  reply_preview: string | null;
}
