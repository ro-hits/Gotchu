import { createDemoHost } from './demo';
import type { HostActions } from './types';

export type { HostActions } from './types';

const hosts: Record<string, () => HostActions> = {
  demo: () => createDemoHost(),
};

/** Store actions for a retailer, or null if we can't act on that store's page yet. */
export function getHost(retailer: string): HostActions | null {
  return Object.hasOwn(hosts, retailer) ? hosts[retailer]() : null;
}
