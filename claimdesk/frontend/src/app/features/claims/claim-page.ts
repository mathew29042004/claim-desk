import { DatePipe, Location } from '@angular/common';
import { Component, OnInit, computed, inject, input, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatSnackBar } from '@angular/material/snack-bar';
import { RouterLink } from '@angular/router';
import { filter } from 'rxjs';
import { errorMessage } from '../../core/api-error';
import { AuthStore } from '../../core/auth/auth-store';
import { Claim, ExpenseLine, HistoryStep, LoadState } from '../../core/models';
import { RupeesPipe, toPaise } from '../../shared/money';
import { POLICIES, needsReceipt } from '../../shared/policies';
import { StatusLabel } from '../../shared/status-label';
import { NotificationsStore } from '../notifications/notifications-store';
import { ClaimsApi } from './claims-api';
import { ReceiptUpload } from './receipt-upload';
import { ReceiptViewer } from './receipt-viewer';

const STEP_TEXT: Record<string, string> = {
  CREATED: 'Created',
  SUBMITTED: 'Submitted',
  MANAGER_APPROVED: 'Approved by the manager',
  APPROVED: 'Approved',
  RETURNED: 'Returned',
  REJECTED: 'Rejected',
  PAID: 'Paid',
};

@Component({
  selector: 'app-claim-page',
  imports: [DatePipe, RouterLink, MatButtonModule, RupeesPipe, StatusLabel, ReceiptUpload],
  templateUrl: './claim-page.html',
  styleUrl: './claim-page.css',
})
export class ClaimPage implements OnInit {
  private api = inject(ClaimsApi);
  private auth = inject(AuthStore);
  private snackBar = inject(MatSnackBar);
  private location = inject(Location);
  private dialog = inject(MatDialog);

  id = input.required<string>();
  claim = signal<Claim | null>(null);
  state = signal<LoadState>('loading');
  history = signal<HistoryStep[]>([]);
  sending = signal(false);
  error = signal('');

  // the steps of this claim, finance only when it is above ₹25,000
  steps = computed(() => {
    const claim = this.claim();
    if (!claim || claim.status === 'REJECTED') {
      return [];
    }
    const names = claim.needs_finance
      ? ['Draft', 'Manager', 'Finance', 'Paid']
      : ['Draft', 'Manager', 'Paid'];
    let reached = 0;
    if (claim.status === 'SUBMITTED') {
      reached = 1;
    } else if (claim.status === 'MANAGER_APPROVED') {
      reached = 2;
    } else if (claim.status === 'APPROVED') {
      reached = names.length - 1;
    } else if (claim.status === 'PAID') {
      reached = names.length;
    }
    return names.map((name, i) => ({ name, done: i < reached, now: i === reached }));
  });

  isOwner = computed(() => this.claim()?.employee_id === this.auth.user()?.id);
  canChange = computed(() => {
    const status = this.claim()?.status;
    return this.isOwner() && (status === 'DRAFT' || status === 'RETURNED');
  });

  constructor() {
    // show the new status if someone acts on this claim while it's open
    inject(NotificationsStore)
      .received.pipe(
        filter((item) => item.claim_id === Number(this.id())),
        takeUntilDestroyed(),
      )
      .subscribe(() => this.load());
  }

  ngOnInit() {
    this.load();
  }

  load() {
    this.api.get(Number(this.id())).subscribe({
      next: (claim) => {
        this.claim.set(claim);
        this.state.set('success');
      },
      error: () => this.state.set('error'),
    });
    this.loadHistory();
  }

  // the history is extra, if it fails the page still works
  loadHistory() {
    this.api.history(Number(this.id())).subscribe({
      next: (steps) => this.history.set(steps),
      error: () => this.history.set([]),
    });
  }

  stepText(step: HistoryStep) {
    return STEP_TEXT[step.action] ?? step.action;
  }

  label(line: ExpenseLine) {
    return POLICIES[line.category].label;
  }

  missingReceipt(line: ExpenseLine) {
    return !line.receipt && needsReceipt(line.category, toPaise(line.amount) ?? 0);
  }

  uploaded(claim: Claim) {
    this.claim.set(claim);
    this.snackBar.open('Bill uploaded', 'OK', { duration: 3000 });
  }

  // opens the bill on screen, with a download button inside
  view(line: ExpenseLine) {
    this.api.receipt(this.claim()!.id, line.id).subscribe({
      next: (file) => {
        this.dialog.open(ReceiptViewer, {
          data: { fileName: line.receipt!.file_name, file },
          maxWidth: '95vw',
        });
      },
      error: (error) => this.snackBar.open(errorMessage(error), 'OK', { duration: 6000 }),
    });
  }

  // reviewers come here from their queue, so go back to wherever they were
  back() {
    this.location.back();
  }

  submit() {
    this.sending.set(true);
    this.error.set('');
    this.api.submit(this.claim()!.id).subscribe({
      next: (claim) => {
        this.sending.set(false);
        this.claim.set(claim);
        this.loadHistory();
        this.snackBar.open('Claim sent to your manager', 'OK', { duration: 4000 });
      },
      error: (error) => {
        this.sending.set(false);
        this.error.set(errorMessage(error));
      },
    });
  }
}
