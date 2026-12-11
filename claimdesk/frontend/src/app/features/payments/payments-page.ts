import { DatePipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSnackBar } from '@angular/material/snack-bar';
import { MatTableModule } from '@angular/material/table';
import { RouterLink } from '@angular/router';
import { errorMessage } from '../../core/api-error';
import { Budget, Claim, LoadState } from '../../core/models';
import { DecisionData, DecisionDialog } from '../../shared/decision-dialog';
import { ListState } from '../../shared/list-state';
import { RupeesPipe, fromPaise, toPaise } from '../../shared/money';
import { dateText } from '../../shared/policies';
import { SearchBox } from '../../shared/search-box';
import { ClaimsApi } from '../claims/claims-api';
import { NotificationsStore } from '../notifications/notifications-store';

@Component({
  selector: 'app-payments-page',
  imports: [
    DatePipe,
    RouterLink,
    MatButtonModule,
    MatFormFieldModule,
    MatInputModule,
    MatTableModule,
    ListState,
    RupeesPipe,
    SearchBox,
  ],
  templateUrl: './payments-page.html',
  styleUrl: './payments-page.css',
})
export class PaymentsPage implements OnInit {
  private api = inject(ClaimsApi);
  private dialog = inject(MatDialog);
  private snackBar = inject(MatSnackBar);

  month = signal(dateText(new Date()).slice(0, 7));
  budgets = signal<Budget[]>([]);
  budgetState = signal<LoadState>('loading');
  toPay = signal<Claim[]>([]);
  toPayState = signal<LoadState>('loading');
  paid = signal<Claim[]>([]);
  paidState = signal<LoadState>('loading');
  paying = signal<number | null>(null);

  // added in paise, like the claim form
  toPayTotal = computed(() => {
    let paise = 0;
    for (const claim of this.toPay()) {
      paise += toPaise(claim.total) ?? 0;
    }
    return fromPaise(paise);
  });

  claimColumns = ['employee', 'title', 'total', 'action'];
  paidColumns = ['employee', 'title', 'total', 'date'];

  // one key per claim, kept if the first try fails, so a retry can't pay twice
  private keys = new Map<number, string>();
  private search = '';

  constructor() {
    inject(NotificationsStore)
      .received.pipe(takeUntilDestroyed())
      .subscribe(() => this.load());
  }

  ngOnInit() {
    this.load();
  }

  load() {
    this.loadBudgets();
    this.loadToPay();
    this.loadPaid();
  }

  setMonth(month: string) {
    if (month) {
      this.month.set(month);
      this.loadBudgets();
    }
  }

  loadBudgets() {
    this.budgetState.set('loading');
    this.api.budgets(this.month()).subscribe({
      next: (list) => {
        this.budgets.set(list);
        this.budgetState.set('success');
      },
      error: () => this.budgetState.set('error'),
    });
  }

  loadToPay() {
    this.toPayState.set('loading');
    this.api.list('finance', 'APPROVED', null, 100, this.search).subscribe({
      next: (page) => {
        this.toPay.set(page.items);
        this.toPayState.set('success');
      },
      error: () => this.toPayState.set('error'),
    });
  }

  setSearch(text: string) {
    this.search = text;
    this.loadToPay();
  }

  loadPaid() {
    this.paidState.set('loading');
    this.api.list('finance', 'PAID', null, 10).subscribe({
      next: (page) => {
        this.paid.set(page.items);
        this.paidState.set('success');
      },
      error: () => this.paidState.set('error'),
    });
  }

  usedPercent(budget: Budget) {
    return Math.round((100 * Number(budget.used)) / Number(budget.amount));
  }

  pay(claim: Claim) {
    const dialog = this.dialog.open<DecisionDialog, DecisionData, string>(DecisionDialog, {
      data: { action: 'Pay', claim, hint: 'Only pay once the money has been sent.' },
      width: '440px',
    });
    dialog.afterClosed().subscribe((result) => {
      if (result !== undefined) {
        this.sendPay(claim);
      }
    });
  }

  private sendPay(claim: Claim) {
    if (!this.keys.has(claim.id)) {
      this.keys.set(claim.id, crypto.randomUUID());
    }
    this.paying.set(claim.id);
    this.api.pay(claim.id, this.keys.get(claim.id)!).subscribe({
      next: (done) => {
        this.paying.set(null);
        this.toPay.update((list) => list.filter((item) => item.id !== claim.id));
        this.paid.update((list) => [done, ...list].slice(0, 10));
        this.snackBar.open('Claim paid', 'OK', { duration: 4000 });
      },
      error: (error) => {
        this.paying.set(null);
        this.snackBar.open(errorMessage(error), 'OK', { duration: 6000 });
        this.loadToPay();
      },
    });
  }
}
