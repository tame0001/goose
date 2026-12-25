import { TestBed } from '@angular/core/testing';
import { MatDialog } from '@angular/material/dialog';
import { of } from 'rxjs';
import { vi } from 'vitest';
import { AccountResponse, CreditCardBillProjection } from '../../../core/models/accounting.model';
import { AccountingService } from '../../../core/services/accounting.service';
import { AccountingAccountsComponent } from './accounting-accounts.component';

const MOCK_BILLS: CreditCardBillProjection[] = [
  {
    account_id: 2,
    account_name: 'KBank Card',
    currency: 'THB',
    payment_account_id: null,
    payment_account_name: null,
    payment_strategy: 'full_statement',
    current_balance: '4500.00',
    credit_limit: '10000.00',
    utilization_pct: 45,
    is_high_utilization: true,
    bills: [
      {
        cycle_status: 'open',
        statement_start_date: '2026-12-01',
        statement_close_date: '2026-12-31',
        payment_due_date: '2027-01-20',
        posted_charges: '4500.00',
        refunds_and_credits: '0.00',
        payments_applied: '0.00',
        upcoming_recurring_charges: '0.00',
        statement_balance: '4500.00',
        projected_payment_amount: '4500.00',
      },
    ],
  },
];

const MOCK_ACCOUNTS: AccountResponse[] = [
  {
    id: 1,
    name: 'Main Checking',
    account_type: 'checking',
    institution_name: 'Chase',
    account_number_last4: '1234',
    currency: 'USD',
    safety_buffer: '500.00',
    initial_balance: '2000.00',
    current_balance: '2500.00',
    available_balance: '2400.00',
    is_active: true,
    created_at: '2026-12-20T00:00:00Z',
  },
  {
    id: 2,
    name: 'KBank Card',
    account_type: 'credit_card',
    institution_name: 'KBank',
    account_number_last4: '9876',
    currency: 'THB',
    safety_buffer: '0.00',
    initial_balance: '0.00',
    current_balance: '4500.00',
    available_balance: '4700.00',
    is_active: true,
    created_at: '2026-12-20T00:00:00Z',
  },
];

describe('AccountingAccountsComponent', () => {
  const mockService = {
    getAccounts: vi.fn(() => of(MOCK_ACCOUNTS)),
    getCategories: vi.fn(() => of([])),
    seedDefaultCategories: vi.fn(() =>
      of([
        {
          id: 1,
          name: 'Housing',
          parent_id: null,
          category_type: 'expense' as const,
          icon: 'home',
          monthly_budget: null,
          is_system: true,
          children: [],
        },
      ]),
    ),
    createAccount: vi.fn(),
    updateAccount: vi.fn(),
    deactivateAccount: vi.fn(),
    getCreditCardBills: vi.fn(() => of(MOCK_BILLS)),
    getLiquiditySummary: vi.fn(() =>
      of({
        as_of_date: '2026-12-25',
        currencies: [
          {
            currency: 'USD' as const,
            total_liquid_cash: '2400.00',
            total_credit_card_debt: '0.00',
            liability_30d: '200.00',
            liability_90d: '593.18',
            liability_365d: '1800.00',
            cash_ratio_30d: 12,
            cash_ratio_90d: 4.05,
            cash_ratio_365d: 1.33,
            accounts: [],
          },
          {
            currency: 'THB' as const,
            total_liquid_cash: '0.00',
            total_credit_card_debt: '4500.00',
            liability_30d: '4500.00',
            liability_90d: '4500.00',
            liability_365d: '4500.00',
            cash_ratio_30d: 0,
            cash_ratio_90d: 0,
            cash_ratio_365d: 0,
            accounts: [],
          },
        ],
      }),
    ),
    upsertCreditCardProfile: vi.fn(() =>
      of({
        id: 1,
        account_id: 2,
        payment_account_id: null,
        statement_close_day: 15,
        payment_due_day: 10,
        credit_limit: '10000.00',
        apr_percentage: null,
        payment_strategy: 'full_statement' as const,
        fixed_payment_amount: null,
        min_payment_pct: '2.00',
        min_payment_floor: '25.00',
      }),
    ),
  };

  beforeEach(async () => {
    vi.clearAllMocks();
    await TestBed.configureTestingModule({
      imports: [AccountingAccountsComponent],
      providers: [{ provide: AccountingService, useValue: mockService }],
    }).compileComponents();
  });

  it('renders separate currency summaries, pending available balance, and seed button', async () => {
    const fixture = TestBed.createComponent(AccountingAccountsComponent);
    fixture.detectChanges();
    await fixture.whenStable();

    const text = ((fixture.nativeElement as HTMLElement).textContent ?? '').replace(/\s+/g, ' ');
    expect(text).toContain('USD Summary');
    expect(text).toContain('THB Summary');
    expect(text).toContain('Cash');
    expect(text).toContain('Short-Term Debt (90d)');
    expect(text).toContain('Total Liability');
    expect(text).toContain('$2,400.00');
    expect(text).toContain('$593.18');
    expect(text).toContain('Main Checking');
    expect(text).toContain('KBank Card');
    expect(text).toContain('Available (incl. pending)');
    expect(text).toContain('Seed Default Categories');
  });

  it('groups accounts by type and filters by selected account group', async () => {
    const fixture = TestBed.createComponent(AccountingAccountsComponent);
    fixture.detectChanges();
    await fixture.whenStable();

    const el = fixture.nativeElement as HTMLElement;
    const headingsAll = Array.from(el.querySelectorAll('.group-heading')).map((h) =>
      (h.textContent ?? '').replace(/\s+/g, ' ').trim(),
    );
    expect(headingsAll).toEqual(['Checking (1)', 'Credit Card (1)']);

    const comp = fixture.componentInstance as unknown as {
      onSelectAccountGroup: (group: 'all' | 'credit_card' | 'savings' | undefined) => void;
    };

    comp.onSelectAccountGroup('credit_card');
    fixture.detectChanges();
    const headingsCard = Array.from(el.querySelectorAll('.group-heading')).map((h) =>
      (h.textContent ?? '').replace(/\s+/g, ' ').trim(),
    );
    expect(headingsCard).toEqual(['Credit Card (1)']);
    expect(el.textContent).not.toContain('Main Checking');

    comp.onSelectAccountGroup('savings');
    fixture.detectChanges();
    expect(el.querySelectorAll('.group-heading').length).toBe(0);
    expect((el.textContent ?? '').replace(/\s+/g, ' ')).toContain('No Savings accounts yet.');
  });

  it('reloads accounts with includeInactive when toggled', async () => {
    const fixture = TestBed.createComponent(AccountingAccountsComponent);
    fixture.detectChanges();
    await fixture.whenStable();

    const component = fixture.componentInstance as unknown as {
      onToggleInactive: (checked: boolean) => void;
    };
    component.onToggleInactive(true);

    expect(mockService.getAccounts).toHaveBeenLastCalledWith({ includeInactive: true });
  });

  it('seeds default categories and hides the seed button afterward', async () => {
    const fixture = TestBed.createComponent(AccountingAccountsComponent);
    fixture.detectChanges();
    await fixture.whenStable();

    const component = fixture.componentInstance as unknown as {
      seedDefaultCategories: () => void;
    };
    component.seedDefaultCategories();
    fixture.detectChanges();
    await fixture.whenStable();

    expect(mockService.seedDefaultCategories).toHaveBeenCalledTimes(1);
    expect((fixture.nativeElement as HTMLElement).textContent).not.toContain(
      'Seed Default Categories',
    );
  });

  it('renders credit card bill projections, high utilization badge, and saves profile', async () => {
    const fixture = TestBed.createComponent(AccountingAccountsComponent);
    const dialog = fixture.debugElement.injector.get(MatDialog);
    vi.spyOn(dialog, 'open').mockReturnValue({
      afterClosed: () =>
        of({
          statement_close_day: 15,
          payment_due_day: 10,
          payment_strategy: 'full_statement',
          min_payment_pct: '2.00',
          min_payment_floor: '25.00',
        }),
    } as never);

    fixture.detectChanges();
    await fixture.whenStable();

    const el = fixture.nativeElement as HTMLElement;
    const text = (el.textContent ?? '').replace(/\s+/g, ' ');
    expect(text).not.toContain('Credit Card Bill Projections');
    const cardEls = Array.from(el.querySelectorAll('.account-card'));
    const kbankCard = cardEls.find((card) => (card.textContent ?? '').includes('KBank Card'));
    expect(kbankCard).toBeDefined();
    const kbankText = (kbankCard?.textContent ?? '').replace(/\s+/g, ' ');
    expect(kbankText).toContain('Total Debt (incl. pending)');
    expect(kbankText).not.toContain('Available (incl. pending)');
    expect(kbankText).toContain('Available Credit');
    expect(kbankText).toContain('5,300.00');
    expect(kbankText).toContain('High (≥30%)');
    expect(kbankText).toContain('Open Cycle');
    expect(kbankText).toContain('Projected Payment');

    const component = fixture.componentInstance as unknown as {
      openCreditCardProfileDialog: (account: AccountResponse) => void;
    };
    component.openCreditCardProfileDialog(MOCK_ACCOUNTS[1]);
    expect(mockService.upsertCreditCardProfile).toHaveBeenCalledWith(2, {
      statement_close_day: 15,
      payment_due_day: 10,
      payment_strategy: 'full_statement',
      min_payment_pct: '2.00',
      min_payment_floor: '25.00',
    });
  });
});
