import { Component, inject } from '@angular/core';
import { FormControl, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { Claim } from '../core/models';
import { RupeesPipe } from './money';

export type Action = 'Approve' | 'Return' | 'Reject' | 'Pay';

export interface DecisionData {
  action: Action;
  claim: Claim;
  hint?: string;
}

// returns the note ('' if none), or undefined if the user clicks back
@Component({
  selector: 'app-decision-dialog',
  imports: [
    ReactiveFormsModule,
    RupeesPipe,
    MatButtonModule,
    MatDialogModule,
    MatFormFieldModule,
    MatInputModule,
  ],
  template: `
    <h2 mat-dialog-title>{{ data.action }} this claim?</h2>
    <mat-dialog-content>
      <p>
        {{ data.claim.employee_name }}, "{{ data.claim.title }}",
        <strong>{{ data.claim.total | rupees }}</strong>
      </p>
      @if (data.hint) {
        <p class="hint">{{ data.hint }}</p>
      }
      @if (needsNote) {
        <mat-form-field>
          <mat-label>Note for {{ data.claim.employee_name }}</mat-label>
          <textarea matInput rows="3" [formControl]="note"></textarea>
          <mat-error>Write a note</mat-error>
        </mat-form-field>
      }
    </mat-dialog-content>
    <mat-dialog-actions>
      <button mat-button type="button" [mat-dialog-close]="undefined">Back</button>
      <button mat-flat-button type="button" (click)="confirm()">{{ data.action }}</button>
    </mat-dialog-actions>
  `,
  styles: `
    .hint {
      padding: 10px 12px;
      border-radius: 8px;
      background: var(--warm);
      color: var(--warm-text);
    }
    mat-form-field {
      width: 100%;
    }
  `,
})
export class DecisionDialog {
  private dialog = inject<MatDialogRef<DecisionDialog, string>>(MatDialogRef);
  data = inject<DecisionData>(MAT_DIALOG_DATA);

  // return and reject tell the employee why
  needsNote = this.data.action === 'Return' || this.data.action === 'Reject';

  // \S = needs at least one non-space character
  note = new FormControl('', {
    nonNullable: true,
    validators: [Validators.required, Validators.pattern(/\S/), Validators.maxLength(200)],
  });

  confirm() {
    if (this.needsNote && this.note.invalid) {
      this.note.markAsTouched();
      return;
    }
    this.dialog.close(this.note.value.trim());
  }
}
