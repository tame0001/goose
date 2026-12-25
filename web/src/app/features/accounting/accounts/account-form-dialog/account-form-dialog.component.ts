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
import { MatIconModule } from '@angular/material/icon';
import {
  ACCOUNT_TYPE_OPTIONS,
  AccountCreateRequest,
  AccountResponse,
  AccountType,
  AccountUpdateRequest,
  CURRENCY_OPTIONS,
  CURRENCY_SYMBOLS,
  Currency,
  LIABILITY_ACCOUNT_TYPES,
} from '../../../../core/models/accounting.model';

export interface AccountFormDialogData {
  account?: AccountResponse;
}

export type AccountFormDialogResult =
  | { mode: 'create'; payload: AccountCreateRequest }
  | { mode: 'edit'; accountId: number; payload: AccountUpdateRequest }
  | { mode: 'deactivate'; accountId: number }
  | { mode: 'reactivate'; accountId: number };

function nonBlankValidator(control: AbstractControl): ValidationErrors | null {
  const value = control.value;
  if (typeof value === 'string' && value.length > 0 && value.trim().length === 0) {
    return { required: true };
  }
  return null;
}

function optionalLast4Validator(control: AbstractControl): ValidationErrors | null {
  const value = typeof control.value === 'string' ? control.value.trim() : '';
  if (!value) {
    return null;
  }
  return /^\d{4}$/.test(value) ? null : { last4: true };
}

function optionalNonNegativeAmount(control: AbstractControl): ValidationErrors | null {
  const value = typeof control.value === 'string' ? control.value.trim() : '';
  if (!value) {
    return null;
  }
  return /^\d+(\.\d{1,2})?$/.test(value) ? null : { amount: true };
}

@Component({
  selector: 'app-account-form-dialog',
  imports: [
    ReactiveFormsModule,
    MatDialogModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
    MatButtonModule,
    MatIconModule,
  ],
  templateUrl: './account-form-dialog.component.html',
  styleUrl: './account-form-dialog.component.scss',
})
export class AccountFormDialogComponent {
  private readonly fb = inject(FormBuilder);
  private readonly dialogRef = inject(
    MatDialogRef<AccountFormDialogComponent, AccountFormDialogResult>,
  );
  protected readonly data = inject<AccountFormDialogData | null>(MAT_DIALOG_DATA, {
    optional: true,
  });

  protected readonly editingAccount = this.data?.account ?? null;
  protected readonly isEditMode = this.editingAccount !== null;
  protected readonly accountTypeOptions = ACCOUNT_TYPE_OPTIONS;
  protected readonly currencyOptions = CURRENCY_OPTIONS;

  protected readonly form = this.fb.group({
    name: [
      this.editingAccount?.name ?? '',
      [Validators.required, nonBlankValidator, Validators.maxLength(100)],
    ],
    account_type: [
      {
        value: (this.editingAccount?.account_type ?? 'checking') as AccountType,
        disabled: this.isEditMode,
      },
      [Validators.required],
    ],
    currency: [
      {
        value: (this.editingAccount?.currency ?? 'USD') as Currency,
        disabled: this.isEditMode,
      },
      [Validators.required],
    ],
    institution_name: [this.editingAccount?.institution_name ?? '', [Validators.maxLength(100)]],
    account_number_last4: [
      this.editingAccount?.account_number_last4 ?? '',
      [optionalLast4Validator],
    ],
    initial_balance: [
      {
        value: this.editingAccount?.initial_balance ?? '0.00',
        disabled: this.isEditMode,
      },
      [Validators.required, Validators.pattern(/^-?\d+(\.\d{1,2})?$/)],
    ],
    safety_buffer: [
      this.editingAccount?.safety_buffer ?? '0.00',
      [Validators.required, Validators.pattern(/^\d+(\.\d{1,2})?$/)],
    ],
    target_balance: [this.editingAccount?.target_balance ?? '', [optionalNonNegativeAmount]],
    warning_threshold: [this.editingAccount?.warning_threshold ?? '', [optionalNonNegativeAmount]],
    notes: [this.editingAccount?.notes ?? '', [Validators.maxLength(500)]],
  });

  protected readonly selectedAccountType = signal<AccountType>(
    (this.editingAccount?.account_type ?? 'checking') as AccountType,
  );
  protected readonly selectedCurrency = signal<Currency>(
    (this.editingAccount?.currency ?? 'USD') as Currency,
  );
  protected readonly initialBalanceUnlocked = signal<boolean>(false);

  protected readonly currencySymbol = computed(() => CURRENCY_SYMBOLS[this.selectedCurrency()]);
  protected readonly isCash = computed(() => this.selectedAccountType() === 'cash');
  protected readonly isChecking = computed(() => this.selectedAccountType() === 'checking');
  protected readonly isSavings = computed(() => this.selectedAccountType() === 'savings');
  protected readonly isCreditCard = computed(() => this.selectedAccountType() === 'credit_card');
  protected readonly isLiability = computed(() =>
    LIABILITY_ACCOUNT_TYPES.has(this.selectedAccountType()),
  );

  constructor() {
    this.form.controls.account_type.valueChanges.subscribe((acctType) => {
      if (acctType) {
        this.selectedAccountType.set(acctType);
      }
    });
    this.form.controls.currency.valueChanges.subscribe((curr) => {
      if (curr) {
        this.selectedCurrency.set(curr);
      }
    });
  }

  onCancel(): void {
    this.dialogRef.close();
  }

  onDeactivate(): void {
    if (!this.editingAccount) {
      return;
    }
    this.dialogRef.close({ mode: 'deactivate', accountId: this.editingAccount.id });
  }

  onReactivate(): void {
    if (!this.editingAccount) {
      return;
    }
    this.dialogRef.close({ mode: 'reactivate', accountId: this.editingAccount.id });
  }

  toggleInitialBalanceLock(): void {
    if (!this.editingAccount) {
      return;
    }
    const nextUnlocked = !this.initialBalanceUnlocked();
    this.initialBalanceUnlocked.set(nextUnlocked);
    const ctrl = this.form.controls.initial_balance;
    if (nextUnlocked) {
      ctrl.enable();
    } else {
      ctrl.setValue(this.editingAccount.initial_balance);
      ctrl.disable();
    }
  }

  onSubmit(): void {
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }

    const raw = this.form.getRawValue();
    const acctType = raw.account_type!;
    const institution = acctType === 'cash' ? null : raw.institution_name?.trim() || null;
    const last4 = acctType === 'cash' ? null : raw.account_number_last4?.trim() || null;
    const safetyBuffer = acctType === 'checking' ? (raw.safety_buffer ?? '0.00').trim() : '0.00';
    const targetRaw = raw.target_balance?.trim() ?? '';
    const targetBalance = acctType === 'savings' && targetRaw ? targetRaw : null;
    const warningRaw = raw.warning_threshold?.trim() ?? '';
    const warningThreshold = acctType === 'credit_card' && warningRaw ? warningRaw : null;
    const notes = raw.notes?.trim() || null;

    if (this.editingAccount) {
      const payload: AccountUpdateRequest = {
        name: raw.name!.trim(),
        institution_name: institution,
        account_number_last4: last4,
        safety_buffer: safetyBuffer,
        target_balance: targetBalance,
        warning_threshold: warningThreshold,
        notes,
      };
      if (this.initialBalanceUnlocked()) {
        payload.initial_balance = (raw.initial_balance ?? '0.00').trim();
      }
      this.dialogRef.close({ mode: 'edit', accountId: this.editingAccount.id, payload });
      return;
    }

    const payload: AccountCreateRequest = {
      name: raw.name!.trim(),
      account_type: acctType,
      currency: raw.currency!,
      institution_name: institution,
      account_number_last4: last4,
      initial_balance: (raw.initial_balance ?? '0.00').trim(),
      safety_buffer: safetyBuffer,
      target_balance: targetBalance,
      warning_threshold: warningThreshold,
      notes,
    };
    this.dialogRef.close({ mode: 'create', payload });
  }
}
