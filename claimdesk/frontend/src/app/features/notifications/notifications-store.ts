import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { MatSnackBar } from '@angular/material/snack-bar';
import { Subject, Subscription } from 'rxjs';
import { AppNotification, LoadState, Page } from '../../core/models';
import { NotificationStream } from './notification-stream';

@Injectable({ providedIn: 'root' })
export class NotificationsStore {
  private http = inject(HttpClient);
  private stream = inject(NotificationStream);
  private snackBar = inject(MatSnackBar);
  private connection: Subscription | null = null;

  items = signal<AppNotification[]>([]);
  state = signal<LoadState>('loading');
  unreadCount = computed(() => this.items().filter((item) => !item.read).length);

  // pages watch this to know when to reload
  received = new Subject<AppNotification>();

  connect(token: string) {
    this.disconnect();
    this.load();
    this.connection = this.stream.open(token).subscribe((item) => this.add(item));
  }

  disconnect() {
    this.connection?.unsubscribe();
    this.connection = null;
    this.items.set([]);
  }

  load() {
    this.state.set('loading');
    const params = { limit: 100 };
    this.http.get<Page<AppNotification>>('/api/notifications', { params }).subscribe({
      next: (page) => {
        this.items.set(page.items);
        this.state.set('success');
      },
      error: () => this.state.set('error'),
    });
  }

  markAllRead() {
    if (this.unreadCount() === 0) {
      return;
    }
    this.http.post('/api/notifications/read-all', null).subscribe(() => {
      this.items.update((list) => list.map((item) => ({ ...item, read: true })));
    });
  }

  private add(item: AppNotification) {
    if (this.items().some((other) => other.id === item.id)) {
      return;
    }
    this.items.update((list) => [item, ...list]);
    this.snackBar.open(item.message, 'OK', { duration: 5000 });
    this.received.next(item);
  }
}
