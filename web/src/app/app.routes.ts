import { Routes } from '@angular/router';

export const routes: Routes = [
  {
    path: 'stock/new',
    loadComponent: () =>
      import('./features/stocks/stock-create/stock-create.component').then(
        (m) => m.StockCreateComponent,
      ),
  },
  {
    path: 'accounting',
    loadChildren: () =>
      import('./features/accounting/accounting.routes').then((m) => m.accountingRoutes),
  },
  { path: '', redirectTo: 'accounting/overview', pathMatch: 'full' },
];
