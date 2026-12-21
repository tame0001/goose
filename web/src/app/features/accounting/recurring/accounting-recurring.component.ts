import { CurrencyPipe, DatePipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatSlideToggleModule } from '@angular/material/slide-toggle';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { MatTableModule } from '@angular/material/table';
import { forkJoin } from 'rxjs';
import {
  AccountResponse,
  CategoryResponse,
  Currency,
  RECURRENCE_FREQUENCY_LABELS,
  RecurrenceFrequency,
  RecurringPostNowRequest,
  RecurringResponse,
  UpcomingOccurrence,
} from '../../../core/models/accounting.model';
import { AccountingService } from '../../../core/services/accounting.service';
import {
  PostNowDialogComponent,
  PostNowDialogData,
} from './post-now-dialog/post-now-dialog.component';
import {
  RecurringFormDialogComponent,
  RecurringFormDialogData,
  RecurringFormDialogResult,
} from './recurring-form-dialog/recurring-form-dialog.component';

interface RecurringCostSummary {
  currency: Currency;
  monthlyEquivalent: number;
  annualTotal: number;
  activeCount: number;
}

@Component({
  selector: 'app-accounting-recurring',
  imports: [
    CurrencyPipe,
    DatePipe,
    MatButtonModule,
    MatCardModule,
    MatDialogModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatSlideToggleModule,
    MatSnackBarModule,
    MatTableModule,
  ],
  templateUrl: './accounting-recurring.component.html',
  styleUrl: './accounting-recurring.component.scss',
})
export class AccountingRecurringComponent implements OnInit {
  private readonly accountingService = inject(AccountingService);
  private readonly dialog = inject(MatDialog);
  private readonly snackBar = inject(MatSnackBar);

  protected readonly displayedColumns = [
    'name',
    'account',
    'frequency',
    'amount',
    'mec',
    'nextDue',
    'mode',
    'actions',
  ];

  protected readonly rules = signal<RecurringResponse[]>([]);
  protected readonly upcoming = signal<UpcomingOccurrence[]>([]);
  protected readonly accounts = signal<AccountResponse[]>([]);
  protected readonly categories = signal<CategoryResponse[]>([]);
  protected readonly loading = signal(false);
  protected readonly syncing = signal(false);
  protected readonly subscriptionsOnly = signal(false);
  protected readonly includeInactive = signal(false);
  protected readonly errorMessage = signal<string | null>(null);

  protected readonly activeAccounts = computed(() =>
    this.accounts().filter((account) => account.is_active),
  );

  protected readonly accountById = computed(() => {
    const map = new Map<number, AccountResponse>();
    for (const account of this.accounts()) {
      map.set(account.id, account);
    }
    return map;
  });

  protected readonly renewalAlerts = computed(() =>
    this.upcoming().filter((item) => item.is_renewal_alert),
  );

  protected readonly costSummaries = computed<RecurringCostSummary[]>(() => {
    const map = new Map<Currency, RecurringCostSummary>();
    for (const rule of this.rules()) {
      if (!rule.is_active || rule.transaction_type !== 'expense') {
        continue;
      }
      const existing = map.get(rule.currency) ?? {
        currency: rule.currency,
        monthlyEquivalent: 0,
        annualTotal: 0,
        activeCount: 0,
      };
      existing.monthlyEquivalent += Number(rule.monthly_equivalent_cost);
      existing.annualTotal += Number(rule.annual_cost);
      existing.activeCount += 1;
      map.set(rule.currency, existing);
    }
    return Array.from(map.values()).sort((a, b) => a.currency.localeCompare(b.currency));
  });

  ngOnInit(): void {
    this.loadInitialData();
  }

  protected frequencyLabel(freq: RecurrenceFrequency): string {
    return RECURRENCE_FREQUENCY_LABELS[freq];
  }

  protected accountName(accountId: number): string {
    return this.accountById().get(accountId)?.name ?? `#${accountId}`;
  }

  protected dueLabel(daysUntilDue: number): string {
    if (daysUntilDue < 0) {
      return `Overdue (${Math.abs(daysUntilDue)}d)`;
    }
    if (daysUntilDue === 0) {
      return 'Due today';
    }
    return `In ${daysUntilDue}d`;
  }

  protected onToggleSubscriptionsOnly(checked: boolean): void {
    this.subscriptionsOnly.set(checked);
    this.reloadRecurring();
  }

  protected onToggleIncludeInactive(checked: boolean): void {
    this.includeInactive.set(checked);
    this.reloadRecurring();
  }

  protected openCreateDialog(): void {
    const ref = this.dialog.open<
      RecurringFormDialogComponent,
      RecurringFormDialogData,
      RecurringFormDialogResult
    >(RecurringFormDialogComponent, {
      data: { accounts: this.accounts(), categories: this.categories() },
      autoFocus: 'first-tabbable',
    });

    ref.afterClosed().subscribe((result) => {
      if (result?.mode !== 'create') {
        return;
      }
      this.accountingService.createRecurringRule(result.payload).subscribe({
        next: (created) => {
          this.showToast(`Rule "${created.name}" created.`);
          this.reloadRecurring();
        },
        error: (err) => this.showError(err, 'Failed to create recurring rule.'),
      });
    });
  }

  protected openEditDialog(rule: RecurringResponse): void {
    const ref = this.dialog.open<
      RecurringFormDialogComponent,
      RecurringFormDialogData,
      RecurringFormDialogResult
    >(RecurringFormDialogComponent, {
      data: { accounts: this.accounts(), categories: this.categories(), rule },
      autoFocus: 'first-tabbable',
    });

    ref.afterClosed().subscribe((result) => {
      if (result?.mode !== 'edit') {
        return;
      }
      this.accountingService.updateRecurringRule(result.ruleId, result.payload).subscribe({
        next: (updated) => {
          this.showToast(`Rule "${updated.name}" updated.`);
          this.reloadRecurring();
        },
        error: (err) => this.showError(err, 'Failed to update recurring rule.'),
      });
    });
  }

  protected openPostNowFromUpcoming(item: UpcomingOccurrence): void {
    this.openPostNowDialog(item.recurring_rule_id, {
      name: item.name,
      currency: item.currency,
      expectedAmount: item.expected_amount,
      scheduledDate: item.scheduled_date,
    });
  }

  protected openPostNowFromRule(rule: RecurringResponse): void {
    this.openPostNowDialog(rule.id, {
      name: rule.name,
      currency: rule.currency,
      expectedAmount: rule.expected_amount,
      scheduledDate: rule.next_due_date,
    });
  }

  protected deactivateRule(rule: RecurringResponse): void {
    this.accountingService.deactivateRecurringRule(rule.id).subscribe({
      next: () => {
        this.showToast(`Rule "${rule.name}" deactivated.`);
        this.reloadRecurring();
      },
      error: (err) => this.showError(err, 'Failed to deactivate recurring rule.'),
    });
  }

  protected reactivateRule(rule: RecurringResponse): void {
    this.accountingService.updateRecurringRule(rule.id, { is_active: true }).subscribe({
      next: () => {
        this.showToast(`Rule "${rule.name}" reactivated.`);
        this.reloadRecurring();
      },
      error: (err) => this.showError(err, 'Failed to reactivate recurring rule.'),
    });
  }

  protected syncDue(): void {
    this.syncing.set(true);
    this.accountingService.syncDueRecurring().subscribe({
      next: (summary) => {
        this.syncing.set(false);
        this.showToast(
          `Synced due rules: ${summary.posted_count} posted, ${summary.skipped_count} skipped.`,
        );
        this.reloadRecurring();
      },
      error: (err) => {
        this.syncing.set(false);
        this.showError(err, 'Failed to sync due recurring rules.');
      },
    });
  }

  private openPostNowDialog(ruleId: number, data: PostNowDialogData): void {
    const ref = this.dialog.open<
      PostNowDialogComponent,
      PostNowDialogData,
      RecurringPostNowRequest
    >(PostNowDialogComponent, {
      data,
      autoFocus: 'first-tabbable',
    });

    ref.afterClosed().subscribe((payload) => {
      if (!payload) {
        return;
      }
      this.accountingService.postRecurringNow(ruleId, payload).subscribe({
        next: (tx) => {
          this.showToast(`Posted "${tx.payee}" (${tx.amount}).`);
          this.reloadRecurring();
        },
        error: (err) => this.showError(err, 'Failed to post recurring occurrence.'),
      });
    });
  }

  private loadInitialData(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    forkJoin({
      accounts: this.accountingService.getAccounts({ includeInactive: true }),
      categories: this.accountingService.getCategories({ flat: true }),
      rules: this.accountingService.getRecurringRules({
        includeInactive: this.includeInactive(),
        subscriptionsOnly: this.subscriptionsOnly(),
      }),
      upcoming: this.accountingService.getUpcomingRecurring({
        days: 30,
        subscriptionsOnly: this.subscriptionsOnly(),
      }),
    }).subscribe({
      next: ({ accounts, categories, rules, upcoming }) => {
        this.accounts.set(accounts);
        this.categories.set(categories);
        this.rules.set(rules);
        this.upcoming.set(upcoming);
        this.loading.set(false);
      },
      error: (err) => {
        this.loading.set(false);
        this.errorMessage.set(
          err?.error?.detail || err?.message || 'Unable to load recurring rules.',
        );
      },
    });
  }

  private reloadRecurring(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    forkJoin({
      rules: this.accountingService.getRecurringRules({
        includeInactive: this.includeInactive(),
        subscriptionsOnly: this.subscriptionsOnly(),
      }),
      upcoming: this.accountingService.getUpcomingRecurring({
        days: 30,
        subscriptionsOnly: this.subscriptionsOnly(),
      }),
    }).subscribe({
      next: ({ rules, upcoming }) => {
        this.rules.set(rules);
        this.upcoming.set(upcoming);
        this.loading.set(false);
      },
      error: (err) => {
        this.loading.set(false);
        this.errorMessage.set(
          err?.error?.detail || err?.message || 'Unable to refresh recurring rules.',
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

  private showError(
    err: { error?: { detail?: string }; message?: string },
    fallback: string,
  ): void {
    const detail = err?.error?.detail || err?.message || fallback;
    this.snackBar.open(detail, 'Dismiss', {
      duration: 6000,
      horizontalPosition: 'center',
      verticalPosition: 'bottom',
    });
  }
}
