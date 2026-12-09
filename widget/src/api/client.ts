export interface Product {
  id: string;
  name: string;
  priceCents: number;
  currency: string;
  imageUrl: string | null;
  productUrl: string;
}

export interface ChatReply {
  conversationId: string;
  message: string;
  products: Product[];
}

export interface RetailerInfo {
  id: string;
  name: string;
  currency: string;
  greeting: string;
  /** The assistant's name, such as "Gotchu". Empty when the store hasn't named it. */
  assistantName: string;
  /** The speech bubble shown by the launcher. Empty means no nudge. */
  nudge: string;
  suggestions: string[];
  colors: { primary: string; onPrimary: string; accent: string };
}

/** Gold, used when an older server doesn't send an accent color. */
const DEFAULT_ACCENT = '#b58a3c';

export interface ApiClient {
  getRetailer(retailer: string): Promise<RetailerInfo>;
  sendMessage(input: {
    retailer: string;
    conversationId: string | null;
    message: string;
  }): Promise<ChatReply>;
}

export class ApiError extends Error {
  constructor(public readonly status: number) {
    super(`Gotchu API request failed with status ${status}`);
  }
}

interface ProductDto {
  id: string;
  name: string;
  price_cents: number;
  currency: string;
  image_url: string | null;
  product_url: string;
}

interface ChatDto {
  conversation_id: string;
  message: string;
  products: ProductDto[];
}

interface RetailerDto {
  id: string;
  name: string;
  currency: string;
  greeting: string;
  // Optional so the widget still works with a server from before these settings.
  assistant_name?: string;
  nudge?: string;
  suggestions?: string[];
  colors: { primary: string; on_primary: string; accent?: string };
}

export function createApiClient(
  baseUrl: string,
  fetchFn: typeof fetch = (...args) => fetch(...args),
): ApiClient {
  const base = baseUrl.replace(/\/+$/, '');

  async function request<T>(path: string, init?: RequestInit): Promise<T> {
    const response = await fetchFn(`${base}/api/v1${path}`, init);
    if (!response.ok) {
      throw new ApiError(response.status);
    }
    return (await response.json()) as T;
  }

  return {
    async getRetailer(retailer) {
      const dto = await request<RetailerDto>(`/retailers/${encodeURIComponent(retailer)}`);
      return {
        id: dto.id,
        name: dto.name,
        currency: dto.currency,
        greeting: dto.greeting,
        assistantName: dto.assistant_name ?? '',
        nudge: dto.nudge ?? '',
        suggestions: dto.suggestions ?? [],
        colors: {
          primary: dto.colors.primary,
          onPrimary: dto.colors.on_primary,
          accent: dto.colors.accent ?? DEFAULT_ACCENT,
        },
      };
    },

    async sendMessage({ retailer, conversationId, message }) {
      const dto = await request<ChatDto>('/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ retailer, conversation_id: conversationId, message }),
      });
      return {
        conversationId: dto.conversation_id,
        message: dto.message,
        products: dto.products.map((p) => ({
          id: p.id,
          name: p.name,
          priceCents: p.price_cents,
          currency: p.currency,
          imageUrl: p.image_url,
          productUrl: p.product_url,
        })),
      };
    },
  };
}
