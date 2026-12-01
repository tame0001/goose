import { Routes } from '@angular/router';
import { StockCreateComponent } from './features/stocks/stock-create/stock-create.component';

export const routes: Routes = [
  { path: 'stock/new', component: StockCreateComponent },
  { path: '', redirectTo: 'stock/new', pathMatch: 'full' },
];
