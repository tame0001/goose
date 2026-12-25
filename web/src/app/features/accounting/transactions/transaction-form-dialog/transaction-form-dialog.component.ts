import { Component, computed, inject, signal } from '@angular/core';
import {
  AbstractControl,
  FormBuilder,
  ReactiveFormsModule,
  ValidationErrors,
  Validators,
} from '@angular/forms';
import { MatAutocompleteModule } from '@angular/material/autocomplete';
import { MatButtonModule } from '@angular/material/button';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { MatDatepickerModule } from '@angular/material/datepicker';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import {
  AccountResponse,
  CURRENCY_SYMBOLS,
  CategoryResponse,
  TransactionCreateRequest,
  TransactionResponse,
  TransactionStatus,
  TransactionType,
  TransactionUpdateRequest,
} from '../../../../core/models/accounting.model';

export interface TransactionFormDialogData {
  accounts: AccountResponse[];
  categories: CategoryResponse[];
  transaction?: TransactionResponse;
  prefill?: Partial<TransactionCreateRequest>;
}

export type TransactionFormDialogResult =
  | {
      mode: 'create';
      payload: TransactionCreateRequest;
      feeExpensePayload?: TransactionCreateRequest;
    }
  | { mode: 'edit'; transactionId: string; payload: TransactionUpdateRequest };

function nonBlankValidator(control: AbstractControl): ValidationErrors | null {
  const value = control.value;
  if (typeof value === 'string' && value.length > 0 && value.trim().length === 0) {
    return { required: true };
  }
  return null;
}

function positiveAmountValidator(control: AbstractControl): ValidationErrors | null {
  const raw = typeof control.value === 'string' ? control.value.trim() : '';
  if (!raw) {
    return null;
  }
  if (!/^\d+(\.\d{1,2})?$/.test(raw) || Number(raw) < 0.01) {
    return { positiveAmount: true };
  }
  return null;
}

function isAccountObject(value: unknown): value is AccountResponse {
  return (
    typeof value === 'object' &&
    value !== null &&
    'id' in value &&
    typeof (value as AccountResponse).id === 'number'
  );
}

function selectedAccountValidator(control: AbstractControl): ValidationErrors | null {
  const value = control.value;
  if (isAccountObject(value)) {
    return null;
  }
  return { required: true };
}

function parseIsoToLocalDate(iso: string): Date {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(y, (m || 1) - 1, d || 1);
}

function formatLocalDateToIso(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const d = String(date.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

function matchesAccountQuery(account: AccountResponse, query: string): boolean {
  const q = query.trim().toLowerCase();
  if (!q) {
    return true;
  }
  return (
    account.name.toLowerCase().includes(q) ||
    account.currency.toLowerCase().includes(q) ||
    (account.institution_name?.toLowerCase().includes(q) ?? false) ||
    (account.account_number_last4?.includes(q) ?? false)
  );
}

@Component({
  selector: 'app-transaction-form-dialog',
  imports: [
    ReactiveFormsModule,
    MatAutocompleteModule,
    MatButtonModule,
    MatCheckboxModule,
    MatDatepickerModule,
    MatDialogModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
  ],
  templateUrl: './transaction-form-dialog.component.html',
  styleUrl: './transaction-form-dialog.component.scss',
})
export class TransactionFormDialogComponent {
  private readonly fb = inject(FormBuilder);
  private readonly dialogRef = inject(
    MatDialogRef<TransactionFormDialogComponent, TransactionFormDialogResult>,
  );
  protected readonly data = inject<TransactionFormDialogData>(MAT_DIALOG_DATA);

  protected readonly editingTx = this.data.transaction ?? null;
  protected readonly isEditMode = this.editingTx !== null;
  private readonly prefill = this.editingTx === null ? (this.data.prefill ?? null) : null;

  protected readonly typeOptions: { value: TransactionType; label: string }[] = [
    { value: 'expense', label: 'Expense' },
    { value: 'income', label: 'Income' },
    { value: 'transfer', label: 'Transfer' },
  ];

  protected readonly statusOptions: { value: TransactionStatus; label: string }[] = [
    { value: 'cleared', label: 'Cleared' },
    { value: 'pending', label: 'Pending' },
    { value: 'reconciled', label: 'Reconciled' },
  ];

  protected readonly availableSourceAccounts = computed(() =>
    this.data.accounts.filter(
      (account) =>
        account.is_active ||
        (this.editingTx !== null &&
          (account.id === this.editingTx.account_id ||
            account.id === this.editingTx.destination_account_id)),
    ),
  );

  private readonly initialSourceAccount: AccountResponse | null =
    this.editingTx !== null
      ? (this.availableSourceAccounts().find((a) => a.id === this.editingTx!.account_id) ?? null)
      : this.prefill?.account_id != null
        ? (this.availableSourceAccounts().find((a) => a.id === this.prefill!.account_id) ?? null)
        : null;

  private readonly initialDestinationAccount: AccountResponse | null =
    this.editingTx?.destination_account_id != null
      ? (this.availableSourceAccounts().find(
          (a) => a.id === this.editingTx!.destination_account_id,
        ) ?? null)
      : null;

  private readonly initialCategorySelection = this.resolveInitialCategory(
    this.editingTx?.category_id ?? this.prefill?.category_id ?? null,
  );

  private readonly initialFeeCategorySelection = this.resolveDefaultFeeCategory();

  protected readonly selectedType = signal<TransactionType>(
    this.editingTx?.transaction_type ?? this.prefill?.transaction_type ?? 'expense',
  );
  protected readonly selectedAccountId = signal<number | null>(
    this.initialSourceAccount?.id ?? null,
  );
  protected readonly accountSearch = signal<string>('');
  protected readonly destinationSearch = signal<string>('');
  protected readonly selectedParentCategoryId = signal<number | null>(
    this.initialCategorySelection.parentId,
  );
  protected readonly includeFee = signal<boolean>(false);
  protected readonly selectedFeeParentId = signal<number | null>(
    this.initialFeeCategorySelection.parentId,
  );

  protected readonly isTransfer = computed(() => this.selectedType() === 'transfer');

  protected readonly selectedAccount = computed(
    () => this.data.accounts.find((a) => a.id === this.selectedAccountId()) ?? null,
  );
  protected readonly selectedCurrencySymbol = computed(() => {
    const acct = this.selectedAccount();
    return acct ? CURRENCY_SYMBOLS[acct.currency] : null;
  });

  protected readonly filteredSourceAccounts = computed(() => {
    const query = this.accountSearch();
    return this.availableSourceAccounts().filter((a) => matchesAccountQuery(a, query));
  });

  protected readonly destinationAccounts = computed(() => {
    const sourceId = this.selectedAccountId();
    const source = this.data.accounts.find((a) => a.id === sourceId);
    if (!source) {
      return [];
    }
    return this.availableSourceAccounts().filter(
      (a) => a.id !== sourceId && a.currency === source.currency,
    );
  });

  protected readonly filteredDestinationAccounts = computed(() => {
    const query = this.destinationSearch();
    return this.destinationAccounts().filter((a) => matchesAccountQuery(a, query));
  });

  protected readonly level2Categories = computed<CategoryResponse[]>(() => {
    const type = this.selectedType();
    if (type === 'transfer') {
      return [];
    }
    return this.data.categories
      .filter((cat) => cat.category_type === type && cat.parent_id === null)
      .sort((a, b) => a.name.localeCompare(b.name));
  });

  protected readonly level3Categories = computed<CategoryResponse[]>(() => {
    const type = this.selectedType();
    const parentId = this.selectedParentCategoryId();
    if (type === 'transfer' || parentId === null) {
      return [];
    }
    return this.data.categories
      .filter((cat) => cat.category_type === type && cat.parent_id === parentId)
      .sort((a, b) => a.name.localeCompare(b.name));
  });

  protected readonly expenseLevel2Categories = computed<CategoryResponse[]>(() =>
    this.data.categories
      .filter((cat) => cat.category_type === 'expense' && cat.parent_id === null)
      .sort((a, b) => a.name.localeCompare(b.name)),
  );

  protected readonly feeLevel3Categories = computed<CategoryResponse[]>(() => {
    const parentId = this.selectedFeeParentId();
    if (parentId === null) {
      return [];
    }
    return this.data.categories
      .filter((cat) => cat.category_type === 'expense' && cat.parent_id === parentId)
      .sort((a, b) => a.name.localeCompare(b.name));
  });

  protected readonly displayAccount = (value: AccountResponse | string | null): string => {
    if (isAccountObject(value)) {
      return `${value.name} (${value.currency})`;
    }
    return value ?? '';
  };

  protected readonly form = this.fb.group({
    transaction_type: [
      this.editingTx?.transaction_type ?? this.prefill?.transaction_type ?? 'expense',
      [Validators.required],
    ],
    status: [this.editingTx?.status ?? this.prefill?.status ?? 'cleared', [Validators.required]],
    transaction_date: [
      this.editingTx
        ? parseIsoToLocalDate(this.editingTx.transaction_date)
        : this.prefill?.transaction_date
          ? parseIsoToLocalDate(this.prefill.transaction_date)
          : new Date(),
      [Validators.required],
    ],
    amount: [
      this.editingTx?.amount ?? this.prefill?.amount ?? '',
      [Validators.required, nonBlankValidator, positiveAmountValidator],
    ],
    account: [
      this.initialSourceAccount as AccountResponse | string | null,
      [selectedAccountValidator],
    ],
    destination_account: [this.initialDestinationAccount as AccountResponse | string | null],
    parent_category_id: [this.initialCategorySelection.parentId],
    subcategory_id: [this.initialCategorySelection.subcategoryId],
    include_fee: [false],
    fee_amount: [''],
    fee_parent_category_id: [this.initialFeeCategorySelection.parentId],
    fee_subcategory_id: [this.initialFeeCategorySelection.subcategoryId],
    payee: [
      this.editingTx?.payee ?? this.prefill?.payee ?? '',
      [Validators.required, nonBlankValidator, Validators.maxLength(150)],
    ],
    notes: [this.editingTx?.notes ?? this.prefill?.notes ?? '', [Validators.maxLength(500)]],
  });

  constructor() {
    this.syncDestinationValidator(this.selectedType());
    this.syncSubcategoryDisabledState();
    this.syncFeeValidators();
    this.syncFeeSubcategoryDisabledState();

    this.form.controls.transaction_type.valueChanges.subscribe((type) => {
      if (!type) {
        return;
      }
      this.onTypeChanged(type);
    });

    this.form.controls.account.valueChanges.subscribe((value) => {
      if (isAccountObject(value)) {
        this.accountSearch.set('');
        this.selectedAccountId.set(value.id);
        this.validateCurrentDestination();
      } else {
        this.accountSearch.set(value ?? '');
        this.selectedAccountId.set(null);
      }
    });

    this.form.controls.destination_account.valueChanges.subscribe((value) => {
      this.destinationSearch.set(isAccountObject(value) ? '' : (value ?? ''));
    });

    this.form.controls.parent_category_id.valueChanges.subscribe((parentId) => {
      this.selectedParentCategoryId.set(parentId ?? null);
      this.form.controls.subcategory_id.setValue(null, { emitEvent: false });
      this.syncSubcategoryDisabledState();
    });

    this.form.controls.include_fee.valueChanges.subscribe((checked) => {
      this.includeFee.set(Boolean(checked));
      this.syncFeeValidators();
    });

    this.form.controls.fee_parent_category_id.valueChanges.subscribe((parentId) => {
      this.selectedFeeParentId.set(parentId ?? null);
      this.form.controls.fee_subcategory_id.setValue(null, { emitEvent: false });
      this.syncFeeSubcategoryDisabledState();
    });
  }

  protected onCancel(): void {
    this.dialogRef.close();
  }

  protected onSubmit(): void {
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }

    const raw = this.form.getRawValue();
    const type = raw.transaction_type!;
    const sourceAccount = raw.account;
    if (!isAccountObject(sourceAccount) || !raw.transaction_date) {
      this.form.markAllAsTouched();
      return;
    }
    const destinationAccount =
      type === 'transfer' && isAccountObject(raw.destination_account)
        ? raw.destination_account
        : null;
    if (type === 'transfer' && destinationAccount === null) {
      this.form.controls.destination_account.markAsTouched();
      return;
    }

    const categoryId =
      type === 'transfer' ? null : (raw.subcategory_id ?? raw.parent_category_id ?? null);
    const transactionDate = formatLocalDateToIso(raw.transaction_date);
    const payee = raw.payee!.trim();
    const notes = raw.notes?.trim() || null;

    if (this.editingTx) {
      const payload: TransactionUpdateRequest = {
        transaction_type: type,
        account_id: sourceAccount.id,
        destination_account_id: destinationAccount?.id ?? null,
        category_id: categoryId,
        transaction_date: transactionDate,
        amount: raw.amount!.trim(),
        status: raw.status!,
        payee,
        notes,
      };
      this.dialogRef.close({ mode: 'edit', transactionId: this.editingTx.id, payload });
      return;
    }

    const payload: TransactionCreateRequest = {
      transaction_type: type,
      account_id: sourceAccount.id,
      destination_account_id: destinationAccount?.id ?? null,
      category_id: categoryId,
      transaction_date: transactionDate,
      amount: raw.amount!.trim(),
      status: raw.status!,
      payee,
      notes,
    };

    let feeExpensePayload: TransactionCreateRequest | undefined;
    if (type === 'transfer' && raw.include_fee && raw.fee_amount?.trim()) {
      feeExpensePayload = {
        transaction_type: 'expense',
        account_id: sourceAccount.id,
        destination_account_id: null,
        category_id: raw.fee_subcategory_id ?? raw.fee_parent_category_id ?? null,
        transaction_date: transactionDate,
        amount: raw.fee_amount.trim(),
        status: raw.status!,
        payee: `${payee} (Fee / Interest)`.slice(0, 150),
        notes,
      };
    }

    this.dialogRef.close({ mode: 'create', payload, feeExpensePayload });
  }

  private resolveInitialCategory(categoryId: number | null): {
    parentId: number | null;
    subcategoryId: number | null;
  } {
    if (categoryId === null) {
      return { parentId: null, subcategoryId: null };
    }
    const cat = this.data.categories.find((c) => c.id === categoryId);
    if (!cat) {
      return { parentId: null, subcategoryId: null };
    }
    if (cat.parent_id !== null) {
      return { parentId: cat.parent_id, subcategoryId: cat.id };
    }
    return { parentId: cat.id, subcategoryId: null };
  }

  private resolveDefaultFeeCategory(): {
    parentId: number | null;
    subcategoryId: number | null;
  } {
    const expenseCats = this.data.categories.filter((c) => c.category_type === 'expense');
    const preferredSub =
      expenseCats.find((c) => c.parent_id !== null && c.name.toLowerCase() === 'loan interest') ??
      expenseCats.find((c) => c.parent_id !== null && c.name.toLowerCase() === 'bank fees');
    if (preferredSub && preferredSub.parent_id !== null) {
      return { parentId: preferredSub.parent_id, subcategoryId: preferredSub.id };
    }
    const parent = expenseCats.find(
      (c) => c.parent_id === null && c.name.toLowerCase() === 'financial & fees',
    );
    return { parentId: parent?.id ?? null, subcategoryId: null };
  }

  private onTypeChanged(type: TransactionType): void {
    this.selectedType.set(type);
    this.syncDestinationValidator(type);
    this.syncFeeValidators();

    if (type === 'transfer') {
      this.selectedParentCategoryId.set(null);
      this.form.controls.parent_category_id.setValue(null, { emitEvent: false });
      this.form.controls.subcategory_id.setValue(null, { emitEvent: false });
      this.syncSubcategoryDisabledState();
      this.validateCurrentDestination();
      return;
    }

    this.form.controls.destination_account.setValue(null, { emitEvent: false });
    this.destinationSearch.set('');

    const currentParentId = this.form.controls.parent_category_id.value;
    if (
      currentParentId !== null &&
      !this.level2Categories().some((c) => c.id === currentParentId)
    ) {
      this.selectedParentCategoryId.set(null);
      this.form.controls.parent_category_id.setValue(null, { emitEvent: false });
      this.form.controls.subcategory_id.setValue(null, { emitEvent: false });
    }
    this.syncSubcategoryDisabledState();
  }

  private validateCurrentDestination(): void {
    if (this.selectedType() !== 'transfer') {
      return;
    }
    const dest = this.form.controls.destination_account.value;
    if (isAccountObject(dest)) {
      const validIds = new Set(this.destinationAccounts().map((a) => a.id));
      if (!validIds.has(dest.id)) {
        this.form.controls.destination_account.setValue(null);
      }
    }
  }

  private syncDestinationValidator(type: TransactionType): void {
    const destCtrl = this.form.controls.destination_account;
    if (type === 'transfer') {
      destCtrl.setValidators([selectedAccountValidator]);
    } else {
      destCtrl.clearValidators();
    }
    destCtrl.updateValueAndValidity({ emitEvent: false });
  }

  private syncFeeValidators(): void {
    const feeCtrl = this.form.controls.fee_amount;
    if (!this.isEditMode && this.selectedType() === 'transfer' && this.includeFee()) {
      feeCtrl.setValidators([Validators.required, nonBlankValidator, positiveAmountValidator]);
    } else {
      feeCtrl.clearValidators();
    }
    feeCtrl.updateValueAndValidity({ emitEvent: false });
  }

  private syncSubcategoryDisabledState(): void {
    const subCtrl = this.form.controls.subcategory_id;
    const shouldDisable =
      this.selectedType() === 'transfer' ||
      this.selectedParentCategoryId() === null ||
      this.level3Categories().length === 0;
    if (shouldDisable && subCtrl.enabled) {
      subCtrl.disable({ emitEvent: false });
    } else if (!shouldDisable && subCtrl.disabled) {
      subCtrl.enable({ emitEvent: false });
    }
  }

  private syncFeeSubcategoryDisabledState(): void {
    const subCtrl = this.form.controls.fee_subcategory_id;
    const shouldDisable =
      this.selectedFeeParentId() === null || this.feeLevel3Categories().length === 0;
    if (shouldDisable && subCtrl.enabled) {
      subCtrl.disable({ emitEvent: false });
    } else if (!shouldDisable && subCtrl.disabled) {
      subCtrl.enable({ emitEvent: false });
    }
  }
}
