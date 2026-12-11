import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { MatSnackBar } from '@angular/material/snack-bar';
import { provideRouter } from '@angular/router';
import { render, screen, within } from '@testing-library/angular';
import userEvent from '@testing-library/user-event';
import { makeClaim, signIn } from '../../../testing/data';
import { Role } from '../../core/models';
import { ClaimPage } from './claim-page';

describe('ClaimPage', () => {
  let server: HttpTestingController;

  async function setUp(role: Role, status = 'DRAFT', receipt = false) {
    sessionStorage.clear();
    signIn(role);
    await render(ClaimPage, {
      inputs: { id: '5' },
      providers: [
        provideRouter([]),
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: MatSnackBar, useValue: { open: vi.fn() } },
      ],
    });
    server = TestBed.inject(HttpTestingController);
    const claim = makeClaim(5);
    if (!receipt) {
      claim.lines[0].receipt = null;
    }
    // finance and the manager see claims of others
    claim.employee_id = role === 'EMPLOYEE' ? 6 : 7;
    server.expectOne('/api/claims/5').flush({ ...claim, status });
    await screen.findByText('Claim 5');
  }

  it('lets the owner upload and submit a draft', async () => {
    await setUp('EMPLOYEE');
    expect(screen.getByText('Receipt needed')).toBeTruthy();
    expect(screen.getByLabelText('Receipt for Cab to the client office')).toBeTruthy();
    await userEvent.click(screen.getByRole('button', { name: 'Submit' }));
    server.expectOne('/api/claims/5/submit').flush({ ...makeClaim(5), status: 'SUBMITTED' });
    expect(await screen.findByText('Waiting for manager')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Submit' })).toBeNull();
  });

  it('shows why the submit failed', async () => {
    await setUp('EMPLOYEE');
    await userEvent.click(screen.getByRole('button', { name: 'Submit' }));
    server
      .expectOne('/api/claims/5/submit')
      .flush(
        { error: { code: 'POLICY_VIOLATION', message: 'line 1 needs a receipt' } },
        { status: 422, statusText: 'Unprocessable' },
      );
    expect(await screen.findByText('Line 1 needs a receipt')).toBeTruthy();
  });

  it('shows reviewers the receipt but no upload or submit', async () => {
    await setUp('MANAGER', 'SUBMITTED', true);
    expect(screen.getByRole('button', { name: 'View receipt cab.pdf' })).toBeTruthy();
    expect(screen.queryByLabelText(/Receipt for/)).toBeNull();
    expect(screen.queryByRole('button', { name: 'Submit' })).toBeNull();
  });

  it('shows the bill on screen with a download button', async () => {
    await setUp('FINANCE', 'MANAGER_APPROVED', true);
    URL.createObjectURL = vi.fn(() => 'blob:x');
    URL.revokeObjectURL = vi.fn();
    await userEvent.click(screen.getByRole('button', { name: 'View receipt cab.pdf' }));
    server
      .expectOne('/api/claims/5/lines/50/receipt')
      .flush(new Blob(['%PDF'], { type: 'application/pdf' }));
    expect(await screen.findByTitle('Receipt PDF')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Download' })).toBeTruthy();
  });

  it('shows the history with who did each step', async () => {
    await setUp('EMPLOYEE', 'RETURNED');
    server.expectOne('/api/claims/5/history').flush([
      { action: 'CREATED', actor_name: 'Divya Sharma', note: null, at: '2026-06-10T10:00:00Z' },
      { action: 'SUBMITTED', actor_name: 'Divya Sharma', note: null, at: '2026-06-10T10:05:00Z' },
      {
        action: 'RETURNED',
        actor_name: 'Arjun Rao',
        note: 'Add the bill',
        at: '2026-06-11T09:00:00Z',
      },
    ]);
    const history = within(await screen.findByRole('region', { name: 'History' }));
    expect(history.getByText('Created')).toBeTruthy();
    expect(history.getByText(/Arjun Rao/)).toBeTruthy();
    expect(history.getByText('Add the bill')).toBeTruthy();
  });
});
