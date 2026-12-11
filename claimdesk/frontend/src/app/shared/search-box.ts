import { Component, output } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormControl, ReactiveFormsModule } from '@angular/forms';
import { debounceTime, distinctUntilChanged } from 'rxjs';

// search on the claim title, waits until the user stops typing
@Component({
  selector: 'app-search-box',
  imports: [ReactiveFormsModule],
  template: `
    <label class="search">
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4" />
      </svg>
      <input
        type="search"
        placeholder="Search titles"
        aria-label="Search titles"
        maxlength="100"
        [formControl]="text"
      />
    </label>
  `,
  styles: `
    .search {
      display: flex;
      align-items: center;
      gap: 8px;
      width: 260px;
      max-width: 100%;
      padding: 0 12px;
      border: 1px solid var(--border);
      border-radius: 10px;
      background: white;
    }
    .search:focus-within {
      border-color: var(--accent);
    }
    svg {
      flex: none;
      width: 18px;
      height: 18px;
      fill: none;
      stroke: var(--muted);
      stroke-width: 2;
      stroke-linecap: round;
    }
    input {
      flex: 1;
      min-width: 0;
      height: 40px;
      border: 0;
      outline: 0;
      background: none;
      font: inherit;
      font-size: 14px;
    }
  `,
})
export class SearchBox {
  changed = output<string>();
  text = new FormControl('', { nonNullable: true });

  constructor() {
    this.text.valueChanges
      .pipe(debounceTime(300), distinctUntilChanged(), takeUntilDestroyed())
      .subscribe((value) => this.changed.emit(value.trim()));
  }
}
