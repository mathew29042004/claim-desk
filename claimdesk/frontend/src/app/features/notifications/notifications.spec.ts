import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { MatSnackBar } from '@angular/material/snack-bar';
import { render, screen } from '@testing-library/angular';
import userEvent from '@testing-library/user-event';
import { Subject } from 'rxjs';
import { AppNotification } from '../../core/models';
import { NotificationBell } from './notification-bell';
import { NotificationStream } from './notification-stream';
import { NotificationsStore } from './notifications-store';

function makeNotification(id: number): AppNotification {
  return {
    id,
    event: 'APPROVED',
    message: `Message ${id}`,
    claim_id: 1,
    read: false,
    created_at: '2026-12-01T10:00:00Z',
  };
}

describe('notifications', () => {
  const snackBar = { open: vi.fn() };
  let live: Subject<AppNotification>;
  let store: NotificationsStore;
  let server: HttpTestingController;

  beforeEach(async () => {
    snackBar.open.mockClear();
    live = new Subject();
    await render(NotificationBell, {
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: MatSnackBar, useValue: snackBar },
        { provide: NotificationStream, useValue: { open: () => live } },
      ],
    });
    store = TestBed.inject(NotificationsStore);
    server = TestBed.inject(HttpTestingController);
    store.connect('abc');
  });

  function flushList(items: AppNotification[]) {
    server
      .expectOne((call) => call.url === '/api/notifications')
      .flush({ items, next_cursor: null });
  }

  it('counts a new notification and shows a snackbar', async () => {
    flushList([makeNotification(1)]);
    live.next(makeNotification(2));
    live.next(makeNotification(2));
    expect(store.unreadCount()).toBe(2);
    expect(snackBar.open).toHaveBeenCalledTimes(1);
    expect(await screen.findByRole('button', { name: 'Notifications, 2 unread' })).toBeTruthy();
  });

  it('marks all read when the panel opens', async () => {
    flushList([makeNotification(1)]);
    await userEvent.click(await screen.findByRole('button', { name: 'Notifications, 1 unread' }));
    expect(await screen.findByText(/Message 1/)).toBeTruthy();
    server.expectOne('/api/notifications/read-all').flush({ count: 1 });
    expect(store.unreadCount()).toBe(0);
  });

  it('shows the empty text', async () => {
    flushList([]);
    await userEvent.click(screen.getByRole('button', { name: 'Notifications, 0 unread' }));
    expect(await screen.findByText('No notifications')).toBeTruthy();
  });

  it('shows the error with a button to try again', async () => {
    server
      .expectOne((call) => call.url === '/api/notifications')
      .flush(null, { status: 500, statusText: 'Error' });
    await userEvent.click(screen.getByRole('button', { name: 'Notifications, 0 unread' }));
    expect(await screen.findByRole('button', { name: 'Try again' })).toBeTruthy();
  });

  it('closes the stream on logout', () => {
    flushList([makeNotification(1)]);
    store.disconnect();
    expect(live.observed).toBe(false);
    expect(store.unreadCount()).toBe(0);
  });
});
