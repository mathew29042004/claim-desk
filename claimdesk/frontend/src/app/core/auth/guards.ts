import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AuthStore } from './auth-store';

export const loginGuard: CanActivateFn = () => {
  return inject(AuthStore).user() ? true : inject(Router).parseUrl('/login');
};

export const managerGuard: CanActivateFn = () => {
  return inject(AuthStore).isManager() ? true : inject(Router).parseUrl('/claims');
};

export const financeGuard: CanActivateFn = () => {
  return inject(AuthStore).isFinance() ? true : inject(Router).parseUrl('/claims');
};
