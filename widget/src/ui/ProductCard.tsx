import { useState } from 'preact/hooks';
import type { Product } from '../api/client';
import { formatPrice, safeUrl } from './format';

interface Props {
  product: Product;
  onAddToCart: ((product: Product) => Promise<void>) | null;
}

type AddState = 'idle' | 'adding' | 'added' | 'failed';

export function ProductCard({ product, onAddToCart }: Props) {
  const [state, setState] = useState<AddState>('idle');
  const image = safeUrl(product.imageUrl);
  const link = safeUrl(product.productUrl);

  async function add() {
    if (!onAddToCart) return;
    setState('adding');
    try {
      await onAddToCart(product);
      setState('added');
    } catch {
      setState('failed');
    }
  }

  return (
    <li class="card">
      <div class="card-photo">
        {image ? (
          <img src={image} alt="" loading="lazy" />
        ) : (
          <span class="placeholder" aria-hidden="true">
            ◆
          </span>
        )}
      </div>
      <div class="card-body">
        {link ? (
          <a class="card-name" href={link} target="_top">
            {product.name}
          </a>
        ) : (
          <span class="card-name">{product.name}</span>
        )}
        <span class="card-price">{formatPrice(product.priceCents, product.currency)}</span>
        {onAddToCart && (
          <button
            type="button"
            class="card-add"
            onClick={add}
            disabled={state === 'adding' || state === 'added'}
          >
            {state === 'added' ? 'Added ✓' : state === 'failed' ? 'Try again' : 'Add to cart'}
          </button>
        )}
      </div>
    </li>
  );
}
