import { Component, computed, inject } from '@angular/core';
import {
  AbstractControl,
  FormBuilder,
  ReactiveFormsModule,
  ValidationErrors,
  Validators,
} from '@angular/forms';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { MatButtonModule } from '@angular/material/button';
import { CategoryResponse } from '../../../../core/models/accounting.model';

export interface CategoryBudgetDialogData {
  categories: CategoryResponse[];
  selectedCategoryId?: number;
  currentBudget?: string | null;
}

export interface CategoryBudgetDialogResult {
  categoryId: number;
  monthlyBudget: string | null;
}

function optionalNonNegativeAmount(control: AbstractControl): ValidationErrors | null {
  const raw = typeof control.value === 'string' ? control.value.trim() : '';
  if (!raw) {
    return null;
  }
  return /^\d+(\.\d{1,2})?$/.test(raw) ? null : { amount: true };
}

@Component({
  selector: 'app-category-budget-dialog',
  imports: [
    ReactiveFormsModule,
    MatDialogModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
    MatButtonModule,
  ],
  templateUrl: './category-budget-dialog.component.html',
  styleUrl: './category-budget-dialog.component.scss',
})
export class CategoryBudgetDialogComponent {
  private readonly fb = inject(FormBuilder);
  private readonly dialogRef = inject(
    MatDialogRef<CategoryBudgetDialogComponent, CategoryBudgetDialogResult>,
  );
  protected readonly data = inject<CategoryBudgetDialogData>(MAT_DIALOG_DATA);

  protected readonly isEditingExisting = this.data.selectedCategoryId !== undefined;

  protected readonly categoryOptions = computed(() => {
    const nameById = new Map<number, string>();
    for (const cat of this.data.categories) {
      nameById.set(cat.id, cat.name);
    }
    return this.data.categories
      .map((cat) => ({
        id: cat.id,
        label:
          cat.parent_id !== null && nameById.has(cat.parent_id)
            ? `${nameById.get(cat.parent_id)} › ${cat.name}`
            : cat.name,
      }))
      .sort((a, b) => a.label.localeCompare(b.label));
  });

  protected readonly form = this.fb.group({
    category_id: [
      {
        value: this.data.selectedCategoryId ?? this.categoryOptions()[0]?.id ?? null,
        disabled: this.isEditingExisting,
      },
      [Validators.required],
    ],
    monthly_budget: [this.data.currentBudget ?? '', [optionalNonNegativeAmount]],
  });

  protected onCancel(): void {
    this.dialogRef.close();
  }

  protected onSubmit(): void {
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }

    const raw = this.form.getRawValue();
    const trimmed = raw.monthly_budget?.trim() ?? '';
    this.dialogRef.close({
      categoryId: raw.category_id!,
      monthlyBudget: trimmed.length > 0 ? trimmed : null,
    });
  }
}
