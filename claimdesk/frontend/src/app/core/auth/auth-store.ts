import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { Observable, tap } from 'rxjs';
import { LoginResult, User } from '../models';

const KEY = 'claimdesk-login';

@Injectable({ providedIn: 'root' })
export class AuthStore {
  private http = inject(HttpClient);
  private saved = signal<LoginResult | null>(readSaved());

  user = computed<User | null>(() => this.saved()?.user ?? null);
  token = computed(() => this.saved()?.access_token ?? null);
  isManager = computed(() => this.user()?.role === 'MANAGER');
  isFinance = computed(() => this.user()?.role === 'FINANCE');

  login(email: string, password: string): Observable<LoginResult> {
    return this.http.post<LoginResult>('/api/auth/login', { email, password }).pipe(
      tap((result) => {
        sessionStorage.setItem(KEY, JSON.stringify(result));
        this.saved.set(result);
      }),
    );
  }

  logout(): void {
    sessionStorage.removeItem(KEY);
    this.saved.set(null);
  }
}

function readSaved(): LoginResult | null {
  const text = sessionStorage.getItem(KEY);
  return text ? JSON.parse(text) : null;
}
