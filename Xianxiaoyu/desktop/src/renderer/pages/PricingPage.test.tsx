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

it('实际商品只带入可识别的标价，使用真实商品 ID 做本地试算', async () => {
  const request = vi.spyOn(api, 'preview').mockImplementation(api.offlinePreview);
  try {
    render(<PricingPage product={{ item_id: 'box', title: '木盒', price: '¥29.90 元' }} />);
    expect(screen.getByLabelText('商品标价')).toHaveValue('29.90');
    expect(screen.queryByText(/机械键盘/)).toBeNull();
    for (const [label, value] of [
      ['最低到手', '20'],
      ['买家出价', '25'],
      ['运费', '2'],
      ['固定费用', '0'],
      ['平台费率 %', '0'],
    ]) {
      fireEvent.change(screen.getByLabelText(label), { target: { value } });
    }
    expect(request).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText('运费承担方'), { target: { value: 'seller' } });
    expect(await screen.findByText('¥23')).toBeInTheDocument();
    expect(request.mock.calls[0][0]).toMatchObject({
      event: { item_id: 'box', offer_fen: 2500 },
      policy: { item_id: 'box', list_fen: 2990 },
    });
    expect(screen.queryByText('模拟批准')).toBeNull();
    fireEvent.click(screen.getByText('重置报价'));
    expect(screen.getByLabelText('买家出价')).toHaveValue('');
    expect(screen.getByLabelText('商品标价')).toHaveValue('29.90');
  } finally {
    request.mockRestore();
  }
});
it('不猜测区间价或多规格标价', () => {
  render(<PricingPage product={{ item_id: 'box', title: '木盒', price: '20-30' }} />);
  expect(screen.getByLabelText('商品标价')).toHaveValue('');
});
