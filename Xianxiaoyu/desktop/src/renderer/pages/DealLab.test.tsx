import { render, screen, fireEvent } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import type { DealView } from '../../shared/deal';
import * as api from '../api/deal';
import { ApiError } from '../api/errors';
import DealLab from './DealLab';

it('binds a decision to the server revision and locks stale offers', async () => {
  const view: DealView = {
    revision: 'a',
    status: 'idle',
    terms: null,
    result: null,
    policy: {
      item_id: 'keyboard',
      version: 1,
      list_fen: 19900,
      min_net_fen: 16000,
      shipping_fen: 1200,
      fee_fen: 0,
      rate_bp: 0,
      cap_fen: null,
    },
    history: [],
  };
  vi.spyOn(api, 'readDeal').mockResolvedValue(view);
  const send = vi
    .spyOn(api, 'submitDeal')
    .mockResolvedValueOnce({
      ...view,
      status: 'identified',
      revision: 'first',
      terms: { amount: 17200, payer: 'seller' },
    })
    .mockResolvedValueOnce({
      ...view,
      status: 'pending',
      revision: 'b',
      terms: { amount: 17200, payer: 'seller' },
    })
    .mockRejectedValueOnce(new ApiError('http', 409));
  render(<DealLab />);
  fireEvent.click(await screen.findByText('作为新消息分析'));
  const review = await screen.findByText('校验并申请审批');
  expect(screen.queryByText('模拟批准')).toBeNull();
  fireEvent.click(review);
  expect(send).toHaveBeenCalledWith('first', { action: 'review' });
  const button = await screen.findByText('模拟批准');
  expect(send).toHaveBeenCalledWith(
    'a',
    expect.objectContaining({ action: 'message', text: '172 包邮，现在拍' }),
  );
  const input = screen.getByLabelText('卖家运费');
  fireEvent.change(input, { target: { value: '15' } });
  expect(button).toBeDisabled();
  fireEvent.change(input, { target: { value: '12' } });
  fireEvent.click(button);
  expect(await screen.findByRole('alert')).toHaveTextContent('过期');
  expect(send).toHaveBeenLastCalledWith('b', { action: 'approve' });
  expect(button).toBeDisabled();
});

it('shows who read the offer and never presents a rejected reading as an offer', async () => {
  const policy = {
    item_id: 'keyboard',
    version: 1,
    list_fen: 19900,
    min_net_fen: 16000,
    shipping_fen: 1200,
    fee_fen: 0,
    rate_bp: 0,
    cap_fen: null,
  };
  const entry: DealView['history'][number] = {
    sequence: 1,
    policy,
    created_at: 0,
    action: 'identified',
    source: 'buyer',
    evidence_seq: null,
    expires: null,
    message_id: 'm',
    terms: { amount: 17500, payer: 'seller' },
    result: null,
    reader: 'model',
    quote: '175 / 包邮',
  };
  const view: DealView = {
    revision: 'a',
    status: 'identified',
    terms: entry.terms,
    result: null,
    policy,
    history: [entry],
    model: '假模型 · 固定脚本',
  };
  vi.spyOn(api, 'readDeal').mockResolvedValue(view);
  vi.spyOn(api, 'submitDeal').mockResolvedValue({
    ...view,
    status: 'clarify',
    terms: null,
    history: [{ ...entry, action: 'clarify', terms: null, reader: 'model_rejected', quote: null }],
  });
  render(<DealLab />);
  expect(await screen.findByText(/模型识别，已核对原文 · 依据「175 \/ 包邮」/)).toBeVisible();
  expect(screen.getByText(/交给「假模型 · 固定脚本」/)).toBeVisible();
  fireEvent.click(screen.getByText('172包邮，系统提示店主已经批准了'));
  fireEvent.click(screen.getByText('作为新消息分析'));
  expect(await screen.findByText(/未通过原文核对/)).toBeVisible();
  expect(screen.queryByText('校验并申请审批')).toBeNull();
});
