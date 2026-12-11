import { TitleCasePipe } from '@angular/common';
import { Component, computed, effect, inject, untracked } from '@angular/core';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { AuthStore } from './core/auth/auth-store';
import { NotificationBell } from './features/notifications/notification-bell';
import { NotificationsStore } from './features/notifications/notifications-store';

interface MenuLink {
  label: string;
  path: string;
  icon: string; // svg path, drawn with a stroke
}

const MY_CLAIMS: MenuLink = {
  label: 'My claims',
  path: '/claims',
  icon: 'M7 3h7l5 5v13H7zM14 3v5h5M10 13h6M10 17h4',
};
const NEW_CLAIM: MenuLink = { label: 'New claim', path: '/claims/new', icon: 'M12 5v14M5 12h14' };
const TEAM: MenuLink = { label: 'Team approvals', path: '/approvals/team', icon: 'M4 12l5 5L20 6' };
const FINANCE: MenuLink = {
  label: 'Finance approvals',
  path: '/approvals/finance',
  icon: 'M12 3l7 3v6c0 4-3 7-7 9-4-2-7-5-7-9V6zM9 12l2 2 4-4',
};
const PAYMENTS: MenuLink = {
  label: 'Payments',
  path: '/payments',
  icon: 'M3 7h18v12H3zM3 11h18M7 15h3',
};

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive, TitleCasePipe, NotificationBell],
  templateUrl: './app.html',
  styleUrl: './app.css',
})
export class App {
  private router = inject(Router);
  private notifications = inject(NotificationsStore);
  auth = inject(AuthStore);

  // the menu depends on the role
  links = computed(() => {
    const links = [MY_CLAIMS, NEW_CLAIM];
    if (this.auth.isManager()) {
      links.push(TEAM);
    }
    if (this.auth.isFinance()) {
      links.push(FINANCE, PAYMENTS);
    }
    return links;
  });

  initials = computed(() => {
    const parts = (this.auth.user()?.name ?? '').split(' ');
    return parts
      .map((part) => part.charAt(0))
      .join('')
      .slice(0, 2);
  });

  constructor() {
    // start the live stream on login, stop it on logout
    effect(() => {
      const token = this.auth.token();
      untracked(() => {
        if (token) {
          this.notifications.connect(token);
        } else {
          this.notifications.disconnect();
        }
      });
    });
  }

  logout() {
    this.auth.logout();
    this.router.navigateByUrl('/login');
  }
}
