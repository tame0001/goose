import { CurrencyPipe, DatePipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatSelectModule } from '@angular/material/select';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { MatTableModule } from '@angular/material/table';
import { forkJoin, switchMap } from 'rxjs';
import {
  AccountResponse,
  CategoryResponse,
  TransactionListFilters,
  TransactionResponse,
  TransactionType,
} from '../../../core/models/accounting.model';
import { AccountingService } from '../../../core/services/accounting.service';
import {
  TransactionFormDialogComponent,
  TransactionFormDialogData,
  TransactionFormDialogResult,
} from './transaction-form-dialog/transaction-form-dialog.component';

@Component({
  selector: 'app-accounting-transactions',
  imports: [
    CurrencyPipe,
    DatePipe,
    MatButtonModule,
    MatCardModule,
    MatDialogModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatProgressSpinnerModule,
    MatSelectModule,
    MatSnackBarModule,
    MatTableModule,
  ],
  templateUrl: './accounting-transactions.component.html',
  styleUrl: './accounting-transactions.component.scss',
})
export class AccountingTransactionsComponent implements OnInit {
  private readonly accountingService = inject(AccountingService);
  private readonly dialog = inject(MatDialog);
  private readonly snackBar = inject(MatSnackBar);

  protected readonly displayedColumns = [
    'date',
    'payee',
    'account',
    'category',
    'status',
    'amount',
    'actions',
  ];

  protected readonly accounts = signal<AccountResponse[]>([]);
  protected readonly categories = signal<CategoryResponse[]>([]);
  protected readonly transactions = signal<TransactionResponse[]>([]);
  protected readonly loading = signal(false);
  protected readonly errorMessage = signal<string | null>(null);

  protected readonly selectedAccountId = signal<number | null>(null);
  protected readonly selectedCategoryId = signal<number | null>(null);
  protected readonly selectedType = signal<TransactionType | null>(null);
  protected readonly startDate = signal('');
  protected readonly endDate = signal('');
  protected readonly searchText = signal('');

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

  protected readonly categoryOptions = computed(() => {
    const nameById = new Map<number, string>();
    for (const cat of this.categories()) {
      nameById.set(cat.id, cat.name);
    }
    return this.categories()
      .map((cat) => ({
        id: cat.id,
        label:
          cat.parent_id !== null && nameById.has(cat.parent_id)
            ? `${nameById.get(cat.parent_id)} › ${cat.name}`
            : cat.name,
      }))
      .sort((a, b) => a.label.localeCompare(b.label));
  });

  protected readonly categoryLabelById = computed(() => {
    const map = new Map<number, string>();
    for (const opt of this.categoryOptions()) {
      map.set(opt.id, opt.label);
    }
    return map;
  });

  protected readonly hasActiveFilters = computed(
    () =>
      this.selectedAccountId() !== null ||
      this.selectedCategoryId() !== null ||
      this.selectedType() !== null ||
      this.startDate().length > 0 ||
      this.endDate().length > 0 ||
      this.searchText().trim().length > 0,
  );

  ngOnInit(): void {
    this.loadInitialData();
  }

  protected accountDisplay(tx: TransactionResponse): string {
    const src = this.accountById().get(tx.account_id);
    const srcName = src?.name ?? `#${tx.account_id}`;
    if (tx.transaction_type === 'transfer' && tx.destination_account_id !== null) {
      const dst = this.accountById().get(tx.destination_account_id);
      const dstName = dst?.name ?? `#${tx.destination_account_id}`;
      return `${srcName} → ${dstName}`;
    }
    return srcName;
  }

  protected categoryDisplay(tx: TransactionResponse): string {
    if (tx.transaction_type === 'transfer') {
      return 'Transfer';
    }
    if (tx.category_id === null) {
      return 'Uncategorized';
    }
    return this.categoryLabelById().get(tx.category_id) ?? `#${tx.category_id}`;
  }

  protected accountCurrency(tx: TransactionResponse): string {
    return this.accountById().get(tx.account_id)?.currency ?? 'USD';
  }

  protected amountPrefix(tx: TransactionResponse): string {
    if (tx.transaction_type === 'income') {
      return '+';
    }
    if (tx.transaction_type === 'expense') {
      return '-';
    }
    return '';
  }

  protected applyFilters(): void {
    this.loadTransactions();
  }

  protected clearFilters(): void {
    this.selectedAccountId.set(null);
    this.selectedCategoryId.set(null);
    this.selectedType.set(null);
    this.startDate.set('');
    this.endDate.set('');
    this.searchText.set('');
    this.loadTransactions();
  }

  protected openCreateDialog(): void {
    const ref = this.dialog.open<
      TransactionFormDialogComponent,
      TransactionFormDialogData,
      TransactionFormDialogResult
    >(TransactionFormDialogComponent, {
      data: { accounts: this.accounts(), categories: this.categories() },
      autoFocus: 'first-tabbable',
    });

    ref.afterClosed().subscribe((result) => {
      if (result?.mode !== 'create') {
        return;
      }
      if (result.feeExpensePayload) {
        const feePayload = result.feeExpensePayload;
        this.accountingService
          .createTransaction(result.payload)
          .pipe(switchMap(() => this.accountingService.createTransaction(feePayload)))
          .subscribe({
            next: () => {
              this.showToast('Transfer and fee/interest expense added.');
              this.reloadAfterMutation();
            },
            error: (err) => this.showError(err, 'Failed to add transfer or fee/interest expense.'),
          });
        return;
      }
      this.accountingService.createTransaction(result.payload).subscribe({
        next: () => {
          this.showToast('Transaction added.');
          this.reloadAfterMutation();
        },
        error: (err) => this.showError(err, 'Failed to add transaction.'),
      });
    });
  }

  protected openEditDialog(tx: TransactionResponse): void {
    const ref = this.dialog.open<
      TransactionFormDialogComponent,
      TransactionFormDialogData,
      TransactionFormDialogResult
    >(TransactionFormDialogComponent, {
      data: { accounts: this.accounts(), categories: this.categories(), transaction: tx },
      autoFocus: 'first-tabbable',
    });

    ref.afterClosed().subscribe((result) => {
      if (result?.mode !== 'edit') {
        return;
      }
      this.accountingService.updateTransaction(result.transactionId, result.payload).subscribe({
        next: () => {
          this.showToast('Transaction updated.');
          this.reloadAfterMutation();
        },
        error: (err) => this.showError(err, 'Failed to update transaction.'),
      });
    });
  }

  protected deleteTransaction(tx: TransactionResponse): void {
    this.accountingService.deleteTransaction(tx.id).subscribe({
      next: () => {
        this.showToast(`Deleted "${tx.payee}".`);
        this.reloadAfterMutation();
      },
      error: (err) => this.showError(err, 'Failed to delete transaction.'),
    });
  }

  private buildFilters(): TransactionListFilters {
    const filters: TransactionListFilters = {};
    const accountId = this.selectedAccountId();
    const categoryId = this.selectedCategoryId();
    const type = this.selectedType();
    const start = this.startDate().trim();
    const end = this.endDate().trim();
    const search = this.searchText().trim();

    if (accountId !== null) {
      filters.account_id = accountId;
    }
    if (categoryId !== null) {
      filters.category_id = categoryId;
    }
    if (type !== null) {
      filters.transaction_type = type;
    }
    if (start) {
      filters.start_date = start;
    }
    if (end) {
      filters.end_date = end;
    }
    if (search) {
      filters.search = search;
    }
    return filters;
  }

  private loadInitialData(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    forkJoin({
      accounts: this.accountingService.getAccounts({ includeInactive: true }),
      categories: this.accountingService.getCategories({ flat: true }),
      transactions: this.accountingService.getTransactions(this.buildFilters()),
    }).subscribe({
      next: ({ accounts, categories, transactions }) => {
        this.accounts.set(accounts);
        this.categories.set(categories);
        this.transactions.set(transactions);
        this.loading.set(false);
      },
      error: (err) => {
        this.loading.set(false);
        this.errorMessage.set(err?.error?.detail || err?.message || 'Unable to load transactions.');
      },
    });
  }

  private loadTransactions(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    this.accountingService.getTransactions(this.buildFilters()).subscribe({
      next: (transactions) => {
        this.transactions.set(transactions);
        this.loading.set(false);
      },
      error: (err) => {
        this.loading.set(false);
        this.errorMessage.set(err?.error?.detail || err?.message || 'Unable to load transactions.');
      },
    });
  }

  private reloadAfterMutation(): void {
    forkJoin({
      accounts: this.accountingService.getAccounts({ includeInactive: true }),
      transactions: this.accountingService.getTransactions(this.buildFilters()),
    }).subscribe({
      next: ({ accounts, transactions }) => {
        this.accounts.set(accounts);
        this.transactions.set(transactions);
      },
      error: (err) => this.showError(err, 'Unable to refresh ledger.'),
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
