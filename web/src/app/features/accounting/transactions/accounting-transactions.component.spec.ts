import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { vi } from 'vitest';
import {
  AccountResponse,
  CategoryResponse,
  TransactionResponse,
} from '../../../core/models/accounting.model';
import { AccountingService } from '../../../core/services/accounting.service';
import { AccountingTransactionsComponent } from './accounting-transactions.component';

const MOCK_ACCOUNTS: AccountResponse[] = [
  {
    id: 1,
    name: 'Checking',
    account_type: 'checking',
    institution_name: null,
    account_number_last4: null,
    currency: 'USD',
    safety_buffer: '0.00',
    initial_balance: '1000.00',
    current_balance: '900.00',
    available_balance: '900.00',
    is_active: true,
    created_at: '2026-12-20T00:00:00Z',
  },
  {
    id: 2,
    name: 'Visa Card',
    account_type: 'credit_card',
    institution_name: null,
    account_number_last4: null,
    currency: 'USD',
    safety_buffer: '0.00',
    initial_balance: '0.00',
    current_balance: '100.00',
    available_balance: '100.00',
    is_active: true,
    created_at: '2026-12-20T00:00:00Z',
  },
];

const MOCK_CATEGORIES: CategoryResponse[] = [
  {
    id: 10,
    name: 'Food',
    parent_id: null,
    category_type: 'expense',
    icon: null,
    monthly_budget: null,
    is_system: true,
    children: [],
  },
  {
    id: 11,
    name: 'Groceries',
    parent_id: 10,
    category_type: 'expense',
    icon: null,
    monthly_budget: null,
    is_system: true,
    children: [],
  },
];

const MOCK_TRANSACTIONS: TransactionResponse[] = [
  {
    id: 'tx-1',
    account_id: 1,
    destination_account_id: null,
    category_id: 11,
    transaction_date: '2026-12-18',
    amount: '75.00',
    transaction_type: 'expense',
    status: 'cleared',
    payee: 'Trader Joes',
    notes: 'Weekly groceries',
    created_at: '2026-12-18T12:00:00Z',
  },
  {
    id: 'tx-2',
    account_id: 1,
    destination_account_id: 2,
    category_id: null,
    transaction_date: '2026-12-19',
    amount: '150.00',
    transaction_type: 'transfer',
    status: 'pending',
    payee: 'Card Payment',
    notes: null,
    created_at: '2026-12-19T12:00:00Z',
  },
];

describe('AccountingTransactionsComponent', () => {
  const mockService = {
    getAccounts: vi.fn(() => of(MOCK_ACCOUNTS)),
    getCategories: vi.fn(() => of(MOCK_CATEGORIES)),
    getTransactions: vi.fn(() => of(MOCK_TRANSACTIONS)),
    createTransaction: vi.fn(),
    updateTransaction: vi.fn(),
    deleteTransaction: vi.fn(() => of(undefined)),
  };

  beforeEach(async () => {
    vi.clearAllMocks();
    await TestBed.configureTestingModule({
      imports: [AccountingTransactionsComponent],
      providers: [{ provide: AccountingService, useValue: mockService }],
    }).compileComponents();
  });

  it('renders expense and transfer rows with parent/child category and transfer arrow', async () => {
    const fixture = TestBed.createComponent(AccountingTransactionsComponent);
    fixture.detectChanges();
    await fixture.whenStable();

    const text = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(text).toContain('Trader Joes');
    expect(text).toContain('Food › Groceries');
    expect(text).toContain('Card Payment');
    expect(text).toContain('Checking → Visa Card');
    expect(text).toContain('pending');
  });

  it('applies filters when querying transactions', async () => {
    const fixture = TestBed.createComponent(AccountingTransactionsComponent);
    fixture.detectChanges();
    await fixture.whenStable();

    const comp = fixture.componentInstance as unknown as {
      selectedAccountId: { set: (v: number | null) => void };
      searchText: { set: (v: string) => void };
      applyFilters: () => void;
    };

    comp.selectedAccountId.set(1);
    comp.searchText.set('Trader');
    comp.applyFilters();

    expect(mockService.getTransactions).toHaveBeenLastCalledWith({
      account_id: 1,
      search: 'Trader',
    });
  });

  it('deletes a transaction and refreshes accounts and ledger', async () => {
    const fixture = TestBed.createComponent(AccountingTransactionsComponent);
    fixture.detectChanges();
    await fixture.whenStable();

    const comp = fixture.componentInstance as unknown as {
      deleteTransaction: (tx: TransactionResponse) => void;
    };

    comp.deleteTransaction(MOCK_TRANSACTIONS[0]);

    expect(mockService.deleteTransaction).toHaveBeenCalledWith('tx-1');
    expect(mockService.getTransactions).toHaveBeenCalledTimes(2);
    expect(mockService.getAccounts).toHaveBeenCalledTimes(2);
  });
});
