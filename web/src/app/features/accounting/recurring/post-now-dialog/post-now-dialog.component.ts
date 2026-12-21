import { Component, inject } from '@angular/core';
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
  Currency,
  RecurringPostNowRequest,
  TransactionStatus,
} from '../../../../core/models/accounting.model';

export interface PostNowDialogData {
  name: string;
  currency: Currency;
  expectedAmount: string;
  scheduledDate: string;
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
  selector: 'app-post-now-dialog',
  imports: [
    ReactiveFormsModule,
    MatDialogModule,
    MatButtonModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
  ],
  templateUrl: './post-now-dialog.component.html',
  styleUrl: './post-now-dialog.component.scss',
})
export class PostNowDialogComponent {
  private readonly fb = inject(FormBuilder);
  private readonly dialogRef = inject(
    MatDialogRef<PostNowDialogComponent, RecurringPostNowRequest>,
  );
  protected readonly data = inject<PostNowDialogData>(MAT_DIALOG_DATA);

  protected readonly statusOptions: { value: TransactionStatus; label: string }[] = [
    { value: 'cleared', label: 'Cleared' },
    { value: 'pending', label: 'Pending' },
  ];

  protected readonly form = this.fb.group({
    amount_override: [this.data.expectedAmount, [optionalPositiveAmount]],
    transaction_date: [this.data.scheduledDate, [Validators.required]],
    status: ['cleared' as TransactionStatus, [Validators.required]],
    notes: ['', [Validators.maxLength(500)]],
  });

  protected onCancel(): void {
    this.dialogRef.close();
  }

  protected onSubmit(): void {
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const raw = this.form.getRawValue();
    const trimmedAmt = raw.amount_override?.trim() ?? '';
    const payload: RecurringPostNowRequest = {
      amount_override: trimmedAmt && trimmedAmt !== this.data.expectedAmount ? trimmedAmt : null,
      transaction_date: raw.transaction_date!,
      scheduled_date: this.data.scheduledDate,
      status: raw.status!,
      notes: raw.notes?.trim() || null,
    };
    this.dialogRef.close(payload);
  }
}
