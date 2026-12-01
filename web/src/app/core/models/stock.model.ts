export interface StockCreateRequest {
  ticker: string;
  name: string;
  yf_ticker: string;
  country: string;
  exchange?: string | null;
  currency: string;
  sector?: string | null;
  industry?: string | null;
  is_active?: boolean;
}

export interface StockResponse {
  id: number;
  ticker: string;
  name: string;
  yf_ticker: string;
  country: string;
  exchange?: string | null;
  currency: string;
  sector?: string | null;
  industry?: string | null;
  is_active: boolean;
  latest_price?: number | null;
  latest_price_update_at?: string | null;
  created_at?: string | null;
}
