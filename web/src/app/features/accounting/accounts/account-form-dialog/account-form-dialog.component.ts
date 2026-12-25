import { Component, inject } from '@angular/core';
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
  Currency,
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
      this.editingAccount?.initial_balance ?? '0.00',
      [Validators.required, Validators.pattern(/^-?\d+(\.\d{1,2})?$/)],
    ],
    safety_buffer: [
      this.editingAccount?.safety_buffer ?? '0.00',
      [Validators.required, Validators.pattern(/^\d+(\.\d{1,2})?$/)],
    ],
  });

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

  onSubmit(): void {
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }

    const raw = this.form.getRawValue();
    const institution = raw.institution_name?.trim() || null;
    const last4 = raw.account_number_last4?.trim() || null;
    const safetyBuffer = (raw.safety_buffer ?? '0.00').trim();

    if (this.editingAccount) {
      const payload: AccountUpdateRequest = {
        name: raw.name!.trim(),
        institution_name: institution,
        account_number_last4: last4,
        initial_balance: (raw.initial_balance ?? '0.00').trim(),
        safety_buffer: safetyBuffer,
      };
      this.dialogRef.close({ mode: 'edit', accountId: this.editingAccount.id, payload });
      return;
    }

    const payload: AccountCreateRequest = {
      name: raw.name!.trim(),
      account_type: raw.account_type!,
      currency: raw.currency!,
      institution_name: institution,
      account_number_last4: last4,
      initial_balance: (raw.initial_balance ?? '0.00').trim(),
      safety_buffer: safetyBuffer,
    };
    this.dialogRef.close({ mode: 'create', payload });
  }
}
