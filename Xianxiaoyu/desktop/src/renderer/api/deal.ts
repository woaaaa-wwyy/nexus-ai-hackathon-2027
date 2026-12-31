import type { DealCommand, DealView, DemoAction, DemoStatus } from '../../shared/deal';
import { request } from './client';

export function controlDemo(action: DemoAction) {
  return request<DemoStatus>('/demo/control', { method: 'POST', body: { action } });
}

const path = '/api/pricing/lab';
export function readDeal() {
  return request<DealView>(path);
}
export function submitDeal(revision: string, command: DealCommand) {
  return request<DealView>(path, { method: 'POST', body: { ...command, revision } });
}
