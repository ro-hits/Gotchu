import { describe, expect, it, vi } from 'vitest';
import type { Product } from '../api/client';
import { CART_CHANGED_EVENT, CHECKOUT_EVENT, createDemoHost, type CartChangedDetail } from './demo';
import { getHost } from './index';

const ring: Product = {
  id: 'ring-001',
  name: 'Band',
  priceCents: 4900,
  currency: 'USD',
  imageUrl: null,
  productUrl: '#',
};

describe('demo host', () => {
  it('adds to the cart and tells the page', async () => {
    const target = new EventTarget();
    const counts: number[] = [];
    target.addEventListener(CART_CHANGED_EVENT, (e) => {
      counts.push((e as CustomEvent<CartChangedDetail>).detail.count);
    });
    const host = createDemoHost(target);

    await host.addToCart(ring);
    await host.addToCart(ring);

    expect(counts).toEqual([1, 2]);
    expect(await host.getCartCount()).toBe(2);
  });

  it('signals checkout', () => {
    const target = new EventTarget();
    const listener = vi.fn();
    target.addEventListener(CHECKOUT_EVENT, listener);

    createDemoHost(target).goToCheckout();

    expect(listener).toHaveBeenCalledOnce();
  });

  it('has no host for stores we have not built yet', () => {
    expect(getHost('demo')).not.toBeNull();
    expect(getHost('someone-else')).toBeNull();
    expect(getHost('toString')).toBeNull();
  });
});
