import type { Product } from '../api/client';

/**
 * Actions that run on the store's own page. The cart belongs to the shopper's
 * browser session, so the widget does these, never the server.
 */
export interface HostActions {
  addToCart(product: Product): Promise<void>;
  getCartCount(): Promise<number>;
  goToCheckout(): void;
}
