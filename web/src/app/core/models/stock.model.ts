export interface StockChangeResponse {
  week?: number | null;
  month?: number | null;
  quarter?: number | null;
  year?: number | null;
}

export interface StockEarningResponse {
  eps_ttm?: number | null;
  eps_forecast?: number | null;
}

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
  latest_price?: string | null;
  latest_price_update_at?: string | null;
  created_at?: string | null;
  change?: StockChangeResponse | null;
  earning?: StockEarningResponse | null;
  sync_warning?: string | null;
}
