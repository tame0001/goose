import { TestBed } from '@angular/core/testing';
import { MatDialog } from '@angular/material/dialog';
import { of } from 'rxjs';
import { vi } from 'vitest';
import { AccountingService } from '../../../core/services/accounting.service';
import { AccountingAnalyticsComponent } from './accounting-analytics.component';

describe('AccountingAnalyticsComponent', () => {
  const mockService = {
    getCategorySummary: vi.fn(() =>
      of([
        {
          currency: 'USD' as const,
          start_date: '2026-12-01',
          end_date: '2026-12-20',
          transaction_type: 'expense' as const,
          total_amount: '450.00',
          transaction_count: 3,
          items: [
            {
              category_id: 2,
              category_name: 'Groceries',
              parent_id: 1,
              parent_name: 'Food',
              icon: null,
              total_amount: '300.00',
              transaction_count: 2,
              share_pct: 66.7,
            },
          ],
        },
      ]),
    ),
    getMonthlyBreakdown: vi.fn(() =>
      of([
        {
          currency: 'USD' as const,
          start_date: '2026-07-01',
          end_date: '2026-12-20',
          months: [
            {
              month: '2026-12',
              total_income: '4000.00',
              total_expense: '450.00',
              net_cash_flow: '3550.00',
              savings_rate_pct: 88.8,
            },
          ],
        },
      ]),
    ),
    getBudgetStatus: vi.fn(() =>
      of({
        month: '2026-12',
        currency: 'USD' as const,
        total_budget: '1000.00',
        total_spent: '950.00',
        total_remaining: '50.00',
        items: [
          {
            category_id: 1,
            category_name: 'Food',
            parent_id: null,
            icon: null,
            monthly_budget: '500.00',
            actual_spent: '300.00',
            remaining: '200.00',
            utilization_pct: 60,
            status: 'ok' as const,
          },
          {
            category_id: 3,
            category_name: 'Dining',
            parent_id: null,
            icon: null,
            monthly_budget: '100.00',
            actual_spent: '80.00',
            remaining: '20.00',
            utilization_pct: 80,
            status: 'warning' as const,
          },
          {
            category_id: 4,
            category_name: 'Travel',
            parent_id: null,
            icon: null,
            monthly_budget: '100.00',
            actual_spent: '95.00',
            remaining: '5.00',
            utilization_pct: 95,
            status: 'high' as const,
          },
          {
            category_id: 5,
            category_name: 'Shopping',
            parent_id: null,
            icon: null,
            monthly_budget: '100.00',
            actual_spent: '120.00',
            remaining: '-20.00',
            utilization_pct: 120,
            status: 'exceeded' as const,
          },
        ],
      }),
    ),
    getSpendPacing: vi.fn(() =>
      of([
        {
          currency: 'USD' as const,
          current_period_start: '2026-12-01',
          current_period_end: '2026-12-20',
          prior_period_start: '2026-11-01',
          prior_period_end: '2026-11-20',
          current_spend: '450.00',
          prior_spend: '400.00',
          delta_amount: '50.00',
          delta_pct: 12.5,
          daily_average_current: '22.50',
          projected_month_end_spend: '697.50',
          daily_series: [],
        },
      ]),
    ),
    getCategories: vi.fn(() =>
      of([
        {
          id: 1,
          name: 'Food',
          parent_id: null,
          category_type: 'expense' as const,
          icon: null,
          monthly_budget: '500.00',
          is_system: true,
          children: [],
        },
      ]),
    ),
    updateCategory: vi.fn(() =>
      of({
        id: 1,
        name: 'Food',
        parent_id: null,
        category_type: 'expense' as const,
        icon: null,
        monthly_budget: '650.00',
        is_system: true,
        children: [],
      }),
    ),
  };

  beforeEach(async () => {
    vi.clearAllMocks();
    await TestBed.configureTestingModule({
      imports: [AccountingAnalyticsComponent],
      providers: [{ provide: AccountingService, useValue: mockService }],
    }).compileComponents();
  });

  it('renders pacing metrics, category breakdown, budget alert badges, and trend table', async () => {
    const fixture = TestBed.createComponent(AccountingAnalyticsComponent);
    fixture.detectChanges();
    await fixture.whenStable();

    const text = ((fixture.nativeElement as HTMLElement).textContent ?? '').replace(/\s+/g, ' ');
    expect(text).toContain('Month-to-Date Spend');
    expect(text).toContain('Food › Groceries');
    expect(text).toContain('On Track');
    expect(text).toContain('Warning');
    expect(text).toContain('High');
    expect(text).toContain('Exceeded');
    expect(text).toContain('2026-12');
  });

  it('reloads analytics when currency, rollup, and pending options change', async () => {
    const fixture = TestBed.createComponent(AccountingAnalyticsComponent);
    fixture.detectChanges();
    await fixture.whenStable();

    const comp = fixture.componentInstance as unknown as {
      onCurrencyChange: (c: 'THB') => void;
      onRollupChange: (v: boolean) => void;
      onIncludePendingChange: (v: boolean) => void;
    };

    comp.onCurrencyChange('THB');
    comp.onRollupChange(true);
    comp.onIncludePendingChange(false);

    expect(mockService.getCategorySummary).toHaveBeenLastCalledWith(
      expect.objectContaining({
        currency: 'THB',
        rollupToParent: true,
        includePending: false,
      }),
    );
  });

  it('updates a category budget via dialog and refreshes analytics', async () => {
    const fixture = TestBed.createComponent(AccountingAnalyticsComponent);
    const dialog = fixture.debugElement.injector.get(MatDialog);
    vi.spyOn(dialog, 'open').mockReturnValue({
      afterClosed: () => of({ categoryId: 1, monthlyBudget: '650.00' }),
    } as never);

    fixture.detectChanges();
    await fixture.whenStable();

    const comp = fixture.componentInstance as unknown as {
      openBudgetDialog: () => void;
    };
    comp.openBudgetDialog();

    expect(mockService.updateCategory).toHaveBeenCalledWith(1, { monthly_budget: '650.00' });
    expect(mockService.getBudgetStatus).toHaveBeenCalledTimes(2);
  });
});
