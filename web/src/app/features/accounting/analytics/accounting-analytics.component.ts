import { CurrencyPipe, DecimalPipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatSelectModule } from '@angular/material/select';
import { MatSlideToggleModule } from '@angular/material/slide-toggle';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { MatTableModule } from '@angular/material/table';
import { forkJoin } from 'rxjs';
import {
  BudgetAlertLevel,
  BudgetStatusResponse,
  CURRENCY_OPTIONS,
  CategoryBudgetStatusItem,
  CategoryResponse,
  CategorySummaryResponse,
  Currency,
  MonthlyBreakdownResponse,
  PacingResponse,
} from '../../../core/models/accounting.model';
import { AccountingService } from '../../../core/services/accounting.service';
import {
  CategoryBudgetDialogComponent,
  CategoryBudgetDialogData,
  CategoryBudgetDialogResult,
} from './category-budget-dialog/category-budget-dialog.component';

type PeriodPreset = 'this_month' | 'last_month' | 'ytd' | 'custom';

function formatIsoDate(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const d = String(date.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

function getPresetRange(preset: PeriodPreset, today: Date): { start: string; end: string } {
  const y = today.getFullYear();
  const m = today.getMonth();
  if (preset === 'last_month') {
    const start = new Date(y, m - 1, 1);
    const end = new Date(y, m, 0);
    return { start: formatIsoDate(start), end: formatIsoDate(end) };
  }
  if (preset === 'ytd') {
    return { start: formatIsoDate(new Date(y, 0, 1)), end: formatIsoDate(today) };
  }
  return { start: formatIsoDate(new Date(y, m, 1)), end: formatIsoDate(today) };
}

@Component({
  selector: 'app-accounting-analytics',
  imports: [
    CurrencyPipe,
    DecimalPipe,
    MatButtonModule,
    MatCardModule,
    MatDialogModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatProgressBarModule,
    MatProgressSpinnerModule,
    MatSelectModule,
    MatSlideToggleModule,
    MatSnackBarModule,
    MatTableModule,
  ],
  templateUrl: './accounting-analytics.component.html',
  styleUrl: './accounting-analytics.component.scss',
})
export class AccountingAnalyticsComponent implements OnInit {
  private readonly accountingService = inject(AccountingService);
  private readonly dialog = inject(MatDialog);
  private readonly snackBar = inject(MatSnackBar);

  private readonly defaultRange = getPresetRange('this_month', new Date());

  protected readonly currencyOptions = CURRENCY_OPTIONS;
  protected readonly trendColumns = ['month', 'income', 'expense', 'net', 'savingsRate'];

  protected readonly periodPreset = signal<PeriodPreset>('this_month');
  protected readonly customStartDate = signal(this.defaultRange.start);
  protected readonly customEndDate = signal(this.defaultRange.end);
  protected readonly selectedCurrency = signal<Currency>('USD');
  protected readonly rollupToParent = signal(false);
  protected readonly includePending = signal(true);

  protected readonly loading = signal(false);
  protected readonly errorMessage = signal<string | null>(null);

  protected readonly categorySummary = signal<CategorySummaryResponse | null>(null);
  protected readonly monthlyBreakdown = signal<MonthlyBreakdownResponse | null>(null);
  protected readonly budgetStatus = signal<BudgetStatusResponse | null>(null);
  protected readonly pacing = signal<PacingResponse | null>(null);
  protected readonly expenseCategories = signal<CategoryResponse[]>([]);

  protected readonly activeDateRange = computed(() => {
    const preset = this.periodPreset();
    if (preset === 'custom') {
      return { start: this.customStartDate(), end: this.customEndDate() };
    }
    return getPresetRange(preset, new Date());
  });

  protected readonly budgetMonth = computed(() => this.activeDateRange().end.slice(0, 7));

  protected readonly trendPoints = computed(() => this.monthlyBreakdown()?.months ?? []);

  ngOnInit(): void {
    this.loadAnalytics();
  }

  protected onPeriodChange(preset: PeriodPreset): void {
    this.periodPreset.set(preset);
    if (preset !== 'custom') {
      this.loadAnalytics();
    }
  }

  protected onCurrencyChange(currency: Currency): void {
    this.selectedCurrency.set(currency);
    this.loadAnalytics();
  }

  protected onRollupChange(checked: boolean): void {
    this.rollupToParent.set(checked);
    this.loadAnalytics();
  }

  protected onIncludePendingChange(checked: boolean): void {
    this.includePending.set(checked);
    this.loadAnalytics();
  }

  protected clampProgress(value: number | null): number {
    if (value === null || Number.isNaN(value)) {
      return 100;
    }
    return Math.min(100, Math.max(0, value));
  }

  protected alertLabel(status: BudgetAlertLevel): string {
    switch (status) {
      case 'ok':
        return 'On Track';
      case 'warning':
        return 'Warning';
      case 'high':
        return 'High';
      case 'exceeded':
        return 'Exceeded';
    }
  }

  protected deltaSign(value: string): string {
    return Number(value) > 0 ? '+' : '';
  }

  protected openBudgetDialog(item?: CategoryBudgetStatusItem): void {
    const ref = this.dialog.open<
      CategoryBudgetDialogComponent,
      CategoryBudgetDialogData,
      CategoryBudgetDialogResult
    >(CategoryBudgetDialogComponent, {
      data: {
        categories: this.expenseCategories(),
        selectedCategoryId: item?.category_id,
        currentBudget: item?.monthly_budget ?? null,
      },
      autoFocus: 'first-tabbable',
    });

    ref.afterClosed().subscribe((result) => {
      if (!result) {
        return;
      }
      this.accountingService
        .updateCategory(result.categoryId, { monthly_budget: result.monthlyBudget })
        .subscribe({
          next: () => {
            this.showToast('Monthly budget updated.');
            this.loadAnalytics();
          },
          error: (err) => {
            const detail = err?.error?.detail || err?.message || 'Failed to update budget.';
            this.snackBar.open(detail, 'Dismiss', {
              duration: 6000,
              horizontalPosition: 'center',
              verticalPosition: 'bottom',
            });
          },
        });
    });
  }

  protected loadAnalytics(): void {
    const range = this.activeDateRange();
    const currency = this.selectedCurrency();
    const includePending = this.includePending();
    const rollupToParent = this.rollupToParent();
    const month = this.budgetMonth();

    this.loading.set(true);
    this.errorMessage.set(null);

    forkJoin({
      summary: this.accountingService.getCategorySummary({
        startDate: range.start,
        endDate: range.end,
        currency,
        transactionType: 'expense',
        rollupToParent,
        includePending,
      }),
      breakdown: this.accountingService.getMonthlyBreakdown({
        currency,
        includePending,
      }),
      budgets: this.accountingService.getBudgetStatus({
        month,
        currency,
        includePending,
      }),
      pacing: this.accountingService.getSpendPacing({
        asOfDate: range.end,
        currency,
        includePending,
      }),
      categories: this.accountingService.getCategories({
        flat: true,
        categoryType: 'expense',
      }),
    }).subscribe({
      next: ({ summary, breakdown, budgets, pacing, categories }) => {
        this.categorySummary.set(summary[0] ?? null);
        this.monthlyBreakdown.set(breakdown[0] ?? null);
        this.budgetStatus.set(budgets);
        this.pacing.set(pacing[0] ?? null);
        this.expenseCategories.set(categories);
        this.loading.set(false);
      },
      error: (err) => {
        this.loading.set(false);
        this.errorMessage.set(
          err?.error?.detail || err?.message || 'Unable to load analytics data.',
        );
      },
    });
  }

  private showToast(message: string): void {
    this.snackBar.open(message, 'Dismiss', {
      duration: 4000,
      horizontalPosition: 'center',
      verticalPosition: 'bottom',
    });
  }
}
