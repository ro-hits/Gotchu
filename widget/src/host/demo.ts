import type { Product } from '../api/client';
import type { HostActions } from './types';

export const CART_CHANGED_EVENT = 'gotchu:cart-changed';
export const CHECKOUT_EVENT = 'gotchu:checkout';

export interface CartChangedDetail {
  count: number;
  product: Product;
}

/**
 * The demo store keeps its cart in memory and tells the page about changes
 * with DOM events. Real stores get their own file next to this one.
 */
export function createDemoHost(target: EventTarget = window): HostActions {
  const items: Product[] = [];

  return {
    async addToCart(product) {
      items.push(product);
      target.dispatchEvent(
        new CustomEvent<CartChangedDetail>(CART_CHANGED_EVENT, {
          detail: { count: items.length, product },
        }),
      );
    },
    async getCartCount() {
      return items.length;
    },
    goToCheckout() {
      target.dispatchEvent(new CustomEvent(CHECKOUT_EVENT));
    },
  };
}
