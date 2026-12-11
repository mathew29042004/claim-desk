import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { FormControl, FormGroup } from '@angular/forms';
import { TestBed } from '@angular/core/testing';
import { MatSnackBar } from '@angular/material/snack-bar';
import { Router, provideRouter } from '@angular/router';
import { render, screen, waitFor } from '@testing-library/angular';
import userEvent from '@testing-library/user-event';
import { makeClaim } from '../../../testing/data';
import { dateText } from '../../shared/policies';
import { ClaimFormPage, checkLine } from './claim-form-page';

function line(category: string, spent_on: string, amount: string) {
  return new FormGroup({
    category: new FormControl(category),
    spent_on: new FormControl(spent_on),
    amount: new FormControl(amount),
  });
}

describe('checkLine', () => {
  const check = checkLine(new Date(2026, 5, 15));

  it('passes a normal line', () => {
    expect(check(line('MEALS', '2026-06-10', '1500'))).toBeNull();
  });

  it('refuses more than the category allows', () => {
    expect(check(line('HOTEL', '2026-06-10', '8000.01'))).toEqual({
      line: 'Hotel lines can be at most ₹8,000.00',
    });
  });

  it('refuses future and old dates', () => {
    expect(check(line('TRAVEL', '2026-06-16', '10'))?.['line']).toBe('The date is in the future');
    expect(check(line('TRAVEL', '2026-04-15', '10'))?.['line']).toMatch(/older than 60 days/);
  });
});

describe('ClaimFormPage', () => {
  let server: HttpTestingController;

  async function setUp(id?: string) {
    await render(ClaimFormPage, {
      inputs: id ? { id } : {},
      providers: [
        provideRouter([]),
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: MatSnackBar, useValue: { open: vi.fn() } },
      ],
    });
    server = TestBed.inject(HttpTestingController);
    vi.spyOn(TestBed.inject(Router), 'navigate').mockResolvedValue(true);
  }

  async function fillLine(index: number, description: string, amount: string) {
    await userEvent.type(screen.getAllByLabelText('Description')[index], description);
    await userEvent.type(screen.getAllByLabelText('Amount (₹)')[index], amount);
  }

  it('adds up the lines as you type', async () => {
    await setUp();
    await fillLine(0, 'Train to Chennai', '1200.50');
    await userEvent.click(screen.getByRole('button', { name: 'Add line' }));
    await fillLine(1, 'Auto from station', '99.50');
    expect(screen.getByTestId('total').textContent).toBe('₹1,300.00');
  });

  it('says finance will approve a big claim', async () => {
    await setUp();
    await fillLine(0, 'Flight to Delhi', '26000');
    expect(await screen.findByText(/finance will approve it after your manager/)).toBeTruthy();
  });

  it('sends a draft with clean amounts', async () => {
    await setUp();
    await userEvent.type(screen.getByLabelText('Title'), 'Chennai visit');
    await fillLine(0, 'Train to Chennai', '1200.5');
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    const call = server.expectOne('/api/claims');
    expect(call.request.method).toBe('POST');
    expect(call.request.body.title).toBe('Chennai visit');
    expect(call.request.body.lines[0]).toMatchObject({ category: 'TRAVEL', amount: '1200.50' });
    expect(call.request.body.lines[0].id).toBeUndefined();
    call.flush(makeClaim(5));
    expect(TestBed.inject(Router).navigate).toHaveBeenCalledWith(['/claims', 5]);
  });

  it('refuses a line above the limit and sends nothing', async () => {
    await setUp();
    await userEvent.type(screen.getByLabelText('Title'), 'Chennai visit');
    await fillLine(0, 'Train to Chennai', '30000.01');
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect(await screen.findByText('Travel lines can be at most ₹30,000.00')).toBeTruthy();
    server.expectNone('/api/claims');
  });

  it('refuses a short title and a bad amount', async () => {
    await setUp();
    await userEvent.type(screen.getByLabelText('Title'), 'hi');
    await fillLine(0, 'Train', '12.345');
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect(await screen.findByText('Write 3 to 100 characters')).toBeTruthy();
    expect(screen.getByText('Write an amount like 1250.50')).toBeTruthy();
    server.expectNone('/api/claims');
  });

  it('removes a line and the total follows', async () => {
    await setUp();
    await fillLine(0, 'Train to Chennai', '100');
    await userEvent.click(screen.getByRole('button', { name: 'Add line' }));
    await fillLine(1, 'Hotel in Chennai', '2000');
    await userEvent.click(screen.getByRole('button', { name: 'Remove line 2' }));
    expect(screen.getByTestId('total').textContent).toBe('₹100.00');
  });

  it('edits a draft: kept lines keep their id and the version is sent', async () => {
    await setUp('5');
    const claim = { ...makeClaim(5), status: 'DRAFT', version: 3 };
    claim.lines[0].spent_on = dateText(new Date());
    server.expectOne('/api/claims/5').flush(claim);
    expect(await screen.findByDisplayValue('Claim 5')).toBeTruthy();
    expect(screen.getByTestId('total').textContent).toBe('₹1,200.00');
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    const call = server.expectOne('/api/claims/5');
    expect(call.request.method).toBe('PUT');
    expect(call.request.body.version).toBe(3);
    expect(call.request.body.lines[0].id).toBe(50);
  });

  it('will not edit a submitted claim', async () => {
    await setUp('5');
    server.expectOne('/api/claims/5').flush(makeClaim(5));
    expect(
      await screen.findByText('Only a draft or a returned claim can be changed.'),
    ).toBeTruthy();
  });

  it('shows the server message and keeps the form', async () => {
    await setUp();
    await userEvent.type(screen.getByLabelText('Title'), 'Chennai visit');
    await fillLine(0, 'Train to Chennai', '100');
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    server
      .expectOne('/api/claims')
      .flush(
        { error: { code: 'INVALID_CLAIM', message: 'this expense is older than 60 days' } },
        { status: 422, statusText: 'Unprocessable' },
      );
    expect(await screen.findByText('This expense is older than 60 days')).toBeTruthy();
    expect((screen.getByLabelText('Title') as HTMLInputElement).value).toBe('Chennai visit');
  });
  function bill(name: string, type: string) {
    return new File([new Uint8Array(10)], name, { type });
  }

  it('sends each attached bill to its own line after saving', async () => {
    await setUp();
    await userEvent.type(screen.getByLabelText('Title'), 'Chennai visit');
    await fillLine(0, 'Train to Chennai', '1200');
    await userEvent.click(screen.getByRole('button', { name: 'Add line' }));
    await fillLine(1, 'Hotel in Chennai', '2000');
    await userEvent.upload(
      screen.getByLabelText('Bill for line 2'),
      bill('hotel.jpg', 'image/jpeg'),
    );
    expect(await screen.findByText(/hotel\.jpg/)).toBeTruthy();
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    const saved = makeClaim(5);
    saved.lines = [
      { ...saved.lines[0], id: 50, receipt: null },
      { ...saved.lines[0], id: 51, receipt: null },
    ];
    server.expectOne('/api/claims').flush(saved);
    // only line 2 had a bill
    const upload = await waitFor(() => server.expectOne('/api/claims/5/lines/51/receipt'));
    expect(upload.request.body.get('file').name).toBe('hotel.jpg');
    server.expectNone('/api/claims/5/lines/50/receipt');
    upload.flush(saved);
    await waitFor(() =>
      expect(TestBed.inject(Router).navigate).toHaveBeenCalledWith(['/claims', 5]),
    );
  });

  it('refuses a bill of the wrong type', async () => {
    await setUp();
    await userEvent
      .setup({ applyAccept: false })
      .upload(screen.getByLabelText('Bill for line 1'), bill('notes.txt', 'text/plain'));
    expect(await screen.findByText('Only PDF, PNG or JPEG files')).toBeTruthy();
  });

  it('when editing, the bill of a new line goes to the new line', async () => {
    await setUp('5');
    const claim = { ...makeClaim(5), status: 'DRAFT', version: 3 };
    claim.lines[0].spent_on = dateText(new Date());
    server.expectOne('/api/claims/5').flush(claim);
    // the old line already has its bill
    expect(await screen.findByText('Uploaded: cab.pdf')).toBeTruthy();
    await userEvent.click(screen.getByRole('button', { name: 'Add line' }));
    await fillLine(1, 'Lunch with client', '400');
    await userEvent.upload(
      screen.getByLabelText('Bill for line 2'),
      bill('lunch.png', 'image/png'),
    );
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    const saved = {
      ...claim,
      lines: [claim.lines[0], { ...claim.lines[0], id: 77, receipt: null }],
    };
    server.expectOne('/api/claims/5').flush(saved);
    const upload = await waitFor(() => server.expectOne('/api/claims/5/lines/77/receipt'));
    expect(upload.request.body.get('file').name).toBe('lunch.png');
  });
});
