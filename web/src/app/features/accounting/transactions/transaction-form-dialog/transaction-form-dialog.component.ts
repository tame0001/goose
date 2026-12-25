import { Component, computed, inject, signal } from '@angular/core';
import {
  AbstractControl,
  FormBuilder,
  ReactiveFormsModule,
  ValidationErrors,
  Validators,
} from '@angular/forms';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { MatButtonModule } from '@angular/material/button';
import {
  AccountResponse,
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
}

export type TransactionFormDialogResult =
  | { mode: 'create'; payload: TransactionCreateRequest }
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

function todayIsoDate(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

@Component({
  selector: 'app-transaction-form-dialog',
  imports: [
    ReactiveFormsModule,
    MatDialogModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
    MatButtonModule,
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

  private readonly defaultAccountId =
    this.editingTx?.account_id ?? this.availableSourceAccounts()[0]?.id ?? null;

  protected readonly selectedType = signal<TransactionType>(
    this.editingTx?.transaction_type ?? 'expense',
  );
  protected readonly selectedAccountId = signal<number | null>(this.defaultAccountId);

  protected readonly isTransfer = computed(() => this.selectedType() === 'transfer');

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

  protected readonly groupedCategories = computed(() => {
    const type = this.selectedType();
    if (type === 'transfer') {
      return [];
    }
    const matching = this.data.categories.filter((cat) => cat.category_type === type);
    const parentIds = new Set(matching.filter((c) => c.parent_id === null).map((c) => c.id));
    const childrenByParent = new Map<number, CategoryResponse[]>();
    const orphans: CategoryResponse[] = [];

    for (const cat of matching) {
      if (cat.parent_id === null) {
        continue;
      }
      if (parentIds.has(cat.parent_id)) {
        const list = childrenByParent.get(cat.parent_id) ?? [];
        list.push(cat);
        childrenByParent.set(cat.parent_id, list);
      } else {
        orphans.push(cat);
      }
    }

    const groups = matching
      .filter((c) => c.parent_id === null)
      .sort((a, b) => a.name.localeCompare(b.name))
      .map((parent) => ({
        parent,
        children: (childrenByParent.get(parent.id) ?? []).sort((a, b) =>
          a.name.localeCompare(b.name),
        ),
      }));

    if (orphans.length > 0) {
      for (const orphan of orphans.sort((a, b) => a.name.localeCompare(b.name))) {
        groups.push({ parent: orphan, children: [] });
      }
    }

    return groups;
  });

  private readonly validCategoryIds = computed(() => {
    const ids = new Set<number>();
    for (const group of this.groupedCategories()) {
      ids.add(group.parent.id);
      for (const child of group.children) {
        ids.add(child.id);
      }
    }
    return ids;
  });

  protected readonly form = this.fb.group({
    transaction_type: [this.editingTx?.transaction_type ?? 'expense', [Validators.required]],
    account_id: [this.defaultAccountId, [Validators.required]],
    destination_account_id: [this.editingTx?.destination_account_id ?? null],
    category_id: [this.editingTx?.category_id ?? null],
    transaction_date: [this.editingTx?.transaction_date ?? todayIsoDate(), [Validators.required]],
    amount: [
      this.editingTx?.amount ?? '',
      [Validators.required, nonBlankValidator, positiveAmountValidator],
    ],
    status: [this.editingTx?.status ?? 'cleared', [Validators.required]],
    payee: [
      this.editingTx?.payee ?? '',
      [Validators.required, nonBlankValidator, Validators.maxLength(150)],
    ],
    notes: [this.editingTx?.notes ?? '', [Validators.maxLength(500)]],
  });

  constructor() {
    this.syncDestinationValidator(this.selectedType());

    this.form.controls.transaction_type.valueChanges.subscribe((type) => {
      if (!type) {
        return;
      }
      this.onTypeChanged(type);
    });

    this.form.controls.account_id.valueChanges.subscribe((accountId) => {
      this.selectedAccountId.set(accountId);
      if (this.selectedType() === 'transfer') {
        const destId = this.form.controls.destination_account_id.value;
        const validIds = new Set(this.destinationAccounts().map((a) => a.id));
        if (destId !== null && !validIds.has(destId)) {
          this.form.controls.destination_account_id.setValue(null);
        }
      }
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
    const notes = raw.notes?.trim() || null;

    if (this.editingTx) {
      const payload: TransactionUpdateRequest = {
        transaction_type: type,
        account_id: raw.account_id!,
        destination_account_id: type === 'transfer' ? raw.destination_account_id : null,
        category_id: type === 'transfer' ? null : raw.category_id,
        transaction_date: raw.transaction_date!,
        amount: raw.amount!.trim(),
        status: raw.status!,
        payee: raw.payee!.trim(),
        notes,
      };
      this.dialogRef.close({ mode: 'edit', transactionId: this.editingTx.id, payload });
      return;
    }

    const payload: TransactionCreateRequest = {
      transaction_type: type,
      account_id: raw.account_id!,
      destination_account_id: type === 'transfer' ? raw.destination_account_id : null,
      category_id: type === 'transfer' ? null : raw.category_id,
      transaction_date: raw.transaction_date!,
      amount: raw.amount!.trim(),
      status: raw.status!,
      payee: raw.payee!.trim(),
      notes,
    };
    this.dialogRef.close({ mode: 'create', payload });
  }

  private onTypeChanged(type: TransactionType): void {
    this.selectedType.set(type);
    this.syncDestinationValidator(type);

    if (type === 'transfer') {
      this.form.controls.category_id.setValue(null);
      return;
    }

    this.form.controls.destination_account_id.setValue(null);
    const currentCatId = this.form.controls.category_id.value;
    if (currentCatId !== null) {
      if (!this.validCategoryIds().has(currentCatId)) {
        this.form.controls.category_id.setValue(null);
      }
    }
  }

  private syncDestinationValidator(type: TransactionType): void {
    const destCtrl = this.form.controls.destination_account_id;
    if (type === 'transfer') {
      destCtrl.setValidators([Validators.required]);
    } else {
      destCtrl.clearValidators();
    }
    destCtrl.updateValueAndValidity({ emitEvent: false });
  }
}
