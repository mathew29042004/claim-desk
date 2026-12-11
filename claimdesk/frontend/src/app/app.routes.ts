import { Routes } from '@angular/router';
import { financeGuard, loginGuard, managerGuard } from './core/auth/guards';
import { LoginPage } from './features/login/login-page';

export const routes: Routes = [
  { path: 'login', title: 'Sign in - ClaimDesk', component: LoginPage },
  {
    path: 'claims',
    title: 'My claims - ClaimDesk',
    loadComponent: () => import('./features/claims/my-claims-page').then((m) => m.MyClaimsPage),
    canActivate: [loginGuard],
  },
  {
    path: 'claims/new',
    title: 'New claim - ClaimDesk',
    loadComponent: () => import('./features/claims/claim-form-page').then((m) => m.ClaimFormPage),
    canActivate: [loginGuard],
  },
  {
    path: 'claims/:id',
    title: 'Claim - ClaimDesk',
    loadComponent: () => import('./features/claims/claim-page').then((m) => m.ClaimPage),
    canActivate: [loginGuard],
  },
  {
    path: 'claims/:id/edit',
    title: 'Edit claim - ClaimDesk',
    loadComponent: () => import('./features/claims/claim-form-page').then((m) => m.ClaimFormPage),
    canActivate: [loginGuard],
  },
  {
    path: 'approvals/team',
    title: 'Team approvals - ClaimDesk',
    loadComponent: () => import('./features/approvals/approvals-page').then((m) => m.ApprovalsPage),
    canActivate: [loginGuard, managerGuard],
    data: { queue: 'team' },
  },
  {
    path: 'approvals/finance',
    title: 'Finance approvals - ClaimDesk',
    loadComponent: () => import('./features/approvals/approvals-page').then((m) => m.ApprovalsPage),
    canActivate: [loginGuard, financeGuard],
    data: { queue: 'finance' },
  },
  {
    path: 'payments',
    title: 'Payments - ClaimDesk',
    loadComponent: () => import('./features/payments/payments-page').then((m) => m.PaymentsPage),
    canActivate: [loginGuard, financeGuard],
  },
  { path: '**', redirectTo: 'claims' },
];
