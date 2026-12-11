import { DatePipe } from '@angular/common';
import { Component, computed, inject } from '@angular/core';
import { MatBadgeModule } from '@angular/material/badge';
import { MatButtonModule } from '@angular/material/button';
import { MatMenuModule } from '@angular/material/menu';
import { ListState } from '../../shared/list-state';
import { NotificationsStore } from './notifications-store';

@Component({
  selector: 'app-notification-bell',
  imports: [DatePipe, MatBadgeModule, MatButtonModule, MatMenuModule, ListState],
  templateUrl: './notification-bell.html',
  styleUrl: './notification-bell.css',
})
export class NotificationBell {
  store = inject(NotificationsStore);
  label = computed(() => `Notifications, ${this.store.unreadCount()} unread`);
}
