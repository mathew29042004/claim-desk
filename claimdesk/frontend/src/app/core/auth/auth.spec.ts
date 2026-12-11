import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';
import { signIn } from '../../../testing/data';
import { authInterceptor } from './auth-interceptor';
import { AuthStore } from './auth-store';
import { financeGuard, loginGuard, managerGuard } from './guards';

function setUp() {
  TestBed.configureTestingModule({
    providers: [
      provideRouter([]),
      provideHttpClient(withInterceptors([authInterceptor])),
      provideHttpClientTesting(),
    ],
  });
  return {
    auth: TestBed.inject(AuthStore),
    http: TestBed.inject(HttpClient),
    server: TestBed.inject(HttpTestingController),
    router: TestBed.inject(Router),
  };
}

function runGuard(guard: typeof loginGuard) {
  return TestBed.runInInjectionContext(() => guard({} as never, {} as never));
}

describe('auth', () => {
  beforeEach(() => sessionStorage.clear());

  it('keeps the token after login and removes it on logout', () => {
    const { auth, server } = setUp();
    auth.login('divya@example.com', 'password').subscribe();
    const user = { id: 6, name: 'Divya', email: 'divya@example.com', role: 'EMPLOYEE' };
    server.expectOne('/api/auth/login').flush({ access_token: 'abc', user });
    expect(auth.token()).toBe('abc');
    auth.logout();
    expect(auth.token()).toBeNull();
    expect(sessionStorage.length).toBe(0);
  });

  it('adds the token to calls', () => {
    signIn();
    const { http, server } = setUp();
    http.get('/api/claims').subscribe();
    const call = server.expectOne('/api/claims');
    expect(call.request.headers.get('Authorization')).toBe('Bearer abc');
  });

  it('goes to login after a 401', () => {
    signIn();
    const { auth, http, server, router } = setUp();
    const navigate = vi.spyOn(router, 'navigateByUrl').mockResolvedValue(true);
    http.get('/api/claims').subscribe({ error: () => undefined });
    server.expectOne('/api/claims').flush(null, { status: 401, statusText: 'No' });
    expect(auth.user()).toBeNull();
    expect(navigate).toHaveBeenCalledWith('/login');
  });

  it('keeps employees out of both queues', () => {
    signIn('EMPLOYEE');
    setUp();
    expect(String(runGuard(managerGuard))).toBe('/claims');
    expect(String(runGuard(financeGuard))).toBe('/claims');
    expect(runGuard(loginGuard)).toBe(true);
  });

  it('lets each role into its own pages only', () => {
    signIn('MANAGER');
    setUp();
    expect(runGuard(managerGuard)).toBe(true);
    expect(String(runGuard(financeGuard))).toBe('/claims');
  });

  it('lets finance in, and sends visitors to login', () => {
    signIn('FINANCE');
    const { auth } = setUp();
    expect(runGuard(financeGuard)).toBe(true);
    expect(String(runGuard(managerGuard))).toBe('/claims');
    auth.logout();
    expect(String(runGuard(loginGuard))).toBe('/login');
  });
});
