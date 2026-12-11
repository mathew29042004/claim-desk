import { Component, input, output } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { LoadState } from '../core/models';

// shows loading / error / empty for a list, nothing when there are rows
@Component({
  selector: 'app-list-state',
  imports: [MatButtonModule, MatProgressSpinnerModule],
  template: `
    @if (state() === 'loading') {
      <div class="box" role="status">
        <mat-spinner diameter="28" aria-label="Loading" />
      </div>
    } @else if (state() === 'error') {
      <div class="box" role="alert">
        <p>Could not load the list.</p>
        <button mat-stroked-button type="button" (click)="retry.emit()">Try again</button>
      </div>
    } @else if (empty()) {
      <p class="box">{{ emptyText() }}</p>
    }
  `,
  styles: `
    .box {
      display: flex;
      flex-direction: column;
      align-items: center;
      margin: 0;
      padding: 32px 24px;
      color: var(--muted);
    }
  `,
})
export class ListState {
  state = input.required<LoadState>();
  empty = input.required<boolean>();
  emptyText = input.required<string>();
  retry = output<void>();
}
