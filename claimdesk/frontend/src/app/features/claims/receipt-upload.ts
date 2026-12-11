import { HttpEventType } from '@angular/common/http';
import { Component, inject, input, output, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { errorMessage } from '../../core/api-error';
import { Claim } from '../../core/models';
import { BILL_TYPES, checkBill } from './bill-file';
import { ClaimsApi } from './claims-api';

// file picker + progress bar for the receipt of one line.
// a file can also be dropped on it (a screenshot from the desktop for example)
@Component({
  selector: 'app-receipt-upload',
  imports: [MatButtonModule, MatProgressBarModule],
  host: {
    '[class.over]': 'dragging()',
    '(dragover)': 'dragOver($event)',
    '(dragleave)': 'dragging.set(false)',
    '(drop)': 'drop($event)',
  },
  template: `
    <input
      #picker
      class="picker"
      type="file"
      [accept]="types"
      [attr.aria-label]="label()"
      (change)="choose(picker)"
    />
    <button
      mat-stroked-button
      type="button"
      [disabled]="progress() !== null"
      (click)="picker.click()"
    >
      {{ hasReceipt() ? 'Replace bill' : 'Upload bill' }}
    </button>
    <span class="hint">Photo, screenshot or PDF. Or drop it here.</span>
    @if (progress() !== null) {
      <mat-progress-bar
        mode="determinate"
        [value]="progress()"
        [attr.aria-label]="'Uploading, ' + progress() + '%'"
      />
    }
    @if (error()) {
      <p class="error-text" role="alert">{{ error() }}</p>
    }
  `,
  styles: `
    :host {
      display: flex;
      flex-direction: column;
      gap: 6px;
      align-items: flex-start;
    }
    :host(.over) {
      outline: 2px dashed var(--accent);
      outline-offset: 4px;
      border-radius: 8px;
    }
    .picker {
      display: none;
    }
    .hint {
      color: var(--muted);
      font-size: 12px;
    }
    mat-progress-bar {
      width: 140px;
    }
    .error-text {
      font-size: 13px;
    }
  `,
})
export class ReceiptUpload {
  private api = inject(ClaimsApi);

  claimId = input.required<number>();
  lineId = input.required<number>();
  label = input('Receipt file');
  hasReceipt = input(false);
  uploaded = output<Claim>();

  types = BILL_TYPES;
  progress = signal<number | null>(null);
  error = signal('');
  dragging = signal(false);

  dragOver(event: DragEvent) {
    if (this.progress() === null) {
      event.preventDefault();
      this.dragging.set(true);
    }
  }

  drop(event: DragEvent) {
    event.preventDefault();
    this.dragging.set(false);
    const file = event.dataTransfer?.files[0];
    if (file && this.progress() === null) {
      this.upload(file);
    }
  }

  choose(picker: HTMLInputElement) {
    const file = picker.files?.[0];
    picker.value = '';
    if (file) {
      this.upload(file);
    }
  }

  async upload(file: File) {
    this.error.set('');
    const bill = await checkBill(file);
    if (typeof bill === 'string') {
      this.error.set(bill);
      return;
    }
    this.progress.set(0);
    this.api.upload(this.claimId(), this.lineId(), bill).subscribe({
      next: (event) => {
        if (event.type === HttpEventType.UploadProgress && event.total) {
          this.progress.set(Math.round((100 * event.loaded) / event.total));
        }
        if (event.type === HttpEventType.Response && event.body) {
          this.progress.set(null);
          this.uploaded.emit(event.body);
        }
      },
      error: (error) => {
        this.progress.set(null);
        this.error.set(errorMessage(error));
      },
    });
  }
}
