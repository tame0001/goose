import { Routes } from '@angular/router';

export const routes: Routes = [
  {
    path: 'stock/new',
    loadComponent: () =>
      import('./features/stocks/stock-create/stock-create.component').then(
        (m) => m.StockCreateComponent,
      ),
  },
  { path: '', redirectTo: 'stock/new', pathMatch: 'full' },
];
