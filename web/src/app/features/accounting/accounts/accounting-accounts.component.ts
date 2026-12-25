import { CurrencyPipe, DatePipe, DecimalPipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatChipsModule } from '@angular/material/chips';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatSlideToggleModule } from '@angular/material/slide-toggle';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { forkJoin } from 'rxjs';
import {
  ACCOUNT_TYPE_LABELS,
  ACCOUNT_TYPE_OPTIONS,
  AccountResponse,
  AccountType,
  CategoryResponse,
  CreditCardBillProjection,
  CreditCardProfileUpsertRequest,
  Currency,
  INTEREST_BEARING_ACCOUNT_TYPES,
  INTEREST_PAYOUT_CYCLE_LABELS,
  InterestPayoutCycle,
  LIABILITY_ACCOUNT_TYPES,
  LIQUID_CASH_ACCOUNT_TYPES,
  LiquiditySummaryResponse,
} from '../../../core/models/accounting.model';
import { AccountingService } from '../../../core/services/accounting.service';
import {
  AccountFormDialogComponent,
  AccountFormDialogData,
  AccountFormDialogResult,
} from './account-form-dialog/account-form-dialog.component';
import {
  CreditCardProfileDialogComponent,
  CreditCardProfileDialogData,
} from './credit-card-profile-dialog/credit-card-profile-dialog.component';
import {
  InterestRateDialogComponent,
  InterestRateDialogData,
  InterestRateDialogResult,
} from './interest-rate-dialog/interest-rate-dialog.component';
import {
  TransactionFormDialogComponent,
  TransactionFormDialogData,
  TransactionFormDialogResult,
} from '../transactions/transaction-form-dialog/transaction-form-dialog.component';

interface CurrencyBalanceSummary {
  currency: Currency;
  cash: number;
  shortTermDebt90d: number;
  totalLiability: number;
}

interface AccountGroup {
  type: AccountType;
  label: string;
  accounts: AccountResponse[];
}

interface AccountGroupOption {
  value: AccountType | 'all';
  label: string;
}

@Component({
  selector: 'app-accounting-accounts',
  imports: [
    CurrencyPipe,
    DatePipe,
    DecimalPipe,
    MatButtonModule,
    MatCardModule,
    MatChipsModule,
    MatDialogModule,
    MatIconModule,
    MatProgressBarModule,
    MatProgressSpinnerModule,
    MatSlideToggleModule,
    MatSnackBarModule,
  ],
  templateUrl: './accounting-accounts.component.html',
  styleUrl: './accounting-accounts.component.scss',
})
export class AccountingAccountsComponent implements OnInit {
  private readonly accountingService = inject(AccountingService);
  private readonly dialog = inject(MatDialog);
  private readonly snackBar = inject(MatSnackBar);

  protected readonly accountGroupOptions: AccountGroupOption[] = [
    { value: 'all', label: 'All' },
    ...ACCOUNT_TYPE_OPTIONS,
  ];

  protected readonly accounts = signal<AccountResponse[]>([]);
  protected readonly categories = signal<CategoryResponse[]>([]);
  protected readonly creditCardBills = signal<CreditCardBillProjection[]>([]);
  protected readonly liquiditySummary = signal<LiquiditySummaryResponse | null>(null);
  protected readonly selectedAccountGroup = signal<AccountType | 'all'>('all');
  protected readonly loading = signal(false);
  protected readonly seedingCategories = signal(false);
  protected readonly includeInactive = signal(false);
  protected readonly errorMessage = signal<string | null>(null);

  protected readonly hasCategories = computed(() => this.categories().length > 0);
  private readonly flatCategories = computed<CategoryResponse[]>(() => {
    const out: CategoryResponse[] = [];
    const visit = (items: CategoryResponse[]) => {
      for (const item of items) {
        out.push(item);
        if (item.children?.length) {
          visit(item.children);
        }
      }
    };
    visit(this.categories());
    return out;
  });
  protected readonly depositoryAccounts = computed(() =>
    this.accounts().filter(
      (account) => account.is_active && !LIABILITY_ACCOUNT_TYPES.has(account.account_type),
    ),
  );

  protected readonly creditCardBillByAccountId = computed(() => {
    const map = new Map<number, CreditCardBillProjection>();
    for (const proj of this.creditCardBills()) {
      map.set(proj.account_id, proj);
    }
    return map;
  });

  protected readonly groupedAccounts = computed<AccountGroup[]>(() => {
    const selected = this.selectedAccountGroup();
    const byType = new Map<AccountType, AccountResponse[]>();
    for (const account of this.accounts()) {
      if (selected !== 'all' && account.account_type !== selected) {
        continue;
      }
      const list = byType.get(account.account_type) ?? [];
      list.push(account);
      byType.set(account.account_type, list);
    }
    return ACCOUNT_TYPE_OPTIONS.filter((opt) => (byType.get(opt.value)?.length ?? 0) > 0).map(
      (opt) => ({
        type: opt.value,
        label: opt.label,
        accounts: byType.get(opt.value) ?? [],
      }),
    );
  });

  protected readonly currencySummaries = computed<CurrencyBalanceSummary[]>(() => {
    const shortTermByCurrency = new Map<Currency, number>();
    for (const item of this.liquiditySummary()?.currencies ?? []) {
      shortTermByCurrency.set(item.currency, Number(item.liability_90d));
    }

    const map = new Map<Currency, CurrencyBalanceSummary>();
    for (const account of this.accounts()) {
      if (!account.is_active) {
        continue;
      }
      const existing = map.get(account.currency) ?? {
        currency: account.currency,
        cash: 0,
        shortTermDebt90d: shortTermByCurrency.get(account.currency) ?? 0,
        totalLiability: 0,
      };
      const bal = Number(account.available_balance ?? account.current_balance);
      if (LIABILITY_ACCOUNT_TYPES.has(account.account_type)) {
        existing.totalLiability += bal;
      } else if (LIQUID_CASH_ACCOUNT_TYPES.has(account.account_type)) {
        existing.cash += bal;
      }
      map.set(account.currency, existing);
    }
    return Array.from(map.values()).sort((a, b) => a.currency.localeCompare(b.currency));
  });

  ngOnInit(): void {
    this.loadData();
  }

  protected accountTypeLabel(type: AccountType): string {
    return ACCOUNT_TYPE_LABELS[type];
  }

  protected clampUtilization(pct: number | null): number {
    if (pct === null || Number.isNaN(pct)) {
      return 0;
    }
    return Math.min(100, Math.max(0, pct));
  }

  protected isLiability(type: AccountType): boolean {
    return LIABILITY_ACCOUNT_TYPES.has(type);
  }

  protected isInterestBearing(type: AccountType): boolean {
    return INTEREST_BEARING_ACCOUNT_TYPES.has(type);
  }

  protected isDebtAccount(type: AccountType): boolean {
    return type === 'loan';
  }

  protected savingsGoalPct(account: AccountResponse): number | null {
    if (account.account_type !== 'savings' || !account.target_balance) {
      return null;
    }
    const target = Number(account.target_balance);
    if (Number.isNaN(target) || target <= 0) {
      return null;
    }
    const balance = Number(account.current_balance);
    return Math.round((balance / target) * 1000) / 10;
  }

  protected isOverWarningThreshold(account: AccountResponse): boolean {
    if (account.account_type !== 'credit_card' || !account.warning_threshold) {
      return false;
    }
    const threshold = Number(account.warning_threshold);
    if (Number.isNaN(threshold) || threshold <= 0) {
      return false;
    }
    const debt = Number(account.available_balance ?? account.current_balance);
    return debt >= threshold;
  }

  protected openRecordInterestDialog(account: AccountResponse): void {
    const flat = this.flatCategories();
    const interestCat =
      flat.find((c) => c.category_type === 'income' && c.name.toLowerCase() === 'interest') ??
      flat.find((c) => c.category_type === 'income' && c.name.toLowerCase().includes('interest')) ??
      null;
    const now = new Date();
    const todayIso = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
    const estAmount =
      account.projected_next_interest != null && Number(account.projected_next_interest) > 0
        ? account.projected_next_interest
        : '';

    const ref = this.dialog.open<
      TransactionFormDialogComponent,
      TransactionFormDialogData,
      TransactionFormDialogResult
    >(TransactionFormDialogComponent, {
      data: {
        accounts: this.accounts(),
        categories: flat,
        prefill: {
          transaction_type: 'income',
          account_id: account.id,
          category_id: interestCat?.id ?? null,
          transaction_date: account.interest_due_date ?? todayIso,
          amount: estAmount,
          status: 'cleared',
          payee: `${account.name} Interest`,
        },
      },
      autoFocus: 'first-tabbable',
    });

    ref.afterClosed().subscribe((result) => {
      if (result?.mode !== 'create') {
        return;
      }
      this.accountingService.createTransaction(result.payload).subscribe({
        next: () => {
          this.showToast(`Recorded interest for "${account.name}".`);
          this.loadAccounts();
        },
        error: (err) => this.showError(err, 'Failed to record interest transaction.'),
      });
    });
  }

  protected payoutCycleLabel(cycle: InterestPayoutCycle | null | undefined): string {
    return cycle ? INTEREST_PAYOUT_CYCLE_LABELS[cycle] : 'No cycle';
  }

  protected openInterestRateDialog(account: AccountResponse): void {
    const ref = this.dialog.open<
      InterestRateDialogComponent,
      InterestRateDialogData,
      InterestRateDialogResult
    >(InterestRateDialogComponent, {
      data: { account },
      autoFocus: 'first-tabbable',
    });

    ref.afterClosed().subscribe((result) => {
      if (result?.action === 'record_interest') {
        if (result.changed) {
          this.loadAccounts();
        }
        this.openRecordInterestDialog(account);
        return;
      }
      if (result?.changed) {
        this.loadAccounts();
      }
    });
  }

  protected warningThresholdPct(
    account: AccountResponse,
    creditLimit: string | null,
  ): number | null {
    if (account.account_type !== 'credit_card' || !account.warning_threshold || !creditLimit) {
      return null;
    }
    const threshold = Number(account.warning_threshold);
    const limit = Number(creditLimit);
    if (Number.isNaN(threshold) || Number.isNaN(limit) || threshold <= 0 || limit <= 0) {
      return null;
    }
    return Math.min(100, Math.max(0, (threshold / limit) * 100));
  }

  protected isCardAlert(account: AccountResponse, cardProj: CreditCardBillProjection): boolean {
    return cardProj.is_high_utilization || this.isOverWarningThreshold(account);
  }

  protected availableCredit(account: AccountResponse): number | null {
    if (account.account_type !== 'credit_card') {
      return null;
    }
    const limitRaw =
      account.credit_card_profile?.credit_limit ??
      this.creditCardBillByAccountId().get(account.id)?.credit_limit;
    if (limitRaw === null || limitRaw === undefined) {
      return null;
    }
    const debt = Number(account.available_balance ?? account.current_balance);
    return Math.max(0, Number(limitRaw) - debt);
  }

  protected groupCount(group: AccountType | 'all'): number {
    if (group === 'all') {
      return this.accounts().length;
    }
    return this.accounts().filter((account) => account.account_type === group).length;
  }

  protected onSelectAccountGroup(group: AccountType | 'all' | undefined): void {
    this.selectedAccountGroup.set(group ?? 'all');
  }

  protected openCreditCardProfileDialog(account: AccountResponse): void {
    const ref = this.dialog.open<
      CreditCardProfileDialogComponent,
      CreditCardProfileDialogData,
      CreditCardProfileUpsertRequest
    >(CreditCardProfileDialogComponent, {
      data: { card: account, depositoryAccounts: this.depositoryAccounts() },
      autoFocus: 'first-tabbable',
    });

    ref.afterClosed().subscribe((payload) => {
      if (!payload) {
        return;
      }
      this.accountingService.upsertCreditCardProfile(account.id, payload).subscribe({
        next: () => {
          this.showToast(`Saved billing cycle for "${account.name}".`);
          this.loadAccounts();
          this.loadCreditCardBills();
        },
        error: (err) => this.showError(err, 'Failed to save card billing cycle.'),
      });
    });
  }

  protected hasPendingDelta(account: AccountResponse): boolean {
    return (
      account.available_balance !== null &&
      Number(account.available_balance) !== Number(account.current_balance)
    );
  }

  protected onToggleInactive(checked: boolean): void {
    this.includeInactive.set(checked);
    this.loadAccounts();
  }

  protected openCreateDialog(): void {
    const ref = this.dialog.open<
      AccountFormDialogComponent,
      AccountFormDialogData,
      AccountFormDialogResult
    >(AccountFormDialogComponent, {
      data: {},
      autoFocus: 'first-tabbable',
    });

    ref.afterClosed().subscribe((result) => {
      if (result?.mode !== 'create') {
        return;
      }
      this.accountingService.createAccount(result.payload).subscribe({
        next: (created) => {
          this.showToast(`Account "${created.name}" created.`);
          this.loadAccounts();
        },
        error: (err) => this.showError(err, 'Failed to create account.'),
      });
    });
  }

  protected openEditDialog(account: AccountResponse): void {
    const ref = this.dialog.open<
      AccountFormDialogComponent,
      AccountFormDialogData,
      AccountFormDialogResult
    >(AccountFormDialogComponent, {
      data: { account },
      autoFocus: 'first-tabbable',
    });

    ref.afterClosed().subscribe((result) => {
      if (result?.mode === 'deactivate') {
        this.deactivateAccount(account);
        return;
      }
      if (result?.mode === 'reactivate') {
        this.reactivateAccount(account);
        return;
      }
      if (result?.mode !== 'edit') {
        return;
      }
      this.accountingService.updateAccount(result.accountId, result.payload).subscribe({
        next: (updated) => {
          this.showToast(`Account "${updated.name}" updated.`);
          this.loadAccounts();
        },
        error: (err) => this.showError(err, 'Failed to update account.'),
      });
    });
  }

  private deactivateAccount(account: AccountResponse): void {
    this.accountingService.deactivateAccount(account.id).subscribe({
      next: () => {
        this.showToast(`Account "${account.name}" deactivated.`);
        this.loadAccounts();
      },
      error: (err) => this.showError(err, 'Failed to deactivate account.'),
    });
  }

  private reactivateAccount(account: AccountResponse): void {
    this.accountingService.updateAccount(account.id, { is_active: true }).subscribe({
      next: () => {
        this.showToast(`Account "${account.name}" reactivated.`);
        this.loadAccounts();
      },
      error: (err) => this.showError(err, 'Failed to reactivate account.'),
    });
  }

  protected seedDefaultCategories(): void {
    this.seedingCategories.set(true);
    this.accountingService.seedDefaultCategories().subscribe({
      next: (seeded) => {
        this.seedingCategories.set(false);
        this.categories.set(seeded);
        this.showToast(`Seeded ${seeded.length} default category groups.`);
      },
      error: (err) => {
        this.seedingCategories.set(false);
        this.showError(err, 'Failed to seed default categories.');
      },
    });
  }

  private loadData(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    forkJoin({
      accounts: this.accountingService.getAccounts({
        includeInactive: this.includeInactive(),
      }),
      categories: this.accountingService.getCategories(),
      bills: this.accountingService.getCreditCardBills(),
      liquidity: this.accountingService.getLiquiditySummary(),
    }).subscribe({
      next: ({ accounts, categories, bills, liquidity }) => {
        this.accounts.set(accounts);
        this.categories.set(categories);
        this.creditCardBills.set(bills);
        this.liquiditySummary.set(liquidity);
        this.loading.set(false);
      },
      error: (err) => {
        this.loading.set(false);
        this.errorMessage.set(
          err?.error?.detail || err?.message || 'Unable to load accounting data.',
        );
      },
    });
  }

  private loadCreditCardBills(): void {
    this.accountingService.getCreditCardBills().subscribe({
      next: (bills) => this.creditCardBills.set(bills),
      error: (err) => this.showError(err, 'Unable to load credit card projections.'),
    });
  }

  private loadLiquiditySummary(): void {
    this.accountingService.getLiquiditySummary().subscribe({
      next: (liquidity) => this.liquiditySummary.set(liquidity),
      error: () => {
        // Keep previously loaded summary on transient refresh failure.
      },
    });
  }

  private loadAccounts(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    this.accountingService.getAccounts({ includeInactive: this.includeInactive() }).subscribe({
      next: (accounts) => {
        this.accounts.set(accounts);
        this.loading.set(false);
        this.loadLiquiditySummary();
      },
      error: (err) => {
        this.loading.set(false);
        this.errorMessage.set(err?.error?.detail || err?.message || 'Unable to load accounts.');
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
