import { DatePipe } from '@angular/common';
import { Component, OnInit, inject, input } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatTableModule } from '@angular/material/table';
import { RouterLink } from '@angular/router';
import { Claim } from '../../core/models';
import { Action, DecisionData, DecisionDialog } from '../../shared/decision-dialog';
import { ListState } from '../../shared/list-state';
import { RupeesPipe } from '../../shared/money';
import { SearchBox } from '../../shared/search-box';
import { NotificationsStore } from '../notifications/notifications-store';
import { ApprovalsStore, Queue } from './approvals-store';

@Component({
  selector: 'app-approvals-page',
  imports: [
    DatePipe,
    RouterLink,
    MatButtonModule,
    MatTableModule,
    ListState,
    RupeesPipe,
    SearchBox,
  ],
  providers: [ApprovalsStore],
  templateUrl: './approvals-page.html',
  styleUrl: './approvals-page.css',
})
export class ApprovalsPage implements OnInit {
  private dialog = inject(MatDialog);
  store = inject(ApprovalsStore);

  // set in app.routes.ts
  queue = input<Queue>('team');
  columns = ['employee', 'title', 'total', 'action'];

  constructor() {
    inject(NotificationsStore)
      .received.pipe(takeUntilDestroyed())
      .subscribe(() => this.store.load());
  }

  ngOnInit() {
    this.store.load(this.queue());
  }

  decide(action: Action, claim: Claim) {
    let hint = '';
    if (action === 'Approve' && this.queue() === 'team' && claim.needs_finance) {
      hint = 'It is above ₹25,000, so finance approves it next.';
    } else if (action === 'Approve') {
      hint = `This uses ${claim.department}'s budget for this month.`;
    }
    const dialog = this.dialog.open<DecisionDialog, DecisionData, string>(DecisionDialog, {
      data: { action, claim, hint },
      width: '440px',
    });
    dialog.afterClosed().subscribe((note) => {
      if (note === undefined) {
        return;
      }
      if (action === 'Approve') {
        this.store.approve(claim);
      } else {
        this.store.sendBack(claim, action === 'Return' ? 'return' : 'reject', note);
      }
    });
  }
}
