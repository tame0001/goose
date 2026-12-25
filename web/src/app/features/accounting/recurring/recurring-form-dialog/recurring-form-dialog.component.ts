import { Component, computed, inject, signal } from '@angular/core';
import {
  AbstractControl,
  FormBuilder,
  ReactiveFormsModule,
  ValidationErrors,
  Validators,
} from '@angular/forms';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { MatSlideToggleModule } from '@angular/material/slide-toggle';
import {
  AccountResponse,
  CategoryResponse,
  RECURRENCE_FREQUENCY_OPTIONS,
  RecurrenceFrequency,
  RecurringCreateRequest,
  RecurringResponse,
  RecurringUpdateRequest,
  TransactionType,
} from '../../../../core/models/accounting.model';

export interface RecurringFormDialogData {
  accounts: AccountResponse[];
  categories: CategoryResponse[];
  rule?: RecurringResponse;
}

export type RecurringFormDialogResult =
  | { mode: 'create'; payload: RecurringCreateRequest }
  | { mode: 'edit'; ruleId: number; payload: RecurringUpdateRequest };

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
  selector: 'app-recurring-form-dialog',
  imports: [
    ReactiveFormsModule,
    MatDialogModule,
    MatButtonModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
    MatSlideToggleModule,
  ],
  templateUrl: './recurring-form-dialog.component.html',
  styleUrl: './recurring-form-dialog.component.scss',
})
export class RecurringFormDialogComponent {
  private readonly fb = inject(FormBuilder);
  private readonly dialogRef = inject(
    MatDialogRef<RecurringFormDialogComponent, RecurringFormDialogResult>,
  );
  protected readonly data = inject<RecurringFormDialogData>(MAT_DIALOG_DATA);

  protected readonly editingRule = this.data.rule ?? null;
  protected readonly isEditMode = this.editingRule !== null;
  protected readonly frequencyOptions = RECURRENCE_FREQUENCY_OPTIONS;

  protected readonly typeOptions: { value: TransactionType; label: string }[] = [
    { value: 'expense', label: 'Expense' },
    { value: 'income', label: 'Income' },
    { value: 'transfer', label: 'Transfer' },
  ];

  protected readonly availableSourceAccounts = computed(() =>
    this.data.accounts.filter(
      (account) =>
        account.is_active ||
        (this.editingRule !== null &&
          (account.id === this.editingRule.account_id ||
            account.id === this.editingRule.destination_account_id)),
    ),
  );

  private readonly defaultAccountId =
    this.editingRule?.account_id ?? this.availableSourceAccounts()[0]?.id ?? null;

  protected readonly selectedType = signal<TransactionType>(
    this.editingRule?.transaction_type ?? 'expense',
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
    name: [
      this.editingRule?.name ?? '',
      [Validators.required, nonBlankValidator, Validators.maxLength(150)],
    ],
    transaction_type: [this.editingRule?.transaction_type ?? 'expense', [Validators.required]],
    account_id: [this.defaultAccountId, [Validators.required]],
    destination_account_id: [this.editingRule?.destination_account_id ?? null],
    category_id: [this.editingRule?.category_id ?? null],
    expected_amount: [
      this.editingRule?.expected_amount ?? '',
      [Validators.required, nonBlankValidator, positiveAmountValidator],
    ],
    frequency: [
      (this.editingRule?.frequency ?? 'monthly') as RecurrenceFrequency,
      [Validators.required],
    ],
    start_date: [this.editingRule?.start_date ?? todayIsoDate(), [Validators.required]],
    end_date: [this.editingRule?.end_date ?? ''],
    is_subscription: [this.editingRule?.is_subscription ?? false],
    auto_post: [this.editingRule?.auto_post ?? false],
  });

  constructor() {
    this.syncDestinationValidator(this.selectedType());

    this.form.controls.transaction_type.valueChanges.subscribe((type) => {
      if (!type) {
        return;
      }
      this.selectedType.set(type);
      this.syncDestinationValidator(type);
      if (type === 'transfer') {
        this.form.controls.category_id.setValue(null);
        return;
      }
      this.form.controls.destination_account_id.setValue(null);
      const currentCat = this.form.controls.category_id.value;
      if (currentCat !== null && !this.validCategoryIds().has(currentCat)) {
        this.form.controls.category_id.setValue(null);
      }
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
    const endDate = raw.end_date?.trim() || null;

    if (this.editingRule) {
      const payload: RecurringUpdateRequest = {
        name: raw.name!.trim(),
        transaction_type: type,
        account_id: raw.account_id!,
        destination_account_id: type === 'transfer' ? raw.destination_account_id : null,
        category_id: type === 'transfer' ? null : raw.category_id,
        expected_amount: raw.expected_amount!.trim(),
        frequency: raw.frequency!,
        start_date: raw.start_date!,
        end_date: endDate,
        is_subscription: Boolean(raw.is_subscription),
        auto_post: Boolean(raw.auto_post),
      };
      this.dialogRef.close({ mode: 'edit', ruleId: this.editingRule.id, payload });
      return;
    }

    const payload: RecurringCreateRequest = {
      name: raw.name!.trim(),
      transaction_type: type,
      account_id: raw.account_id!,
      destination_account_id: type === 'transfer' ? raw.destination_account_id : null,
      category_id: type === 'transfer' ? null : raw.category_id,
      expected_amount: raw.expected_amount!.trim(),
      frequency: raw.frequency!,
      start_date: raw.start_date!,
      end_date: endDate,
      is_subscription: Boolean(raw.is_subscription),
      auto_post: Boolean(raw.auto_post),
    };
    this.dialogRef.close({ mode: 'create', payload });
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
