import { Component, inject, signal } from '@angular/core';
import {
  AbstractControl,
  FormBuilder,
  ReactiveFormsModule,
  ValidationErrors,
  Validators,
} from '@angular/forms';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { StockService } from '../../../core/services/stock.service';
import { StockCreateRequest } from '../../../core/models/stock.model';

function nonBlankValidator(control: AbstractControl): ValidationErrors | null {
  const value = control.value;
  if (typeof value === 'string' && value.length > 0 && value.trim().length === 0) {
    return { required: true };
  }
  return null;
}

@Component({
  selector: 'app-stock-create',
  imports: [
    ReactiveFormsModule,
    MatCardModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
    MatButtonModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatSnackBarModule,
  ],
  templateUrl: './stock-create.component.html',
  styleUrl: './stock-create.component.scss',
})
export class StockCreateComponent {
  private readonly fb = inject(FormBuilder);
  private readonly stockService = inject(StockService);
  private readonly snackBar = inject(MatSnackBar);

  protected readonly isSubmitting = signal(false);

  protected readonly countryOptions = [
    {
      label: 'United States (USA)',
      value: 'USA',
      defaultCurrency: 'USD',
      defaultExchange: 'NASDAQ',
    },
    { label: 'Thailand', value: 'THAILAND', defaultCurrency: 'THB', defaultExchange: 'SET' },
  ];

  protected readonly currencyOptions = ['USD', 'THB', 'EUR'];

  protected readonly form = this.fb.group({
    ticker: ['', [Validators.required, nonBlankValidator, Validators.maxLength(10)]],
    name: ['', [Validators.required, nonBlankValidator, Validators.maxLength(255)]],
    yf_ticker: ['', [Validators.required, nonBlankValidator, Validators.maxLength(20)]],
    country: ['USA', [Validators.required, nonBlankValidator, Validators.maxLength(20)]],
    currency: ['USD', [Validators.required, nonBlankValidator, Validators.maxLength(10)]],
    exchange: ['NASDAQ', [Validators.maxLength(50)]],
    sector: ['', [Validators.maxLength(100)]],
    industry: ['', [Validators.maxLength(100)]],
  });

  onTickerInput(): void {
    const rawVal = this.form.controls.ticker.value || '';
    const tickerVal = rawVal.toUpperCase();
    if (rawVal !== tickerVal) {
      this.form.controls.ticker.setValue(tickerVal, { emitEvent: false });
    }

    const country = this.form.controls.country.value;
    if (tickerVal && (!this.form.controls.yf_ticker.dirty || !this.form.controls.yf_ticker.value)) {
      const suggestedYf = country === 'THAILAND' ? `${tickerVal}.BK` : tickerVal;
      this.form.controls.yf_ticker.setValue(suggestedYf);
    }
  }

  onYfTickerInput(): void {
    const rawVal = this.form.controls.yf_ticker.value || '';
    const upperVal = rawVal.toUpperCase();
    if (rawVal !== upperVal) {
      this.form.controls.yf_ticker.setValue(upperVal, { emitEvent: false });
    }
  }

  onCountryChange(countryVal: string): void {
    const selected = this.countryOptions.find((c) => c.value === countryVal);
    if (selected) {
      this.form.patchValue({
        currency: selected.defaultCurrency,
        exchange: selected.defaultExchange,
      });

      const ticker = this.form.controls.ticker.value?.trim().toUpperCase();
      if (ticker) {
        const suggested = countryVal === 'THAILAND' ? `${ticker}.BK` : ticker;
        this.form.controls.yf_ticker.setValue(suggested);
      }
    }
  }

  onSubmit(): void {
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }

    const formVal = this.form.getRawValue();
    const payload: StockCreateRequest = {
      ticker: formVal.ticker!.trim().toUpperCase(),
      name: formVal.name!.trim(),
      yf_ticker: formVal.yf_ticker!.trim().toUpperCase(),
      country: formVal.country!.trim().toUpperCase(),
      currency: formVal.currency!.trim().toUpperCase(),
      exchange: formVal.exchange?.trim().toUpperCase() || null,
      sector: formVal.sector?.trim() || null,
      industry: formVal.industry?.trim() || null,
      is_active: true,
    };

    this.isSubmitting.set(true);

    this.stockService.createStock(payload).subscribe({
      next: (stock) => {
        this.isSubmitting.set(false);
        const message = stock.sync_warning
          ? `⚠️ Stock ${stock.ticker} (${stock.name}) added, but initial sync did not complete: ${stock.sync_warning}`
          : `✅ Stock ${stock.ticker} (${stock.name}) added! 1-year history synced.`;
        this.snackBar.open(message, 'Dismiss', {
          duration: stock.sync_warning ? 8000 : 6000,
          horizontalPosition: 'center',
          verticalPosition: 'bottom',
        });
        this.onReset();
      },
      error: (err) => {
        this.isSubmitting.set(false);
        const detail = err.error?.detail || err.message || 'Failed to add stock.';
        this.snackBar.open(`❌ Error: ${detail}`, 'Dismiss', {
          duration: 8000,
          horizontalPosition: 'center',
          verticalPosition: 'bottom',
        });
      },
    });
  }

  onReset(): void {
    this.form.reset({
      country: 'USA',
      currency: 'USD',
      exchange: 'NASDAQ',
    });
    this.form.markAsPristine();
    this.form.markAsUntouched();
  }
}
