import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { StockCreateRequest, StockResponse } from '../models/stock.model';
import { API_BASE_URL } from '../tokens/api-base-url.token';

@Injectable({
  providedIn: 'root',
})
export class StockService {
  private readonly http = inject(HttpClient);
  private readonly apiBaseUrl = inject(API_BASE_URL);
  private readonly apiUrl = `${this.apiBaseUrl}/stocks`;

  createStock(data: StockCreateRequest): Observable<StockResponse> {
    return this.http.post<StockResponse>(this.apiUrl, data);
  }

  getStocks(): Observable<StockResponse[]> {
    return this.http.get<StockResponse[]>(this.apiUrl);
  }
}
