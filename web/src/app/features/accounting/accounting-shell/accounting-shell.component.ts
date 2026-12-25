import { Component } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { MatTabsModule } from '@angular/material/tabs';
import { MatIconModule } from '@angular/material/icon';

interface AccountingNavTab {
  label: string;
  route: string;
  icon: string;
}

@Component({
  selector: 'app-accounting-shell',
  imports: [RouterOutlet, RouterLink, RouterLinkActive, MatTabsModule, MatIconModule],
  templateUrl: './accounting-shell.component.html',
  styleUrl: './accounting-shell.component.scss',
})
export class AccountingShellComponent {
  protected readonly tabs: AccountingNavTab[] = [
    { label: 'Dashboard', route: 'overview', icon: 'dashboard' },
    { label: 'Accounts', route: 'accounts', icon: 'account_balance' },
    { label: 'Transactions', route: 'transactions', icon: 'receipt_long' },
    { label: 'Analytics', route: 'analytics', icon: 'analytics' },
    { label: 'Recurring', route: 'recurring', icon: 'event_repeat' },
    { label: 'Settings', route: 'settings', icon: 'settings' },
  ];
}
