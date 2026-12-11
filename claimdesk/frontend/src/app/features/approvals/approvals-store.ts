import { Injectable, inject, signal } from '@angular/core';
import { MatSnackBar } from '@angular/material/snack-bar';
import { Observable } from 'rxjs';
import { errorMessage } from '../../core/api-error';
import { Claim, ClaimStatus, LoadState } from '../../core/models';
import { ClaimsApi } from '../claims/claims-api';

export type Queue = 'team' | 'finance';

// manager queue = SUBMITTED claims of the team, finance queue = MANAGER_APPROVED
const STATUS: Record<Queue, ClaimStatus> = { team: 'SUBMITTED', finance: 'MANAGER_APPROVED' };

@Injectable()
export class ApprovalsStore {
  private api = inject(ClaimsApi);
  private snackBar = inject(MatSnackBar);
  private queue: Queue = 'team';
  private search = '';

  claims = signal<Claim[]>([]);
  state = signal<LoadState>('loading');

  load(queue: Queue = this.queue) {
    this.queue = queue;
    this.state.set('loading');
    this.api.list(queue, STATUS[queue], null, 100, this.search).subscribe({
      next: (page) => {
        this.claims.set(page.items);
        this.state.set('success');
      },
      error: () => this.state.set('error'),
    });
  }

  setSearch(text: string) {
    this.search = text;
    this.load();
  }

  approve(claim: Claim) {
    const text =
      this.queue === 'team' && claim.needs_finance ? 'Sent to finance' : 'Claim approved';
    this.decide(claim, this.api.approve(claim), text);
  }

  sendBack(claim: Claim, action: 'return' | 'reject', note: string) {
    const text = action === 'return' ? 'Claim returned' : 'Claim rejected';
    this.decide(claim, this.api.sendBack(claim, action, note), text);
  }

  private decide(claim: Claim, call: Observable<Claim>, doneText: string) {
    // remove the row straight away, add it back if the server says no
    const index = this.claims().indexOf(claim);
    this.claims.update((list) => list.filter((item) => item !== claim));
    call.subscribe({
      next: () => this.snackBar.open(doneText, 'OK', { duration: 4000 }),
      error: (error) => {
        this.claims.update((list) => [...list.slice(0, index), claim, ...list.slice(index)]);
        this.snackBar.open(errorMessage(error), 'OK', { duration: 6000 });
      },
    });
  }
}
