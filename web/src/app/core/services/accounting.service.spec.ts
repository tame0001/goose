import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { AccountingService } from './accounting.service';

describe('AccountingService', () => {
  let service: AccountingService;
  let httpMock: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(AccountingService);
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('requests accounts with optional filter query parameters', () => {
    service
      .getAccounts({ includeInactive: true, accountType: 'credit_card', currency: 'THB' })
      .subscribe();

    const req = httpMock.expectOne(
      (r) => r.url === '/api/v1/accounting/accounts' && r.method === 'GET',
    );
    expect(req.request.params.get('include_inactive')).toBe('true');
    expect(req.request.params.get('account_type')).toBe('credit_card');
    expect(req.request.params.get('currency')).toBe('THB');
    req.flush([]);
  });

  it('seeds default categories via POST /seed-defaults', () => {
    service.seedDefaultCategories().subscribe();

    const req = httpMock.expectOne('/api/v1/accounting/categories/seed-defaults');
    expect(req.request.method).toBe('POST');
    req.flush([]);
  });

  it('requests transactions with search and pagination parameters', () => {
    service.getTransactions({ account_id: 2, search: ' coffee ', limit: 20 }).subscribe();

    const req = httpMock.expectOne(
      (r) => r.url === '/api/v1/accounting/transactions' && r.method === 'GET',
    );
    expect(req.request.params.get('account_id')).toBe('2');
    expect(req.request.params.get('search')).toBe('coffee');
    expect(req.request.params.get('limit')).toBe('20');
    req.flush([]);
  });

  it('requests recurring rules, upcoming occurrences, sync-due, and post-now', () => {
    service.getRecurringRules({ subscriptionsOnly: true, currency: 'USD' }).subscribe();
    const rList = httpMock.expectOne(
      (r) => r.url === '/api/v1/accounting/recurring' && r.method === 'GET',
    );
    expect(rList.request.params.get('subscriptions_only')).toBe('true');
    expect(rList.request.params.get('currency')).toBe('USD');
    rList.flush([]);

    service.getUpcomingRecurring({ days: 14, subscriptionsOnly: true }).subscribe();
    const rUp = httpMock.expectOne(
      (r) => r.url === '/api/v1/accounting/recurring/upcoming' && r.method === 'GET',
    );
    expect(rUp.request.params.get('days')).toBe('14');
    rUp.flush([]);

    service.syncDueRecurring('2026-12-20').subscribe();
    const rSync = httpMock.expectOne(
      (r) => r.url === '/api/v1/accounting/recurring/sync-due' && r.method === 'POST',
    );
    expect(rSync.request.params.get('as_of_date')).toBe('2026-12-20');
    rSync.flush({
      as_of_date: '2026-12-20',
      posted_count: 0,
      skipped_count: 0,
      created_transaction_ids: [],
    });

    service.postRecurringNow(5, { amount_override: '42.00' }).subscribe();
    const rPost = httpMock.expectOne('/api/v1/accounting/recurring/5/post-now');
    expect(rPost.request.method).toBe('POST');
    expect(rPost.request.body).toEqual({ amount_override: '42.00' });
    rPost.flush({});
  });

  it('upserts credit card profile and queries bill projections', () => {
    service
      .upsertCreditCardProfile(2, {
        statement_close_day: 15,
        payment_due_day: 10,
        payment_strategy: 'full_statement',
        min_payment_pct: '2.00',
        min_payment_floor: '25.00',
      })
      .subscribe();
    const rPut = httpMock.expectOne('/api/v1/accounting/accounts/2/credit-card-profile');
    expect(rPut.request.method).toBe('PUT');
    rPut.flush({});

    service.getCreditCardBills({ includeDiscretionaryEstimate: true, currency: 'USD' }).subscribe();
    const rBills = httpMock.expectOne(
      (r) => r.url === '/api/v1/accounting/projections/credit-card-bills' && r.method === 'GET',
    );
    expect(rBills.request.params.get('include_discretionary_estimate')).toBe('true');
    expect(rBills.request.params.get('currency')).toBe('USD');
    rBills.flush([]);
  });

  it('requests cash flow forecast and liquidity summary', () => {
    service
      .getCashFlowForecast({ accountId: 3, days: 90, includeDiscretionaryCc: true })
      .subscribe();
    const rCash = httpMock.expectOne(
      (r) => r.url === '/api/v1/accounting/projections/cash-flow' && r.method === 'GET',
    );
    expect(rCash.request.params.get('account_id')).toBe('3');
    expect(rCash.request.params.get('days')).toBe('90');
    expect(rCash.request.params.get('include_discretionary_cc')).toBe('true');
    rCash.flush({});

    service.getLiquiditySummary({ currency: 'THB', includeDiscretionaryCc: true }).subscribe();
    const rLiq = httpMock.expectOne(
      (r) => r.url === '/api/v1/accounting/projections/liquidity-summary' && r.method === 'GET',
    );
    expect(rLiq.request.params.get('currency')).toBe('THB');
    expect(rLiq.request.params.get('include_discretionary_cc')).toBe('true');
    rLiq.flush({ as_of_date: '2026-12-20', currencies: [] });
  });
});
