import { DatePipe, DecimalPipe } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import {
  AbstractControl,
  FormBuilder,
  ReactiveFormsModule,
  ValidationErrors,
  Validators,
} from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatDatepickerModule } from '@angular/material/datepicker';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatSelectModule } from '@angular/material/select';
import {
  AccountInterestRateResponse,
  AccountResponse,
  INTEREST_PAYOUT_CYCLE_OPTIONS,
  InterestPayoutCycle,
} from '../../../../core/models/accounting.model';
import { AccountingService } from '../../../../core/services/accounting.service';

export interface InterestRateDialogData {
  account: AccountResponse;
}

export interface InterestRateDialogResult {
  action: 'close' | 'record_interest';
  changed: boolean;
}

function rateValidator(control: AbstractControl): ValidationErrors | null {
  const raw = typeof control.value === 'string' ? control.value.trim() : '';
  if (!raw) {
    return { required: true };
  }
  return /^\d+(\.\d{1,3})?$/.test(raw) ? null : { rate: true };
}

function optionalDayValidator(control: AbstractControl): ValidationErrors | null {
  const value = typeof control.value === 'string' ? control.value.trim() : '';
  if (!value) {
    return null;
  }
  if (!/^\d+$/.test(value)) {
    return { day: true };
  }
  const num = Number(value);
  return num >= 1 && num <= 31 ? null : { day: true };
}

function formatLocalDateToIso(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const d = String(date.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

@Component({
  selector: 'app-interest-rate-dialog',
  imports: [
    DatePipe,
    DecimalPipe,
    ReactiveFormsModule,
    MatButtonModule,
    MatDatepickerModule,
    MatDialogModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatProgressSpinnerModule,
    MatSelectModule,
  ],
  templateUrl: './interest-rate-dialog.component.html',
  styleUrl: './interest-rate-dialog.component.scss',
})
export class InterestRateDialogComponent implements OnInit {
  private readonly fb = inject(FormBuilder);
  private readonly accountingService = inject(AccountingService);
  private readonly dialogRef = inject(
    MatDialogRef<InterestRateDialogComponent, InterestRateDialogResult>,
  );
  protected readonly data = inject<InterestRateDialogData>(MAT_DIALOG_DATA);

  protected readonly account = this.data.account;
  protected readonly isDebt = this.account.account_type === 'loan';
  protected readonly interestCycleOptions = INTEREST_PAYOUT_CYCLE_OPTIONS;

  protected readonly rates = signal<AccountInterestRateResponse[]>([]);
  protected readonly loading = signal(false);
  protected readonly saving = signal(false);
  protected readonly savingSchedule = signal(false);
  protected readonly scheduleSaved = signal(false);
  protected readonly errorMessage = signal<string | null>(null);
  private readonly todayIso = formatLocalDateToIso(new Date());
  private changed = false;

  protected readonly scheduleForm = this.fb.group({
    interest_payout_cycle: [
      (this.account.interest_payout_cycle ?? null) as InterestPayoutCycle | null,
    ],
    interest_payout_day: [
      this.account.interest_payout_day != null ? String(this.account.interest_payout_day) : '',
      [optionalDayValidator],
    ],
  });

  protected readonly form = this.fb.group({
    effective_date: [new Date(), [Validators.required]],
    annual_rate_pct: ['', [rateValidator]],
    notes: ['', [Validators.maxLength(250)]],
  });

  ngOnInit(): void {
    this.loadRates();
  }

  protected activeRateId(): number | null {
    const active = this.rates().find((row) => row.effective_date <= this.todayIso);
    return active?.id ?? null;
  }

  protected onSaveSchedule(): void {
    if (this.scheduleForm.invalid) {
      this.scheduleForm.markAllAsTouched();
      return;
    }
    const raw = this.scheduleForm.getRawValue();
    const dayTrimmed = raw.interest_payout_day?.trim() ?? '';
    const payoutDay = dayTrimmed ? Number(dayTrimmed) : null;

    this.savingSchedule.set(true);
    this.scheduleSaved.set(false);
    this.errorMessage.set(null);

    this.accountingService
      .updateAccount(this.account.id, {
        interest_payout_cycle: raw.interest_payout_cycle ?? null,
        interest_payout_day: payoutDay,
      })
      .subscribe({
        next: () => {
          this.changed = true;
          this.savingSchedule.set(false);
          this.scheduleSaved.set(true);
        },
        error: (err) => {
          this.savingSchedule.set(false);
          this.errorMessage.set(
            err?.error?.detail || err?.message || 'Failed to save payout schedule.',
          );
        },
      });
  }

  protected onSaveRate(): void {
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const raw = this.form.getRawValue();
    if (!raw.effective_date) {
      return;
    }
    this.saving.set(true);
    this.errorMessage.set(null);

    this.accountingService
      .upsertAccountInterestRate(this.account.id, {
        effective_date: formatLocalDateToIso(raw.effective_date),
        annual_rate_pct: raw.annual_rate_pct!.trim(),
        notes: raw.notes?.trim() || null,
      })
      .subscribe({
        next: () => {
          this.changed = true;
          this.saving.set(false);
          this.form.patchValue({ annual_rate_pct: '', notes: '' });
          this.form.controls.annual_rate_pct.markAsUntouched();
          this.loadRates();
        },
        error: (err) => {
          this.saving.set(false);
          this.errorMessage.set(
            err?.error?.detail || err?.message || 'Failed to save interest rate.',
          );
        },
      });
  }

  protected onDeleteRate(rate: AccountInterestRateResponse): void {
    this.errorMessage.set(null);
    this.accountingService.deleteAccountInterestRate(this.account.id, rate.id).subscribe({
      next: () => {
        this.changed = true;
        this.loadRates();
      },
      error: (err) => {
        this.errorMessage.set(
          err?.error?.detail || err?.message || 'Failed to delete interest rate.',
        );
      },
    });
  }

  protected onRecordInterest(): void {
    this.dialogRef.close({ action: 'record_interest', changed: this.changed });
  }

  protected onClose(): void {
    this.dialogRef.close({ action: 'close', changed: this.changed });
  }

  private loadRates(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    this.accountingService.getAccountInterestRates(this.account.id).subscribe({
      next: (rows) => {
        this.rates.set(rows);
        this.loading.set(false);
      },
      error: (err) => {
        this.loading.set(false);
        this.errorMessage.set(
          err?.error?.detail || err?.message || 'Unable to load interest rate history.',
        );
      },
    });
  }
}
