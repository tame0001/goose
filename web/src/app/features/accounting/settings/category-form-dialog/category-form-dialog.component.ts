import { Component, computed, inject, signal } from '@angular/core';
import {
  AbstractControl,
  FormBuilder,
  ReactiveFormsModule,
  ValidationErrors,
  Validators,
} from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import {
  CategoryCreateRequest,
  CategoryResponse,
  CategoryType,
  CategoryUpdateRequest,
} from '../../../../core/models/accounting.model';

export interface CategoryFormDialogData {
  parentGroups: CategoryResponse[];
  category?: CategoryResponse;
  defaultType?: CategoryType;
  defaultParentId?: number | null;
  hasChildren?: boolean;
}

export type CategoryFormDialogResult =
  | { mode: 'create'; payload: CategoryCreateRequest }
  | { mode: 'edit'; categoryId: number; payload: CategoryUpdateRequest };

function nonBlankValidator(control: AbstractControl): ValidationErrors | null {
  const value = control.value;
  if (typeof value === 'string' && value.length > 0 && value.trim().length === 0) {
    return { required: true };
  }
  return null;
}

function optionalNonNegativeAmount(control: AbstractControl): ValidationErrors | null {
  const raw = typeof control.value === 'string' ? control.value.trim() : '';
  if (!raw) {
    return null;
  }
  return /^\d+(\.\d{1,2})?$/.test(raw) ? null : { amount: true };
}

@Component({
  selector: 'app-category-form-dialog',
  imports: [
    ReactiveFormsModule,
    MatButtonModule,
    MatDialogModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatSelectModule,
  ],
  templateUrl: './category-form-dialog.component.html',
  styleUrl: './category-form-dialog.component.scss',
})
export class CategoryFormDialogComponent {
  private readonly fb = inject(FormBuilder);
  private readonly dialogRef = inject(
    MatDialogRef<CategoryFormDialogComponent, CategoryFormDialogResult>,
  );
  protected readonly data = inject<CategoryFormDialogData>(MAT_DIALOG_DATA);

  protected readonly editingCategory = this.data.category ?? null;
  protected readonly isEditMode = this.editingCategory !== null;
  protected readonly hasChildren = Boolean(this.data.hasChildren);
  protected readonly lockType = this.isEditMode || this.data.defaultParentId !== undefined;

  protected readonly typeOptions: { value: CategoryType; label: string }[] = [
    { value: 'expense', label: 'Expense' },
    { value: 'income', label: 'Income' },
  ];

  private readonly initialType: CategoryType =
    this.editingCategory?.category_type ?? this.data.defaultType ?? 'expense';
  private readonly initialParentId: number | null =
    this.editingCategory?.parent_id ?? this.data.defaultParentId ?? null;

  protected readonly selectedType = signal<CategoryType>(this.initialType);
  protected readonly iconPreview = signal<string>((this.editingCategory?.icon ?? '').trim());

  protected readonly availableParents = computed(() => {
    const type = this.selectedType();
    const excludeId = this.editingCategory?.id;
    return this.data.parentGroups
      .filter((group) => group.category_type === type && group.id !== excludeId)
      .sort((a, b) => a.name.localeCompare(b.name));
  });

  protected readonly dialogTitle = computed(() => {
    if (this.editingCategory) {
      return this.editingCategory.parent_id === null ? 'Edit Category Group' : 'Edit Subcategory';
    }
    return this.initialParentId !== null ? 'Add Subcategory' : 'Add Category Group';
  });

  protected readonly form = this.fb.group({
    category_type: [{ value: this.initialType, disabled: this.lockType }, [Validators.required]],
    parent_id: [{ value: this.initialParentId, disabled: this.hasChildren }],
    name: [
      this.editingCategory?.name ?? '',
      [Validators.required, nonBlankValidator, Validators.maxLength(100)],
    ],
    icon: [this.editingCategory?.icon ?? '', [Validators.maxLength(50)]],
    monthly_budget: [this.editingCategory?.monthly_budget ?? '', [optionalNonNegativeAmount]],
  });

  constructor() {
    this.form.controls.category_type.valueChanges.subscribe((type) => {
      if (!type) {
        return;
      }
      this.selectedType.set(type);
      const currentParent = this.form.controls.parent_id.value;
      if (currentParent !== null && !this.availableParents().some((p) => p.id === currentParent)) {
        this.form.controls.parent_id.setValue(null);
      }
    });

    this.form.controls.icon.valueChanges.subscribe((val) => {
      this.iconPreview.set((val ?? '').trim());
    });
  }

  protected onCancel(): void {
    this.dialogRef.close();
  }

  protected onSubmit(): void {
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }

    const raw = this.form.getRawValue();
    const type = raw.category_type!;
    const icon = raw.icon?.trim() || null;
    const budgetRaw = raw.monthly_budget?.trim() ?? '';
    const monthlyBudget = type === 'expense' && budgetRaw.length > 0 ? budgetRaw : null;

    if (this.editingCategory) {
      const payload: CategoryUpdateRequest = {
        name: raw.name!.trim(),
        parent_id: this.hasChildren ? null : (raw.parent_id ?? null),
        icon,
        monthly_budget: monthlyBudget,
      };
      this.dialogRef.close({
        mode: 'edit',
        categoryId: this.editingCategory.id,
        payload,
      });
      return;
    }

    const payload: CategoryCreateRequest = {
      name: raw.name!.trim(),
      category_type: type,
      parent_id: raw.parent_id ?? null,
      icon,
      monthly_budget: monthlyBudget,
    };
    this.dialogRef.close({ mode: 'create', payload });
  }
}
