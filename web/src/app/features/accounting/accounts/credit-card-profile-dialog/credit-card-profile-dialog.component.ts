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
import {
  AccountResponse,
  CreditCardProfileUpsertRequest,
  PAYMENT_STRATEGY_OPTIONS,
  PaymentStrategy,
} from '../../../../core/models/accounting.model';

export interface CreditCardProfileDialogData {
  card: AccountResponse;
  depositoryAccounts: AccountResponse[];
}

function optionalNonNegativeAmount(control: AbstractControl): ValidationErrors | null {
  const raw = typeof control.value === 'string' ? control.value.trim() : '';
  if (!raw) {
    return null;
  }
  return /^\d+(\.\d{1,2})?$/.test(raw) ? null : { amount: true };
}

function optionalPositiveAmount(control: AbstractControl): ValidationErrors | null {
  const raw = typeof control.value === 'string' ? control.value.trim() : '';
  if (!raw) {
    return null;
  }
  if (!/^\d+(\.\d{1,2})?$/.test(raw) || Number(raw) < 0.01) {
    return { positiveAmount: true };
  }
  return null;
}

@Component({
  selector: 'app-credit-card-profile-dialog',
  imports: [
    ReactiveFormsModule,
    MatDialogModule,
    MatButtonModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
  ],
  templateUrl: './credit-card-profile-dialog.component.html',
  styleUrl: './credit-card-profile-dialog.component.scss',
})
export class CreditCardProfileDialogComponent {
  private readonly fb = inject(FormBuilder);
  private readonly dialogRef = inject(
    MatDialogRef<CreditCardProfileDialogComponent, CreditCardProfileUpsertRequest>,
  );
  protected readonly data = inject<CreditCardProfileDialogData>(MAT_DIALOG_DATA);

  private readonly existing = this.data.card.credit_card_profile ?? null;
  protected readonly strategyOptions = PAYMENT_STRATEGY_OPTIONS;

  protected readonly matchingPaymentAccounts = computed(() =>
    this.data.depositoryAccounts.filter(
      (acct) => acct.is_active && acct.currency === this.data.card.currency,
    ),
  );

  protected readonly selectedStrategy = signal<PaymentStrategy>(
    this.existing?.payment_strategy ?? 'full_statement',
  );

  protected readonly form = this.fb.group({
    statement_close_day: [
      this.existing?.statement_close_day ?? 15,
      [Validators.required, Validators.min(1), Validators.max(31)],
    ],
    payment_due_day: [
      this.existing?.payment_due_day ?? 10,
      [Validators.required, Validators.min(1), Validators.max(31)],
    ],
    payment_account_id: [this.existing?.payment_account_id ?? null],
    credit_limit: [this.existing?.credit_limit ?? '', [optionalNonNegativeAmount]],
    apr_percentage: [this.existing?.apr_percentage ?? '', [optionalNonNegativeAmount]],
    payment_strategy: [
      (this.existing?.payment_strategy ?? 'full_statement') as PaymentStrategy,
      [Validators.required],
    ],
    fixed_payment_amount: [this.existing?.fixed_payment_amount ?? '', [optionalPositiveAmount]],
    min_payment_pct: [
      this.existing?.min_payment_pct ?? '2.00',
      [Validators.required, Validators.pattern(/^\d+(\.\d{1,2})?$/)],
    ],
    min_payment_floor: [
      this.existing?.min_payment_floor ?? '25.00',
      [Validators.required, Validators.pattern(/^\d+(\.\d{1,2})?$/)],
    ],
  });

  constructor() {
    this.syncFixedValidator(this.selectedStrategy());
    this.form.controls.payment_strategy.valueChanges.subscribe((strategy) => {
      if (!strategy) {
        return;
      }
      this.selectedStrategy.set(strategy);
      this.syncFixedValidator(strategy);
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
    const strategy = raw.payment_strategy!;
    const payload: CreditCardProfileUpsertRequest = {
      payment_account_id: raw.payment_account_id ?? null,
      statement_close_day: Number(raw.statement_close_day),
      payment_due_day: Number(raw.payment_due_day),
      credit_limit: raw.credit_limit?.trim() || null,
      apr_percentage: raw.apr_percentage?.trim() || null,
      payment_strategy: strategy,
      fixed_payment_amount:
        strategy === 'fixed_amount' ? raw.fixed_payment_amount?.trim() || null : null,
      min_payment_pct: raw.min_payment_pct!.trim(),
      min_payment_floor: raw.min_payment_floor!.trim(),
    };
    this.dialogRef.close(payload);
  }

  private syncFixedValidator(strategy: PaymentStrategy): void {
    const fixedCtrl = this.form.controls.fixed_payment_amount;
    if (strategy === 'fixed_amount') {
      fixedCtrl.setValidators([Validators.required, optionalPositiveAmount]);
    } else {
      fixedCtrl.setValidators([optionalPositiveAmount]);
    }
    fixedCtrl.updateValueAndValidity({ emitEvent: false });
  }
}
