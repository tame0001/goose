import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { StockCreateRequest, StockResponse } from '../models/stock.model';

@Injectable({
  providedIn: 'root',
})
export class StockService {
  private readonly http = inject(HttpClient);
  private readonly apiUrl = 'http://localhost:8000/api/v1/stocks';

  createStock(data: StockCreateRequest): Observable<StockResponse> {
    return this.http.post<StockResponse>(this.apiUrl, data);
  }

  getStocks(): Observable<StockResponse[]> {
    return this.http.get<StockResponse[]>(this.apiUrl);
  }
}
