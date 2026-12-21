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
  AccountResponse,
  AccountType,
  CategoryResponse,
  CreditCardBillProjection,
  CreditCardProfileUpsertRequest,
  Currency,
  LIABILITY_ACCOUNT_TYPES,
  PAYMENT_STRATEGY_LABELS,
  PaymentStrategy,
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

interface CurrencyBalanceSummary {
  currency: Currency;
  liquidCash: number;
  liabilityDebt: number;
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

  protected readonly accounts = signal<AccountResponse[]>([]);
  protected readonly categories = signal<CategoryResponse[]>([]);
  protected readonly creditCardBills = signal<CreditCardBillProjection[]>([]);
  protected readonly includeDiscretionaryEstimate = signal(false);
  protected readonly loading = signal(false);
  protected readonly seedingCategories = signal(false);
  protected readonly includeInactive = signal(false);
  protected readonly errorMessage = signal<string | null>(null);

  protected readonly hasCategories = computed(() => this.categories().length > 0);
  protected readonly depositoryAccounts = computed(() =>
    this.accounts().filter(
      (account) => account.is_active && !LIABILITY_ACCOUNT_TYPES.has(account.account_type),
    ),
  );

  protected readonly currencySummaries = computed<CurrencyBalanceSummary[]>(() => {
    const map = new Map<Currency, CurrencyBalanceSummary>();
    for (const account of this.accounts()) {
      if (!account.is_active) {
        continue;
      }
      const existing = map.get(account.currency) ?? {
        currency: account.currency,
        liquidCash: 0,
        liabilityDebt: 0,
      };
      const bal = Number(account.current_balance);
      if (LIABILITY_ACCOUNT_TYPES.has(account.account_type)) {
        existing.liabilityDebt += bal;
      } else {
        existing.liquidCash += bal;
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

  protected strategyLabel(strategy: PaymentStrategy): string {
    return PAYMENT_STRATEGY_LABELS[strategy];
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

  protected onToggleDiscretionary(checked: boolean): void {
    this.includeDiscretionaryEstimate.set(checked);
    this.loadCreditCardBills();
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

  protected deactivateAccount(account: AccountResponse): void {
    this.accountingService.deactivateAccount(account.id).subscribe({
      next: () => {
        this.showToast(`Account "${account.name}" deactivated.`);
        this.loadAccounts();
      },
      error: (err) => this.showError(err, 'Failed to deactivate account.'),
    });
  }

  protected reactivateAccount(account: AccountResponse): void {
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
      bills: this.accountingService.getCreditCardBills({
        includeDiscretionaryEstimate: this.includeDiscretionaryEstimate(),
      }),
    }).subscribe({
      next: ({ accounts, categories, bills }) => {
        this.accounts.set(accounts);
        this.categories.set(categories);
        this.creditCardBills.set(bills);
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
    this.accountingService
      .getCreditCardBills({
        includeDiscretionaryEstimate: this.includeDiscretionaryEstimate(),
      })
      .subscribe({
        next: (bills) => this.creditCardBills.set(bills),
        error: (err) => this.showError(err, 'Unable to load credit card projections.'),
      });
  }

  private loadAccounts(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    this.accountingService.getAccounts({ includeInactive: this.includeInactive() }).subscribe({
      next: (accounts) => {
        this.accounts.set(accounts);
        this.loading.set(false);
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
