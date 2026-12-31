import { render, fireEvent, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import * as api from '../api/deal';
import OfflineWorkbench from './OfflineWorkbench';
it('stops after failed startup and offers a retry without rendering active controls', async () => {
  const control = vi.spyOn(api, 'controlDemo').mockResolvedValue({ running: true, fault: false });
  vi.spyOn(api, 'readDeal').mockRejectedValue(new Error('unavailable'));
  render(<OfflineWorkbench />);
  fireEvent.click(screen.getByText('启动离线演示'));
  expect(await screen.findByRole('alert')).toHaveTextContent('无法启动本地服务');
  expect(control).toHaveBeenLastCalledWith('stop');
  expect(screen.getByText('启动离线演示')).toBeEnabled();
  expect(screen.queryByText('模拟批准')).toBeNull();
});
