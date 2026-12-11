import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { MatSnackBar } from '@angular/material/snack-bar';
import { provideRouter } from '@angular/router';
import { render, screen, waitFor, within } from '@testing-library/angular';
import userEvent from '@testing-library/user-event';
import { makeClaim } from '../../../testing/data';
import { ApprovalsPage } from './approvals-page';

describe('ApprovalsPage', () => {
  const snackBar = { open: vi.fn() };
  let server: HttpTestingController;

  async function setUp(queue: 'team' | 'finance', claims = [makeClaim(1), makeClaim(2)]) {
    snackBar.open.mockClear();
    await render(ApprovalsPage, {
      inputs: { queue },
      providers: [
        provideRouter([]),
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: MatSnackBar, useValue: snackBar },
      ],
    });
    server = TestBed.inject(HttpTestingController);
    const call = server.expectOne((request) => request.url === '/api/claims');
    call.flush({ items: claims, next_cursor: null });
    await screen.findByText('Claim 1');
    return call.request.params;
  }

  async function choose(action: string) {
    await userEvent.click(screen.getAllByRole('button', { name: action })[0]);
    return within(await screen.findByRole('dialog'));
  }

  it('asks for the right list in each queue', async () => {
    const params = await setUp('team');
    expect(params.get('view')).toBe('team');
    expect(params.get('status')).toBe('SUBMITTED');
  });

  it('finance sees the manager approved claims', async () => {
    const params = await setUp('finance');
    expect(params.get('view')).toBe('finance');
    expect(params.get('status')).toBe('MANAGER_APPROVED');
  });

  it('takes the row away at once and sends the version', async () => {
    await setUp('team');
    const dialog = await choose('Approve');
    await userEvent.click(dialog.getByRole('button', { name: 'Approve' }));
    await waitFor(() => expect(screen.queryByText('Claim 1')).toBeNull());
    const call = await waitFor(() => server.expectOne('/api/claims/1/approve'));
    expect(call.request.body).toEqual({ version: 1 });
    call.flush({ ...makeClaim(1), status: 'APPROVED' });
    expect(snackBar.open.mock.calls[0][0]).toBe('Claim approved');
  });

  it('tells the manager a big claim goes to finance', async () => {
    await setUp('team', [makeClaim(1, '30000.00')]);
    const dialog = await choose('Approve');
    expect(dialog.getByText(/finance approves it next/)).toBeTruthy();
    await userEvent.click(dialog.getByRole('button', { name: 'Approve' }));
    const call = await waitFor(() => server.expectOne('/api/claims/1/approve'));
    call.flush({ ...makeClaim(1), status: 'MANAGER_APPROVED' });
    expect(snackBar.open.mock.calls[0][0]).toBe('Sent to finance');
  });

  it('puts the row back when the budget is used up', async () => {
    await setUp('finance');
    const dialog = await choose('Approve');
    await userEvent.click(dialog.getByRole('button', { name: 'Approve' }));
    const call = await waitFor(() => server.expectOne('/api/claims/1/approve'));
    call.flush(
      {
        error: {
          code: 'BUDGET_EXCEEDED',
          message: 'only ₹500.00 is left in the Engineering budget this month',
        },
      },
      { status: 409, statusText: 'Conflict' },
    );
    expect(await screen.findByText('Claim 1')).toBeTruthy();
    expect(snackBar.open.mock.calls[0][0]).toBe(
      'Only ₹500.00 is left in the Engineering budget this month',
    );
  });

  it.each(['Return', 'Reject'])('%s needs a note', async (action) => {
    await setUp('team');
    const dialog = await choose(action);
    await userEvent.type(dialog.getByLabelText(/Note for/), '   ');
    await userEvent.click(dialog.getByRole('button', { name: action }));
    expect(await dialog.findByText('Write a note')).toBeTruthy();
    server.expectNone(`/api/claims/1/${action.toLowerCase()}`);
  });

  it('returns a claim with the note', async () => {
    await setUp('team');
    const dialog = await choose('Return');
    await userEvent.type(dialog.getByLabelText(/Note for/), 'Add the hotel bill');
    await userEvent.click(dialog.getByRole('button', { name: 'Return' }));
    const call = await waitFor(() => server.expectOne('/api/claims/1/return'));
    expect(call.request.body).toEqual({ note: 'Add the hotel bill', version: 1 });
  });

  it('does nothing when the reviewer goes back', async () => {
    await setUp('team');
    const dialog = await choose('Reject');
    await userEvent.click(dialog.getByRole('button', { name: 'Back' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    server.expectNone('/api/claims/1/reject');
    expect(screen.getByText('Claim 1')).toBeTruthy();
  });

  it('searches the titles', async () => {
    await setUp('finance');
    await userEvent.type(screen.getByLabelText('Search titles'), ' mumbai ');
    const call = await waitFor(() =>
      server.expectOne((request) => request.params.get('q') === 'mumbai'),
    );
    expect(call.request.params.get('status')).toBe('MANAGER_APPROVED');
    call.flush({ items: [], next_cursor: null });
    expect(await screen.findByText('Nothing is waiting for you')).toBeTruthy();
  });
});
