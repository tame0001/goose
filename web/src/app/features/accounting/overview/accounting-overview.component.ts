import { CurrencyPipe, DatePipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatSelectModule } from '@angular/material/select';
import { MatSlideToggleModule } from '@angular/material/slide-toggle';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { MatTableModule } from '@angular/material/table';
import { forkJoin } from 'rxjs';
import {
  AccountLiquiditySnapshot,
  CashFlowEventType,
  CashFlowForecastResponse,
  CreditCardBillProjection,
  Currency,
  CurrencyLiquiditySummary,
  DailyCashFlowPoint,
  LiquiditySummaryResponse,
  RecurringPostNowRequest,
  UpcomingOccurrence,
} from '../../../core/models/accounting.model';
import { AccountingService } from '../../../core/services/accounting.service';
import {
  PostNowDialogComponent,
  PostNowDialogData,
} from '../recurring/post-now-dialog/post-now-dialog.component';

interface ObligationItem {
  key: string;
  kind: 'credit_card' | 'recurring';
  title: string;
  subtitle: string;
  dueDate: string;
  amount: string;
  currency: Currency;
  isAlert: boolean;
  isIncome: boolean;
  recurring?: UpcomingOccurrence;
}

@Component({
  selector: 'app-accounting-overview',
  imports: [
    CurrencyPipe,
    DatePipe,
    RouterLink,
    MatButtonModule,
    MatCardModule,
    MatDialogModule,
    MatFormFieldModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatSelectModule,
    MatSlideToggleModule,
    MatSnackBarModule,
    MatTableModule,
  ],
  templateUrl: './accounting-overview.component.html',
  styleUrl: './accounting-overview.component.scss',
})
export class AccountingOverviewComponent implements OnInit {
  private readonly accountingService = inject(AccountingService);
  private readonly dialog = inject(MatDialog);
  private readonly snackBar = inject(MatSnackBar);

  protected readonly horizonOptions = [30, 60, 90];
  protected readonly timelineColumns = ['date', 'events', 'inflows', 'outflows', 'endingBalance'];

  protected readonly liquidity = signal<LiquiditySummaryResponse | null>(null);
  protected readonly upcomingRecurring = signal<UpcomingOccurrence[]>([]);
  protected readonly creditCardBills = signal<CreditCardBillProjection[]>([]);
  protected readonly forecast = signal<CashFlowForecastResponse | null>(null);

  protected readonly selectedCurrency = signal<Currency | null>(null);
  protected readonly selectedAccountId = signal<number | null>(null);
  protected readonly horizonDays = signal<number>(60);
  protected readonly includeDiscretionaryCc = signal(false);
  protected readonly showAllDays = signal(false);

  protected readonly loading = signal(false);
  protected readonly forecastLoading = signal(false);
  protected readonly errorMessage = signal<string | null>(null);
  protected readonly forecastError = signal<string | null>(null);

  protected readonly currencyOptions = computed<Currency[]>(
    () => this.liquidity()?.currencies.map((item) => item.currency) ?? [],
  );

  protected readonly activeCurrencySummary = computed<CurrencyLiquiditySummary | null>(() => {
    const items = this.liquidity()?.currencies ?? [];
    if (items.length === 0) {
      return null;
    }
    const curr = this.selectedCurrency();
    return items.find((item) => item.currency === curr) ?? items[0];
  });

  protected readonly depositoryAccounts = computed<AccountLiquiditySnapshot[]>(
    () => this.activeCurrencySummary()?.accounts ?? [],
  );

  protected readonly visibleTimeline = computed<DailyCashFlowPoint[]>(() => {
    const timeline = this.forecast()?.timeline ?? [];
    if (this.showAllDays() || timeline.length <= 2) {
      return timeline;
    }
    const lastIndex = timeline.length - 1;
    return timeline.filter(
      (pt, index) =>
        index === 0 ||
        index === lastIndex ||
        pt.events.length > 0 ||
        pt.below_zero ||
        pt.below_safety_buffer,
    );
  });

  protected readonly upcomingObligations = computed<ObligationItem[]>(() => {
    const activeCurr = this.activeCurrencySummary()?.currency;
    if (!activeCurr) {
      return [];
    }

    const items: ObligationItem[] = [];

    for (const proj of this.creditCardBills()) {
      if (proj.currency !== activeCurr) {
        continue;
      }
      for (const bill of proj.bills) {
        if (Number(bill.projected_payment_amount) <= 0) {
          continue;
        }
        const cycleLabel = bill.cycle_status === 'closed' ? 'Closed Statement' : 'Open Cycle';
        items.push({
          key: `cc-${proj.account_id}-${bill.cycle_status}-${bill.payment_due_date}`,
          kind: 'credit_card',
          title: proj.account_name,
          subtitle: proj.payment_account_name
            ? `${cycleLabel} · Paid from ${proj.payment_account_name}`
            : cycleLabel,
          dueDate: bill.payment_due_date,
          amount: bill.projected_payment_amount,
          currency: proj.currency,
          isAlert: bill.cycle_status === 'closed' || proj.is_high_utilization,
          isIncome: false,
        });
      }
    }

    for (const rec of this.upcomingRecurring()) {
      if (rec.currency !== activeCurr) {
        continue;
      }
      const typeLabel =
        rec.transaction_type === 'income'
          ? 'Income'
          : rec.transaction_type === 'transfer'
            ? 'Transfer'
            : rec.is_subscription
              ? 'Subscription'
              : 'Bill';
      items.push({
        key: `rec-${rec.recurring_rule_id}-${rec.scheduled_date}`,
        kind: 'recurring',
        title: rec.name,
        subtitle: `${typeLabel} · ${rec.account_name}`,
        dueDate: rec.scheduled_date,
        amount: rec.expected_amount,
        currency: rec.currency,
        isAlert: rec.is_renewal_alert,
        isIncome: rec.transaction_type === 'income',
        recurring: rec,
      });
    }

    return items.sort((a, b) => a.dueDate.localeCompare(b.dueDate));
  });

  ngOnInit(): void {
    this.loadDashboard();
  }

  protected loadDashboard(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    const includeDisc = this.includeDiscretionaryCc();

    forkJoin({
      liquidity: this.accountingService.getLiquiditySummary({
        includeDiscretionaryCc: includeDisc,
      }),
      upcoming: this.accountingService.getUpcomingRecurring({ days: 30 }),
      creditCardBills: this.accountingService.getCreditCardBills({
        includeDiscretionaryEstimate: includeDisc,
      }),
    }).subscribe({
      next: ({ liquidity, upcoming, creditCardBills }) => {
        this.liquidity.set(liquidity);
        this.upcomingRecurring.set(upcoming);
        this.creditCardBills.set(creditCardBills);
        this.loading.set(false);

        const currencies = liquidity.currencies;
        if (currencies.length === 0) {
          this.selectedCurrency.set(null);
          this.selectedAccountId.set(null);
          this.forecast.set(null);
          return;
        }

        const currentCurr = this.selectedCurrency();
        const resolvedSummary =
          currencies.find((item) => item.currency === currentCurr) ?? currencies[0];
        this.selectedCurrency.set(resolvedSummary.currency);

        const currentAcct = this.selectedAccountId();
        const resolvedAcct =
          resolvedSummary.accounts.find((a) => a.account_id === currentAcct) ??
          this.pickDefaultAccount(resolvedSummary.accounts);
        const resolvedId = resolvedAcct?.account_id ?? null;
        this.selectedAccountId.set(resolvedId);

        if (resolvedId !== null) {
          this.loadForecast(resolvedId);
        } else {
          this.forecast.set(null);
        }
      },
      error: () => {
        this.errorMessage.set('Unable to load accounting overview. Please try again.');
        this.loading.set(false);
      },
    });
  }

  protected onCurrencyChange(currency: Currency): void {
    this.selectedCurrency.set(currency);
    const summary = this.liquidity()?.currencies.find((item) => item.currency === currency);
    const defaultAcct = summary ? this.pickDefaultAccount(summary.accounts) : null;
    const nextId = defaultAcct?.account_id ?? null;
    this.selectedAccountId.set(nextId);
    if (nextId !== null) {
      this.loadForecast(nextId);
    } else {
      this.forecast.set(null);
    }
  }

  protected onAccountChange(accountId: number): void {
    this.selectedAccountId.set(accountId);
    this.loadForecast(accountId);
  }

  protected onHorizonChange(days: number): void {
    this.horizonDays.set(days);
    const accountId = this.selectedAccountId();
    if (accountId !== null) {
      this.loadForecast(accountId);
    }
  }

  protected onToggleDiscretionary(checked: boolean): void {
    this.includeDiscretionaryCc.set(checked);
    this.loadDashboard();
  }

  protected onToggleShowAllDays(checked: boolean): void {
    this.showAllDays.set(checked);
  }

  protected openPostNow(item: UpcomingOccurrence): void {
    const dialogRef = this.dialog.open<
      PostNowDialogComponent,
      PostNowDialogData,
      RecurringPostNowRequest
    >(PostNowDialogComponent, {
      width: '440px',
      maxWidth: '95vw',
      data: {
        name: item.name,
        currency: item.currency,
        expectedAmount: item.expected_amount,
        scheduledDate: item.scheduled_date,
      },
    });

    dialogRef.afterClosed().subscribe((result) => {
      if (!result) {
        return;
      }
      this.accountingService.postRecurringNow(item.recurring_rule_id, result).subscribe({
        next: () => {
          this.snackBar.open(`Posted "${item.name}".`, 'Close', { duration: 3000 });
          this.loadDashboard();
        },
        error: () => {
          this.snackBar.open('Could not post recurring occurrence.', 'Close', { duration: 4000 });
        },
      });
    });
  }

  protected eventTypeLabel(eventType: CashFlowEventType): string {
    switch (eventType) {
      case 'recurring_income':
        return 'Income';
      case 'recurring_expense':
        return 'Recurring Expense';
      case 'recurring_transfer_in':
        return 'Transfer In';
      case 'recurring_transfer_out':
        return 'Transfer Out';
      case 'credit_card_payment':
        return 'Card Payment';
    }
  }

  protected isPositive(value: string): boolean {
    return Number(value) > 0;
  }

  protected isNegative(value: string): boolean {
    return Number(value) < 0;
  }

  private pickDefaultAccount(
    accounts: AccountLiquiditySnapshot[],
  ): AccountLiquiditySnapshot | null {
    if (accounts.length === 0) {
      return null;
    }
    return accounts.find((acct) => acct.account_type === 'checking') ?? accounts[0];
  }

  private loadForecast(accountId: number): void {
    this.forecastLoading.set(true);
    this.forecastError.set(null);

    this.accountingService
      .getCashFlowForecast({
        accountId,
        days: this.horizonDays(),
        includeDiscretionaryCc: this.includeDiscretionaryCc(),
      })
      .subscribe({
        next: (response) => {
          this.forecast.set(response);
          this.forecastLoading.set(false);
        },
        error: () => {
          this.forecast.set(null);
          this.forecastError.set('Unable to load cash flow forecast for this account.');
          this.forecastLoading.set(false);
        },
      });
  }
}
