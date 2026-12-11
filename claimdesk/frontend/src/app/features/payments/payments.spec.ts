import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { MatSnackBar } from '@angular/material/snack-bar';
import { provideRouter } from '@angular/router';
import { render, screen, waitFor, within } from '@testing-library/angular';
import userEvent from '@testing-library/user-event';
import { makeClaim } from '../../../testing/data';
import { PaymentsPage } from './payments-page';

describe('PaymentsPage', () => {
  const snackBar = { open: vi.fn() };
  let server: HttpTestingController;

  beforeEach(async () => {
    snackBar.open.mockClear();
    await render(PaymentsPage, {
      providers: [
        provideRouter([]),
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: MatSnackBar, useValue: snackBar },
      ],
    });
    server = TestBed.inject(HttpTestingController);
    server
      .expectOne((call) => call.url === '/api/budgets')
      .flush([
        {
          department: 'Engineering',
          year: 2026,
          month: 6,
          amount: '200000.00',
          used: '50000.00',
          remaining: '150000.00',
        },
      ]);
    server
      .expectOne((call) => call.params.get('status') === 'APPROVED')
      .flush({ items: [{ ...makeClaim(1), status: 'APPROVED' }], next_cursor: null });
    server
      .expectOne((call) => call.params.get('status') === 'PAID')
      .flush({ items: [], next_cursor: null });
    await screen.findByText('Claim 1');
  });

  async function pay() {
    await userEvent.click(screen.getByRole('button', { name: 'Mark paid' }));
    const dialog = within(await screen.findByRole('dialog'));
    await userEvent.click(dialog.getByRole('button', { name: 'Pay' }));
    // the dialog closes with an animation, so the call comes a moment later
    return waitFor(() => server.expectOne('/api/claims/1/pay'));
  }

  it('shows the budget of each department', () => {
    expect(screen.getByText('₹1,50,000.00')).toBeTruthy();
    expect(screen.getByLabelText('Engineering budget used, 25%')).toBeTruthy();
  });

  it('pays with an idempotency key and moves the claim to paid', async () => {
    const call = await pay();
    expect(call.request.headers.get('Idempotency-Key')).toBeTruthy();
    call.flush({ ...makeClaim(1), status: 'PAID' });
    expect(await screen.findByText('No approved claims to pay')).toBeTruthy();
    expect(screen.queryByText('Nothing paid yet')).toBeNull();
    expect(snackBar.open.mock.calls[0][0]).toBe('Claim paid');
  });

  it('uses the same key when trying again', async () => {
    const first = await pay();
    const key = first.request.headers.get('Idempotency-Key');
    first.flush(null, { status: 503, statusText: 'Busy' });
    server
      .expectOne((call) => call.params.get('status') === 'APPROVED')
      .flush({ items: [{ ...makeClaim(1), status: 'APPROVED' }], next_cursor: null });
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    const second = await pay();
    expect(second.request.headers.get('Idempotency-Key')).toBe(key);
  });

  it('loads another month', async () => {
    const month = screen.getByLabelText('Month');
    await userEvent.clear(month);
    await userEvent.type(month, '2026-05');
    month.dispatchEvent(new Event('change'));
    const call = server.expectOne((request) => request.url === '/api/budgets');
    expect(call.request.params.get('month')).toBe('2026-05');
  });
});
