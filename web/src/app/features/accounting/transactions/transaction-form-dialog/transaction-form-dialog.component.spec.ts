import { TestBed } from '@angular/core/testing';
import { MAT_DIALOG_DATA, MatDialogRef } from '@angular/material/dialog';
import { vi } from 'vitest';
import { AccountResponse, CategoryResponse } from '../../../../core/models/accounting.model';
import {
  TransactionFormDialogComponent,
  TransactionFormDialogData,
} from './transaction-form-dialog.component';

const ACCOUNTS: AccountResponse[] = [
  {
    id: 1,
    name: 'USD Checking',
    account_type: 'checking',
    institution_name: null,
    account_number_last4: null,
    currency: 'USD',
    safety_buffer: '0.00',
    initial_balance: '1000.00',
    current_balance: '1000.00',
    available_balance: '1000.00',
    is_active: true,
    created_at: '2026-12-20T00:00:00Z',
  },
  {
    id: 2,
    name: 'USD Card',
    account_type: 'credit_card',
    institution_name: null,
    account_number_last4: null,
    currency: 'USD',
    safety_buffer: '0.00',
    initial_balance: '0.00',
    current_balance: '200.00',
    available_balance: '200.00',
    is_active: true,
    created_at: '2026-12-20T00:00:00Z',
  },
  {
    id: 3,
    name: 'THB Checking',
    account_type: 'checking',
    institution_name: null,
    account_number_last4: null,
    currency: 'THB',
    safety_buffer: '0.00',
    initial_balance: '0.00',
    current_balance: '5000.00',
    available_balance: '5000.00',
    is_active: true,
    created_at: '2026-12-20T00:00:00Z',
  },
];

const CATEGORIES: CategoryResponse[] = [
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
  {
    id: 20,
    name: 'Salary',
    parent_id: null,
    category_type: 'income',
    icon: null,
    monthly_budget: null,
    is_system: true,
    children: [],
  },
];

describe('TransactionFormDialogComponent', () => {
  const closeSpy = vi.fn();

  beforeEach(async () => {
    closeSpy.mockReset();
    const data: TransactionFormDialogData = { accounts: ACCOUNTS, categories: CATEGORIES };
    await TestBed.configureTestingModule({
      imports: [TransactionFormDialogComponent],
      providers: [
        { provide: MAT_DIALOG_DATA, useValue: data },
        { provide: MatDialogRef, useValue: { close: closeSpy } },
      ],
    }).compileComponents();
  });

  it('filters categories by type and switches cleanly to transfer mode', () => {
    const fixture = TestBed.createComponent(TransactionFormDialogComponent);
    const comp = fixture.componentInstance as unknown as {
      form: {
        controls: {
          transaction_type: { setValue: (v: string) => void };
          category_id: { setValue: (v: number | null) => void; value: number | null };
          destination_account_id: { invalid: boolean };
        };
      };
      filteredCategories: () => { id: number; label: string }[];
      destinationAccounts: () => AccountResponse[];
    };

    expect(comp.filteredCategories().map((c) => c.label)).toEqual(['Food', 'Food › Groceries']);
    comp.form.controls.category_id.setValue(11);

    comp.form.controls.transaction_type.setValue('income');
    expect(comp.filteredCategories().map((c) => c.label)).toEqual(['Salary']);
    expect(comp.form.controls.category_id.value).toBeNull();

    comp.form.controls.transaction_type.setValue('transfer');
    expect(comp.destinationAccounts().map((a) => a.id)).toEqual([2]);
    expect(comp.form.controls.destination_account_id.invalid).toBe(true);
  });

  it('submits a trimmed TransactionCreateRequest when valid', () => {
    const fixture = TestBed.createComponent(TransactionFormDialogComponent);
    const comp = fixture.componentInstance as unknown as {
      form: {
        patchValue: (v: Record<string, unknown>) => void;
      };
      onSubmit: () => void;
    };

    comp.form.patchValue({
      transaction_type: 'expense',
      account_id: 1,
      category_id: 11,
      transaction_date: '2026-12-20',
      amount: '42.50',
      status: 'cleared',
      payee: '  Whole Foods  ',
      notes: '   ',
    });
    comp.onSubmit();

    expect(closeSpy).toHaveBeenCalledWith({
      mode: 'create',
      payload: {
        transaction_type: 'expense',
        account_id: 1,
        destination_account_id: null,
        category_id: 11,
        transaction_date: '2026-12-20',
        amount: '42.50',
        status: 'cleared',
        payee: 'Whole Foods',
        notes: null,
      },
    });
  });
});
