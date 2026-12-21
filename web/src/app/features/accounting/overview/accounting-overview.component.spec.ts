import { TestBed } from '@angular/core/testing';
import { MatDialog } from '@angular/material/dialog';
import { provideRouter } from '@angular/router';
import { of } from 'rxjs';
import { vi } from 'vitest';
import {
  CashFlowForecastResponse,
  CreditCardBillProjection,
  LiquiditySummaryResponse,
  UpcomingOccurrence,
} from '../../../core/models/accounting.model';
import { AccountingService } from '../../../core/services/accounting.service';
import { AccountingOverviewComponent } from './accounting-overview.component';

const MOCK_LIQUIDITY: LiquiditySummaryResponse = {
  as_of_date: '2026-04-20',
  currencies: [
    {
      currency: 'USD',
      total_liquid_cash: '1500.00',
      total_credit_card_debt: '400.00',
      lowest_projected_balance_30d: '300.00',
      total_safe_to_spend_30d: '0.00',
      accounts_at_overdraft_risk: 0,
      accounts_below_buffer: 1,
      accounts: [
        {
          account_id: 1,
          account_name: 'Main Checking',
          account_type: 'checking',
          currency: 'USD',
          current_balance: '1500.00',
          available_balance: '1500.00',
          safety_buffer: '500.00',
          min_projected_balance_30d: '300.00',
          min_projected_date_30d: '2026-05-01',
          safe_to_spend_amount: '0.00',
          has_overdraft_risk: false,
          has_low_balance_risk: true,
        },
      ],
    },
    {
      currency: 'THB',
      total_liquid_cash: '50000.00',
      total_credit_card_debt: '0.00',
      lowest_projected_balance_30d: '45000.00',
      total_safe_to_spend_30d: '35000.00',
      accounts_at_overdraft_risk: 0,
      accounts_below_buffer: 0,
      accounts: [
        {
          account_id: 2,
          account_name: 'THB Savings',
          account_type: 'savings',
          currency: 'THB',
          current_balance: '50000.00',
          available_balance: '50000.00',
          safety_buffer: '10000.00',
          min_projected_balance_30d: '45000.00',
          min_projected_date_30d: '2026-04-28',
          safe_to_spend_amount: '35000.00',
          has_overdraft_risk: false,
          has_low_balance_risk: false,
        },
      ],
    },
  ],
};

const MOCK_FORECAST_USD: CashFlowForecastResponse = {
  account_id: 1,
  account_name: 'Main Checking',
  currency: 'USD',
  start_date: '2026-04-20',
  end_date: '2026-04-22',
  days: 2,
  starting_available_balance: '1500.00',
  safety_buffer: '500.00',
  min_projected_balance: '300.00',
  min_projected_date: '2026-04-22',
  has_overdraft_risk: false,
  has_low_balance_risk: true,
  safe_to_spend_amount: '0.00',
  timeline: [
    {
      date: '2026-04-20',
      starting_balance: '1500.00',
      inflows: '0.00',
      outflows: '0.00',
      ending_balance: '1500.00',
      below_safety_buffer: false,
      below_zero: false,
      events: [],
    },
    {
      date: '2026-04-21',
      starting_balance: '1500.00',
      inflows: '0.00',
      outflows: '0.00',
      ending_balance: '1500.00',
      below_safety_buffer: false,
      below_zero: false,
      events: [],
    },
    {
      date: '2026-04-22',
      starting_balance: '1500.00',
      inflows: '0.00',
      outflows: '1200.00',
      ending_balance: '300.00',
      below_safety_buffer: true,
      below_zero: false,
      events: [
        {
          label: 'Rent',
          event_type: 'recurring_expense',
          amount: '1200.00',
          signed_delta: '-1200.00',
          source_id: 10,
        },
      ],
    },
  ],
};

const MOCK_UPCOMING: UpcomingOccurrence[] = [
  {
    recurring_rule_id: 10,
    name: 'Rent',
    account_id: 1,
    account_name: 'Main Checking',
    currency: 'USD',
    category_id: null,
    transaction_type: 'expense',
    frequency: 'monthly',
    expected_amount: '1200.00',
    scheduled_date: '2026-04-22',
    days_until_due: 2,
    is_subscription: false,
    auto_post: false,
    is_renewal_alert: false,
  },
];

const MOCK_CC_BILLS: CreditCardBillProjection[] = [
  {
    account_id: 3,
    account_name: 'Sapphire Card',
    currency: 'USD',
    payment_account_id: 1,
    payment_account_name: 'Main Checking',
    payment_strategy: 'full_statement',
    current_balance: '400.00',
    credit_limit: '2000.00',
    utilization_pct: 20,
    is_high_utilization: false,
    bills: [
      {
        cycle_status: 'closed',
        statement_start_date: '2026-03-16',
        statement_close_date: '2026-04-15',
        payment_due_date: '2026-05-10',
        posted_charges: '400.00',
        refunds_and_credits: '0.00',
        payments_applied: '0.00',
        upcoming_recurring_charges: '0.00',
        discretionary_estimate: '0.00',
        statement_balance: '400.00',
        projected_payment_amount: '400.00',
      },
    ],
  },
];

describe('AccountingOverviewComponent', () => {
  const mockService = {
    getLiquiditySummary: vi.fn(() => of(MOCK_LIQUIDITY)),
    getUpcomingRecurring: vi.fn(() => of(MOCK_UPCOMING)),
    getCreditCardBills: vi.fn(() => of(MOCK_CC_BILLS)),
    getCashFlowForecast: vi.fn(() => of(MOCK_FORECAST_USD)),
    postRecurringNow: vi.fn(() =>
      of({
        id: 'tx-1',
        account_id: 1,
        destination_account_id: null,
        category_id: null,
        transaction_date: '2026-04-22',
        amount: '1200.00',
        transaction_type: 'expense' as const,
        status: 'cleared' as const,
        payee: 'Rent',
        notes: null,
        created_at: '2026-04-20T00:00:00Z',
      }),
    ),
  };

  beforeEach(async () => {
    vi.clearAllMocks();
    await TestBed.configureTestingModule({
      imports: [AccountingOverviewComponent],
      providers: [provideRouter([]), { provide: AccountingService, useValue: mockService }],
    }).compileComponents();
  });

  it('renders hero liquidity cards, cash flow events, and upcoming obligations', async () => {
    const fixture = TestBed.createComponent(AccountingOverviewComponent);
    fixture.detectChanges();
    await fixture.whenStable();

    const text = ((fixture.nativeElement as HTMLElement).textContent ?? '').replace(/\s+/g, ' ');
    expect(text).toContain('$1,500.00');
    expect(text).toContain('$400.00');
    expect(text).toContain('1 Below Buffer');
    expect(text).toContain('Rent');
    expect(text).toContain('Sapphire Card');
    expect(text).toContain('Apr 22, 2026');
  });

  it('filters timeline by event/risk by default and switches currencies', async () => {
    const fixture = TestBed.createComponent(AccountingOverviewComponent);
    fixture.detectChanges();
    await fixture.whenStable();

    const comp = fixture.componentInstance as unknown as {
      visibleTimeline: () => { date: string }[];
      onToggleShowAllDays: (checked: boolean) => void;
      onCurrencyChange: (curr: 'USD' | 'THB') => void;
    };

    expect(comp.visibleTimeline().map((p) => p.date)).toEqual(['2026-04-20', '2026-04-22']);
    comp.onToggleShowAllDays(true);
    expect(comp.visibleTimeline().length).toBe(3);

    comp.onCurrencyChange('THB');
    expect(mockService.getCashFlowForecast).toHaveBeenLastCalledWith({
      accountId: 2,
      days: 60,
      includeDiscretionaryCc: false,
    });
  });

  it('opens Post Now dialog from upcoming obligations and refreshes dashboard', async () => {
    const fixture = TestBed.createComponent(AccountingOverviewComponent);
    const dialog = fixture.debugElement.injector.get(MatDialog);
    vi.spyOn(dialog, 'open').mockReturnValue({
      afterClosed: () => of({ scheduled_date: '2026-04-22', amount_override: null }),
    } as never);

    fixture.detectChanges();
    await fixture.whenStable();

    const comp = fixture.componentInstance as unknown as {
      openPostNow: (item: UpcomingOccurrence) => void;
    };
    comp.openPostNow(MOCK_UPCOMING[0]);

    expect(mockService.postRecurringNow).toHaveBeenCalledWith(10, {
      scheduled_date: '2026-04-22',
      amount_override: null,
    });
    expect(mockService.getLiquiditySummary).toHaveBeenCalledTimes(2);
  });
});
