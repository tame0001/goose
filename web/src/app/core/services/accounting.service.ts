import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import { API_BASE_URL } from '../tokens/api-base-url.token';
import {
  AccountCreateRequest,
  AccountInterestRateCreateRequest,
  AccountInterestRateResponse,
  AccountResponse,
  AccountType,
  AccountUpdateRequest,
  BudgetStatusResponse,
  CashFlowForecastResponse,
  CategoryCreateRequest,
  CategoryResponse,
  CategorySummaryResponse,
  CategoryType,
  CategoryUpdateRequest,
  CreditCardBillProjection,
  CreditCardProfileResponse,
  CreditCardProfileUpsertRequest,
  Currency,
  LiquidCashTrendResponse,
  LiquiditySummaryResponse,
  MonthlyBreakdownResponse,
  PacingResponse,
  RecurringCreateRequest,
  RecurringPostNowRequest,
  RecurringResponse,
  RecurringSyncSummary,
  RecurringUpdateRequest,
  TransactionCreateRequest,
  TransactionListFilters,
  TransactionResponse,
  TransactionType,
  TransactionUpdateRequest,
  UpcomingOccurrence,
} from '../models/accounting.model';

@Injectable({
  providedIn: 'root',
})
export class AccountingService {
  private readonly http = inject(HttpClient);
  private readonly apiBaseUrl = inject(API_BASE_URL);
  private readonly baseUrl = `${this.apiBaseUrl}/accounting`;

  // --- Accounts ---
  getAccounts(options?: {
    includeInactive?: boolean;
    accountType?: AccountType;
    currency?: Currency;
  }): Observable<AccountResponse[]> {
    let params = new HttpParams();
    if (options?.includeInactive) {
      params = params.set('include_inactive', 'true');
    }
    if (options?.accountType) {
      params = params.set('account_type', options.accountType);
    }
    if (options?.currency) {
      params = params.set('currency', options.currency);
    }
    return this.http.get<AccountResponse[]>(`${this.baseUrl}/accounts`, { params });
  }

  getAccount(accountId: number): Observable<AccountResponse> {
    return this.http.get<AccountResponse>(`${this.baseUrl}/accounts/${accountId}`);
  }

  createAccount(payload: AccountCreateRequest): Observable<AccountResponse> {
    return this.http.post<AccountResponse>(`${this.baseUrl}/accounts`, payload);
  }

  updateAccount(accountId: number, payload: AccountUpdateRequest): Observable<AccountResponse> {
    return this.http.patch<AccountResponse>(`${this.baseUrl}/accounts/${accountId}`, payload);
  }

  deactivateAccount(accountId: number): Observable<AccountResponse> {
    return this.http.delete<AccountResponse>(`${this.baseUrl}/accounts/${accountId}`);
  }

  upsertCreditCardProfile(
    accountId: number,
    payload: CreditCardProfileUpsertRequest,
  ): Observable<CreditCardProfileResponse> {
    return this.http.put<CreditCardProfileResponse>(
      `${this.baseUrl}/accounts/${accountId}/credit-card-profile`,
      payload,
    );
  }

  getAccountInterestRates(accountId: number): Observable<AccountInterestRateResponse[]> {
    return this.http.get<AccountInterestRateResponse[]>(
      `${this.baseUrl}/accounts/${accountId}/interest-rates`,
    );
  }

  upsertAccountInterestRate(
    accountId: number,
    payload: AccountInterestRateCreateRequest,
  ): Observable<AccountInterestRateResponse> {
    return this.http.post<AccountInterestRateResponse>(
      `${this.baseUrl}/accounts/${accountId}/interest-rates`,
      payload,
    );
  }

  deleteAccountInterestRate(accountId: number, rateId: number): Observable<void> {
    return this.http.delete<void>(`${this.baseUrl}/accounts/${accountId}/interest-rates/${rateId}`);
  }

  // --- Categories ---
  getCategories(options?: {
    flat?: boolean;
    categoryType?: CategoryType;
  }): Observable<CategoryResponse[]> {
    let params = new HttpParams();
    if (options?.flat) {
      params = params.set('flat', 'true');
    }
    if (options?.categoryType) {
      params = params.set('category_type', options.categoryType);
    }
    return this.http.get<CategoryResponse[]>(`${this.baseUrl}/categories`, { params });
  }

  createCategory(payload: CategoryCreateRequest): Observable<CategoryResponse> {
    return this.http.post<CategoryResponse>(`${this.baseUrl}/categories`, payload);
  }

  updateCategory(categoryId: number, payload: CategoryUpdateRequest): Observable<CategoryResponse> {
    return this.http.patch<CategoryResponse>(`${this.baseUrl}/categories/${categoryId}`, payload);
  }

  deleteCategory(categoryId: number): Observable<void> {
    return this.http.delete<void>(`${this.baseUrl}/categories/${categoryId}`);
  }

  seedDefaultCategories(): Observable<CategoryResponse[]> {
    return this.http.post<CategoryResponse[]>(`${this.baseUrl}/categories/seed-defaults`, {});
  }

  // --- Transactions ---
  getTransactions(filters?: TransactionListFilters): Observable<TransactionResponse[]> {
    let params = new HttpParams();
    if (filters?.account_id !== undefined) {
      params = params.set('account_id', String(filters.account_id));
    }
    if (filters?.category_id !== undefined) {
      params = params.set('category_id', String(filters.category_id));
    }
    if (filters?.start_date) {
      params = params.set('start_date', filters.start_date);
    }
    if (filters?.end_date) {
      params = params.set('end_date', filters.end_date);
    }
    if (filters?.transaction_type) {
      params = params.set('transaction_type', filters.transaction_type);
    }
    if (filters?.status) {
      params = params.set('status', filters.status);
    }
    if (filters?.search?.trim()) {
      params = params.set('search', filters.search.trim());
    }
    if (filters?.limit !== undefined) {
      params = params.set('limit', String(filters.limit));
    }
    if (filters?.offset !== undefined) {
      params = params.set('offset', String(filters.offset));
    }
    return this.http.get<TransactionResponse[]>(`${this.baseUrl}/transactions`, { params });
  }

  getTransaction(transactionId: string): Observable<TransactionResponse> {
    return this.http.get<TransactionResponse>(`${this.baseUrl}/transactions/${transactionId}`);
  }

  createTransaction(payload: TransactionCreateRequest): Observable<TransactionResponse> {
    return this.http.post<TransactionResponse>(`${this.baseUrl}/transactions`, payload);
  }

  updateTransaction(
    transactionId: string,
    payload: TransactionUpdateRequest,
  ): Observable<TransactionResponse> {
    return this.http.patch<TransactionResponse>(
      `${this.baseUrl}/transactions/${transactionId}`,
      payload,
    );
  }

  deleteTransaction(transactionId: string): Observable<void> {
    return this.http.delete<void>(`${this.baseUrl}/transactions/${transactionId}`);
  }

  // --- Analytics ---
  getCategorySummary(options?: {
    startDate?: string;
    endDate?: string;
    currency?: Currency;
    transactionType?: TransactionType;
    rollupToParent?: boolean;
    includePending?: boolean;
  }): Observable<CategorySummaryResponse[]> {
    let params = new HttpParams();
    if (options?.startDate) {
      params = params.set('start_date', options.startDate);
    }
    if (options?.endDate) {
      params = params.set('end_date', options.endDate);
    }
    if (options?.currency) {
      params = params.set('currency', options.currency);
    }
    if (options?.transactionType) {
      params = params.set('transaction_type', options.transactionType);
    }
    if (options?.rollupToParent) {
      params = params.set('rollup_to_parent', 'true');
    }
    if (options?.includePending === false) {
      params = params.set('include_pending', 'false');
    }
    return this.http.get<CategorySummaryResponse[]>(`${this.baseUrl}/analytics/category-summary`, {
      params,
    });
  }

  getMonthlyBreakdown(options?: {
    startDate?: string;
    endDate?: string;
    currency?: Currency;
    includePending?: boolean;
  }): Observable<MonthlyBreakdownResponse[]> {
    let params = new HttpParams();
    if (options?.startDate) {
      params = params.set('start_date', options.startDate);
    }
    if (options?.endDate) {
      params = params.set('end_date', options.endDate);
    }
    if (options?.currency) {
      params = params.set('currency', options.currency);
    }
    if (options?.includePending === false) {
      params = params.set('include_pending', 'false');
    }
    return this.http.get<MonthlyBreakdownResponse[]>(
      `${this.baseUrl}/analytics/monthly-breakdown`,
      { params },
    );
  }

  getBudgetStatus(options?: {
    month?: string;
    currency?: Currency;
    includePending?: boolean;
  }): Observable<BudgetStatusResponse> {
    let params = new HttpParams();
    if (options?.month) {
      params = params.set('month', options.month);
    }
    if (options?.currency) {
      params = params.set('currency', options.currency);
    }
    if (options?.includePending === false) {
      params = params.set('include_pending', 'false');
    }
    return this.http.get<BudgetStatusResponse>(`${this.baseUrl}/analytics/budget-status`, {
      params,
    });
  }

  getSpendPacing(options?: {
    asOfDate?: string;
    currency?: Currency;
    includePending?: boolean;
  }): Observable<PacingResponse[]> {
    let params = new HttpParams();
    if (options?.asOfDate) {
      params = params.set('as_of_date', options.asOfDate);
    }
    if (options?.currency) {
      params = params.set('currency', options.currency);
    }
    if (options?.includePending === false) {
      params = params.set('include_pending', 'false');
    }
    return this.http.get<PacingResponse[]>(`${this.baseUrl}/analytics/pacing`, { params });
  }

  // --- Recurring & Subscriptions ---
  getRecurringRules(options?: {
    includeInactive?: boolean;
    subscriptionsOnly?: boolean;
    currency?: Currency;
  }): Observable<RecurringResponse[]> {
    let params = new HttpParams();
    if (options?.includeInactive) {
      params = params.set('include_inactive', 'true');
    }
    if (options?.subscriptionsOnly) {
      params = params.set('subscriptions_only', 'true');
    }
    if (options?.currency) {
      params = params.set('currency', options.currency);
    }
    return this.http.get<RecurringResponse[]>(`${this.baseUrl}/recurring`, { params });
  }

  createRecurringRule(payload: RecurringCreateRequest): Observable<RecurringResponse> {
    return this.http.post<RecurringResponse>(`${this.baseUrl}/recurring`, payload);
  }

  updateRecurringRule(
    ruleId: number,
    payload: RecurringUpdateRequest,
  ): Observable<RecurringResponse> {
    return this.http.patch<RecurringResponse>(`${this.baseUrl}/recurring/${ruleId}`, payload);
  }

  deactivateRecurringRule(ruleId: number): Observable<RecurringResponse> {
    return this.http.delete<RecurringResponse>(`${this.baseUrl}/recurring/${ruleId}`);
  }

  postRecurringNow(
    ruleId: number,
    payload: RecurringPostNowRequest = {},
  ): Observable<TransactionResponse> {
    return this.http.post<TransactionResponse>(
      `${this.baseUrl}/recurring/${ruleId}/post-now`,
      payload,
    );
  }

  syncDueRecurring(asOfDate?: string): Observable<RecurringSyncSummary> {
    let params = new HttpParams();
    if (asOfDate) {
      params = params.set('as_of_date', asOfDate);
    }
    return this.http.post<RecurringSyncSummary>(
      `${this.baseUrl}/recurring/sync-due`,
      {},
      {
        params,
      },
    );
  }

  getUpcomingRecurring(options?: {
    days?: number;
    asOfDate?: string;
    currency?: Currency;
    subscriptionsOnly?: boolean;
  }): Observable<UpcomingOccurrence[]> {
    let params = new HttpParams();
    if (options?.days !== undefined) {
      params = params.set('days', String(options.days));
    }
    if (options?.asOfDate) {
      params = params.set('as_of_date', options.asOfDate);
    }
    if (options?.currency) {
      params = params.set('currency', options.currency);
    }
    if (options?.subscriptionsOnly) {
      params = params.set('subscriptions_only', 'true');
    }
    return this.http.get<UpcomingOccurrence[]>(`${this.baseUrl}/recurring/upcoming`, { params });
  }

  // --- Projections ---
  getCreditCardBills(options?: {
    asOfDate?: string;
    currency?: Currency;
  }): Observable<CreditCardBillProjection[]> {
    let params = new HttpParams();
    if (options?.asOfDate) {
      params = params.set('as_of_date', options.asOfDate);
    }
    if (options?.currency) {
      params = params.set('currency', options.currency);
    }
    return this.http.get<CreditCardBillProjection[]>(
      `${this.baseUrl}/projections/credit-card-bills`,
      { params },
    );
  }

  getCashFlowForecast(options: {
    accountId: number;
    days?: number;
    asOfDate?: string;
  }): Observable<CashFlowForecastResponse> {
    let params = new HttpParams().set('account_id', String(options.accountId));
    if (options.days !== undefined) {
      params = params.set('days', String(options.days));
    }
    if (options.asOfDate) {
      params = params.set('as_of_date', options.asOfDate);
    }
    return this.http.get<CashFlowForecastResponse>(`${this.baseUrl}/projections/cash-flow`, {
      params,
    });
  }

  getLiquiditySummary(options?: {
    asOfDate?: string;
    currency?: Currency;
  }): Observable<LiquiditySummaryResponse> {
    let params = new HttpParams();
    if (options?.asOfDate) {
      params = params.set('as_of_date', options.asOfDate);
    }
    if (options?.currency) {
      params = params.set('currency', options.currency);
    }
    return this.http.get<LiquiditySummaryResponse>(
      `${this.baseUrl}/projections/liquidity-summary`,
      { params },
    );
  }

  getLiquidCashTrend(options: {
    currency: Currency;
    pastDays?: number;
    futureDays?: number;
    asOfDate?: string;
  }): Observable<LiquidCashTrendResponse> {
    let params = new HttpParams().set('currency', options.currency);
    if (options.pastDays !== undefined) {
      params = params.set('past_days', String(options.pastDays));
    }
    if (options.futureDays !== undefined) {
      params = params.set('future_days', String(options.futureDays));
    }
    if (options.asOfDate) {
      params = params.set('as_of_date', options.asOfDate);
    }
    return this.http.get<LiquidCashTrendResponse>(`${this.baseUrl}/projections/liquid-cash-trend`, {
      params,
    });
  }
}
