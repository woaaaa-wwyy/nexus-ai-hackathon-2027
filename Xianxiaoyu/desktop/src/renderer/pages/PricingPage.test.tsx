import cases from '../../../../service/tests/fee_cases.json';
import { render, screen, fireEvent } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import * as api from '../api/pricing';
import PricingPage from './PricingPage';

it('recalculates the floor before recording a manual choice', async () => {
  render(<PricingPage offline />);
  fireEvent.click(await screen.findByText('按 ¥172 重新试算'));
  fireEvent.click(await screen.findByText('模拟批准'));
  expect(screen.getByText(/模拟批准.*到手/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('运费'), { target: { value: '15' } });
  expect(screen.queryByText('模拟批准')).toBeNull();
  expect(await screen.findByText('按 ¥175 重新试算')).toBeInTheDocument();
  fireEvent.click(screen.getByLabelText('卖家承担运费'));
  expect(await screen.findByText('模拟批准')).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('买家出价'), { target: { value: '-1' } });
  expect(screen.getByRole('alert')).toBeInTheDocument();
  expect(screen.queryByText('模拟批准')).toBeNull();
});
it('does not offer approval if the desktop API fails', async () => {
  const request = vi.spyOn(api, 'preview').mockRejectedValue(new Error());
  render(<PricingPage />);
  expect(await screen.findByText(/试算失败/)).toBeInTheDocument();
  expect(request.mock.calls[0][0].event.offer_fen).toBe(16000);
  expect(screen.queryByText('模拟批准')).toBeNull();
});
it.each(cases)('matches the backend fee calculation: $name', async (c) => {
  const result = await api.offlinePreview({
    event: {
      item_id: 'i',
      message_id: 'm',
      session_id: 's',
      state: 'auto',
      quantity: 1,
      offer_fen: c.offer,
      shipping_paid_by: c.payer as 'seller' | 'buyer',
    },
    policy: {
      item_id: 'i',
      version: 1,
      mode: 'review',
      list_fen: c.list,
      min_net_fen: c.min,
      shipping_fen: c.shipping,
      fee_fen: c.fixed,
      rate_bp: c.rate,
      cap_fen: c.cap,
    },
  });
  expect(result).toMatchObject({
    platform_fee_fen: c.fee,
    net_fen: c.net,
    counter_floor_fen: c.floor,
    decision: c.offer < c.floor ? 'block' : 'review',
  });
});
it('takes a percentage fee and keeps it when switching examples', async () => {
  render(<PricingPage offline />);
  fireEvent.change(screen.getByLabelText('平台费率 %'), { target: { value: '1.6' } });
  fireEvent.click(screen.getByText('¥172 包邮'));
  expect(await screen.findByText('¥157.25')).toBeInTheDocument();
  expect(screen.getByText('按 ¥174.80 重新试算')).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('平台费率 %'), { target: { value: '31' } });
  expect(screen.getByRole('alert')).toBeInTheDocument();
});
