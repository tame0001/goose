import { DecimalPipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatChipsModule } from '@angular/material/chips';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { CategoryResponse, CategoryType } from '../../../core/models/accounting.model';
import { AccountingService } from '../../../core/services/accounting.service';
import {
  CategoryFormDialogComponent,
  CategoryFormDialogData,
  CategoryFormDialogResult,
} from './category-form-dialog/category-form-dialog.component';

interface CategorySection {
  type: CategoryType;
  label: string;
  groups: CategoryResponse[];
}

@Component({
  selector: 'app-accounting-settings',
  imports: [
    DecimalPipe,
    MatButtonModule,
    MatCardModule,
    MatChipsModule,
    MatDialogModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatSnackBarModule,
  ],
  templateUrl: './accounting-settings.component.html',
  styleUrl: './accounting-settings.component.scss',
})
export class AccountingSettingsComponent implements OnInit {
  private readonly accountingService = inject(AccountingService);
  private readonly dialog = inject(MatDialog);
  private readonly snackBar = inject(MatSnackBar);

  protected readonly typeFilterOptions: { value: CategoryType | 'all'; label: string }[] = [
    { value: 'all', label: 'All' },
    { value: 'expense', label: 'Expense' },
    { value: 'income', label: 'Income' },
  ];

  protected readonly categories = signal<CategoryResponse[]>([]);
  protected readonly selectedTypeFilter = signal<CategoryType | 'all'>('all');
  protected readonly expandedGroupIds = signal<ReadonlySet<number>>(new Set());
  protected readonly loading = signal(false);
  protected readonly errorMessage = signal<string | null>(null);

  protected readonly hasCategories = computed(() => this.categories().length > 0);

  protected readonly sections = computed<CategorySection[]>(() => {
    const filter = this.selectedTypeFilter();
    const all = this.categories();
    const defs: { type: CategoryType; label: string }[] = [
      { type: 'expense', label: 'Expense Categories' },
      { type: 'income', label: 'Income Categories' },
    ];
    return defs
      .filter((def) => filter === 'all' || filter === def.type)
      .map((def) => ({
        type: def.type,
        label: def.label,
        groups: all
          .filter((cat) => cat.category_type === def.type)
          .map((group) => ({
            ...group,
            children: [...group.children].sort((a, b) => a.name.localeCompare(b.name)),
          }))
          .sort((a, b) => a.name.localeCompare(b.name)),
      }));
  });

  ngOnInit(): void {
    this.loadCategories();
  }

  protected onFilterChange(value: CategoryType | 'all' | undefined): void {
    this.selectedTypeFilter.set(value ?? 'all');
  }

  protected isGroupExpanded(groupId: number): boolean {
    return this.expandedGroupIds().has(groupId);
  }

  protected toggleGroup(groupId: number): void {
    this.expandedGroupIds.update((current) => {
      const next = new Set(current);
      if (next.has(groupId)) {
        next.delete(groupId);
      } else {
        next.add(groupId);
      }
      return next;
    });
  }

  protected openCreateGroupDialog(defaultType?: CategoryType): void {
    const filter = this.selectedTypeFilter();
    const resolvedType: CategoryType = defaultType ?? (filter === 'income' ? 'income' : 'expense');
    this.openDialog({
      parentGroups: this.categories(),
      defaultType: resolvedType,
    });
  }

  protected openCreateChildDialog(parent: CategoryResponse): void {
    this.openDialog({
      parentGroups: this.categories(),
      defaultType: parent.category_type,
      defaultParentId: parent.id,
    });
  }

  protected openEditDialog(category: CategoryResponse, hasChildren: boolean): void {
    this.openDialog({
      parentGroups: this.categories(),
      category,
      hasChildren,
    });
  }

  protected deleteCategory(category: CategoryResponse): void {
    this.accountingService.deleteCategory(category.id).subscribe({
      next: () => {
        this.showToast(`Deleted "${category.name}".`);
        this.loadCategories();
      },
      error: (err) => this.showError(err, `Failed to delete "${category.name}".`),
    });
  }

  private openDialog(data: CategoryFormDialogData): void {
    const ref = this.dialog.open<
      CategoryFormDialogComponent,
      CategoryFormDialogData,
      CategoryFormDialogResult
    >(CategoryFormDialogComponent, {
      data,
      autoFocus: 'first-tabbable',
    });

    ref.afterClosed().subscribe((result) => {
      if (!result) {
        return;
      }
      if (result.mode === 'create') {
        const parentId = result.payload.parent_id ?? null;
        this.accountingService.createCategory(result.payload).subscribe({
          next: (created) => {
            if (parentId !== null) {
              this.expandedGroupIds.update((current) => {
                const next = new Set(current);
                next.add(parentId);
                return next;
              });
            }
            this.showToast(`Created "${created.name}".`);
            this.loadCategories();
          },
          error: (err) => this.showError(err, 'Failed to create category.'),
        });
        return;
      }
      this.accountingService.updateCategory(result.categoryId, result.payload).subscribe({
        next: (updated) => {
          this.showToast(`Updated "${updated.name}".`);
          this.loadCategories();
        },
        error: (err) => this.showError(err, 'Failed to update category.'),
      });
    });
  }

  private loadCategories(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    this.accountingService.getCategories({ flat: false }).subscribe({
      next: (categories) => {
        this.categories.set(categories);
        this.loading.set(false);
      },
      error: (err) => {
        this.loading.set(false);
        this.errorMessage.set(err?.error?.detail || err?.message || 'Unable to load categories.');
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
