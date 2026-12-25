import { Routes } from '@angular/router';
import { AccountingShellComponent } from './accounting-shell/accounting-shell.component';

export const accountingRoutes: Routes = [
  {
    path: '',
    component: AccountingShellComponent,
    children: [
      {
        path: 'overview',
        loadComponent: () =>
          import('./overview/accounting-overview.component').then(
            (m) => m.AccountingOverviewComponent,
          ),
      },
      {
        path: 'accounts',
        loadComponent: () =>
          import('./accounts/accounting-accounts.component').then(
            (m) => m.AccountingAccountsComponent,
          ),
      },
      {
        path: 'transactions',
        loadComponent: () =>
          import('./transactions/accounting-transactions.component').then(
            (m) => m.AccountingTransactionsComponent,
          ),
      },
      {
        path: 'analytics',
        loadComponent: () =>
          import('./analytics/accounting-analytics.component').then(
            (m) => m.AccountingAnalyticsComponent,
          ),
      },
      {
        path: 'recurring',
        loadComponent: () =>
          import('./recurring/accounting-recurring.component').then(
            (m) => m.AccountingRecurringComponent,
          ),
      },
      {
        path: 'settings',
        loadComponent: () =>
          import('./settings/accounting-settings.component').then(
            (m) => m.AccountingSettingsComponent,
          ),
      },
      { path: '', redirectTo: 'overview', pathMatch: 'full' },
    ],
  },
];
