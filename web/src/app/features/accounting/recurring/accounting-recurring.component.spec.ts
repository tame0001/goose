import { TestBed } from '@angular/core/testing';
import { MatDialog } from '@angular/material/dialog';
import { of } from 'rxjs';
import { vi } from 'vitest';
import {
  AccountResponse,
  RecurringResponse,
  UpcomingOccurrence,
} from '../../../core/models/accounting.model';
import { AccountingService } from '../../../core/services/accounting.service';
import { AccountingRecurringComponent } from './accounting-recurring.component';

const MOCK_ACCOUNTS: AccountResponse[] = [
  {
    id: 1,
    name: 'Main Checking',
    account_type: 'checking',
    institution_name: null,
    account_number_last4: null,
    currency: 'USD',
    safety_buffer: '0.00',
    initial_balance: '2000.00',
    current_balance: '2000.00',
    available_balance: '2000.00',
    is_active: true,
    created_at: '2026-12-20T00:00:00Z',
  },
];

const MOCK_RULES: RecurringResponse[] = [
  {
    id: 1,
    account_id: 1,
    destination_account_id: null,
    category_id: null,
    name: 'Domain Renewal',
    expected_amount: '120.00',
    transaction_type: 'expense',
    frequency: 'annually',
    start_date: '2026-12-25',
    end_date: null,
    next_due_date: '2026-12-25',
    day_of_month: 25,
    day_of_week: null,
    is_subscription: true,
    auto_post: false,
    is_active: true,
    currency: 'USD',
    monthly_equivalent_cost: '10.00',
    annual_cost: '120.00',
  },
  {
    id: 2,
    account_id: 1,
    destination_account_id: null,
    category_id: null,
    name: 'Streaming',
    expected_amount: '15.00',
    transaction_type: 'expense',
    frequency: 'monthly',
    start_date: '2026-12-22',
    end_date: null,
    next_due_date: '2026-12-22',
    day_of_month: 22,
    day_of_week: null,
    is_subscription: true,
    auto_post: true,
    is_active: true,
    currency: 'USD',
    monthly_equivalent_cost: '15.00',
    annual_cost: '180.00',
  },
];

const MOCK_UPCOMING: UpcomingOccurrence[] = [
  {
    recurring_rule_id: 1,
    name: 'Domain Renewal',
    account_id: 1,
    account_name: 'Main Checking',
    currency: 'USD',
    category_id: null,
    transaction_type: 'expense',
    frequency: 'annually',
    expected_amount: '120.00',
    scheduled_date: '2026-12-25',
    days_until_due: 5,
    is_subscription: true,
    auto_post: false,
    is_renewal_alert: true,
  },
];

describe('AccountingRecurringComponent', () => {
  const mockService = {
    getAccounts: vi.fn(() => of(MOCK_ACCOUNTS)),
    getCategories: vi.fn(() => of([])),
    getRecurringRules: vi.fn(() => of(MOCK_RULES)),
    getUpcomingRecurring: vi.fn(() => of(MOCK_UPCOMING)),
    syncDueRecurring: vi.fn(() =>
      of({
        as_of_date: '2026-12-20',
        posted_count: 1,
        skipped_count: 0,
        created_transaction_ids: ['tx-1'],
      }),
    ),
    postRecurringNow: vi.fn(() =>
      of({
        id: 'tx-2',
        account_id: 1,
        destination_account_id: null,
        category_id: null,
        transaction_date: '2026-12-25',
        amount: '125.00',
        transaction_type: 'expense' as const,
        status: 'cleared' as const,
        payee: 'Domain Renewal',
        notes: null,
        created_at: '2026-12-20T00:00:00Z',
      }),
    ),
    createRecurringRule: vi.fn(),
    updateRecurringRule: vi.fn(),
    deactivateRecurringRule: vi.fn(),
  };

  beforeEach(async () => {
    vi.clearAllMocks();
    await TestBed.configureTestingModule({
      imports: [AccountingRecurringComponent],
      providers: [{ provide: AccountingService, useValue: mockService }],
    }).compileComponents();
  });

  it('renders run-rate cards, renewal alerts, upcoming list, and rules table', async () => {
    const fixture = TestBed.createComponent(AccountingRecurringComponent);
    fixture.detectChanges();
    await fixture.whenStable();

    const text = ((fixture.nativeElement as HTMLElement).textContent ?? '').replace(/\s+/g, ' ');
    expect(text).toContain('USD Run-Rate');
    expect(text).toContain('$25.00');
    expect(text).toContain('$300.00');
    expect(text).toContain('Renewal Alert');
    expect(text).toContain('Domain Renewal');
    expect(text).toContain('Streaming');
  });

  it('syncs due rules and posts an occurrence via dialog', async () => {
    const fixture = TestBed.createComponent(AccountingRecurringComponent);
    const dialog = fixture.debugElement.injector.get(MatDialog);
    vi.spyOn(dialog, 'open').mockReturnValue({
      afterClosed: () => of({ amount_override: '125.00', scheduled_date: '2026-12-25' }),
    } as never);

    fixture.detectChanges();
    await fixture.whenStable();

    const comp = fixture.componentInstance as unknown as {
      syncDue: () => void;
      openPostNowFromUpcoming: (item: UpcomingOccurrence) => void;
    };

    comp.syncDue();
    expect(mockService.syncDueRecurring).toHaveBeenCalledTimes(1);

    comp.openPostNowFromUpcoming(MOCK_UPCOMING[0]);
    expect(mockService.postRecurringNow).toHaveBeenCalledWith(1, {
      amount_override: '125.00',
      scheduled_date: '2026-12-25',
    });
  });

  it('reloads rules when subscriptionsOnly toggle changes', async () => {
    const fixture = TestBed.createComponent(AccountingRecurringComponent);
    fixture.detectChanges();
    await fixture.whenStable();

    const comp = fixture.componentInstance as unknown as {
      onToggleSubscriptionsOnly: (checked: boolean) => void;
    };
    comp.onToggleSubscriptionsOnly(true);

    expect(mockService.getRecurringRules).toHaveBeenLastCalledWith({
      includeInactive: false,
      subscriptionsOnly: true,
    });
  });
});
