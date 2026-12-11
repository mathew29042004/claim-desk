import { DatePipe } from '@angular/common';
import { Component, OnInit, inject } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { RouterLink } from '@angular/router';
import { ClaimStatus } from '../../core/models';
import { ListState } from '../../shared/list-state';
import { RupeesPipe } from '../../shared/money';
import { StatusLabel } from '../../shared/status-label';
import { NotificationsStore } from '../notifications/notifications-store';
import { MyClaimsStore } from './my-claims-store';

@Component({
  selector: 'app-my-claims-page',
  imports: [DatePipe, RouterLink, MatButtonModule, ListState, RupeesPipe, StatusLabel],
  providers: [MyClaimsStore],
  templateUrl: './my-claims-page.html',
  styleUrl: './my-claims-page.css',
})
export class MyClaimsPage implements OnInit {
  store = inject(MyClaimsStore);
  filters: { value: ClaimStatus | ''; label: string }[] = [
    { value: '', label: 'All' },
    { value: 'DRAFT', label: 'Draft' },
    { value: 'SUBMITTED', label: 'With manager' },
    { value: 'MANAGER_APPROVED', label: 'With finance' },
    { value: 'APPROVED', label: 'Approved' },
    { value: 'RETURNED', label: 'Returned' },
    { value: 'REJECTED', label: 'Rejected' },
    { value: 'PAID', label: 'Paid' },
  ];

  constructor() {
    // reload when a claim moves on while we're on this page
    inject(NotificationsStore)
      .received.pipe(takeUntilDestroyed())
      .subscribe(() => this.store.load());
  }

  ngOnInit() {
    this.store.load();
  }
}
