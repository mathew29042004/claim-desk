import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Budget, Claim, ClaimInput, ClaimStatus, HistoryStep, Page } from '../../core/models';

export type View = 'mine' | 'team' | 'finance';

const URL = '/api/claims';

@Injectable({ providedIn: 'root' })
export class ClaimsApi {
  private http = inject(HttpClient);

  list(view: View, status: ClaimStatus | '', cursor: string | null = null, limit = 20, q = '') {
    const params: Record<string, string | number> = { view, limit };
    if (q.trim()) {
      params['q'] = q.trim();
    }
    if (status) {
      params['status'] = status;
    }
    if (cursor) {
      params['cursor'] = cursor;
    }
    return this.http.get<Page<Claim>>(URL, { params });
  }

  get(id: number) {
    return this.http.get<Claim>(`${URL}/${id}`);
  }

  history(id: number) {
    return this.http.get<HistoryStep[]>(`${URL}/${id}/history`);
  }

  create(claim: ClaimInput) {
    return this.http.post<Claim>(URL, claim);
  }

  edit(id: number, claim: ClaimInput) {
    return this.http.put<Claim>(`${URL}/${id}`, claim);
  }

  // events so the page can show how much is uploaded
  upload(id: number, lineId: number, file: File) {
    const form = new FormData();
    form.append('file', file);
    return this.http.post<Claim>(`${URL}/${id}/lines/${lineId}/receipt`, form, {
      reportProgress: true,
      observe: 'events',
    });
  }

  // a blob because a plain link can't send the token
  receipt(id: number, lineId: number) {
    return this.http.get(`${URL}/${id}/lines/${lineId}/receipt`, { responseType: 'blob' });
  }

  submit(id: number) {
    return this.http.post<Claim>(`${URL}/${id}/submit`, null);
  }

  approve(claim: Claim) {
    return this.http.post<Claim>(`${URL}/${claim.id}/approve`, { version: claim.version });
  }

  sendBack(claim: Claim, action: 'return' | 'reject', note: string) {
    const body = { note, version: claim.version };
    return this.http.post<Claim>(`${URL}/${claim.id}/${action}`, body);
  }

  pay(id: number, key: string) {
    return this.http.post<Claim>(`${URL}/${id}/pay`, null, {
      headers: { 'Idempotency-Key': key },
    });
  }

  budgets(month: string) {
    return this.http.get<Budget[]>('/api/budgets', { params: { month } });
  }
}
