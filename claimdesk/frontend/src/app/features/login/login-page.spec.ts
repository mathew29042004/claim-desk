import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { render, screen } from '@testing-library/angular';
import userEvent from '@testing-library/user-event';
import { LoginPage } from './login-page';

describe('LoginPage', () => {
  beforeEach(async () => {
    sessionStorage.clear();
    await render(LoginPage, {
      providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()],
    });
  });

  it('asks for the fields and sends nothing', async () => {
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByText('Enter a valid email')).toBeTruthy();
    TestBed.inject(HttpTestingController).expectNone('/api/auth/login');
  });

  it('shows one message for a wrong login', async () => {
    await userEvent.type(screen.getByLabelText('Email'), 'divya@example.com');
    await userEvent.type(screen.getByLabelText('Password'), 'wrong');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    const call = TestBed.inject(HttpTestingController).expectOne('/api/auth/login');
    call.flush(null, { status: 401, statusText: 'No' });
    expect(await screen.findByText('Wrong email or password')).toBeTruthy();
  });
});
