import { HttpEventType, provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { render, screen, waitFor } from '@testing-library/angular';
import userEvent from '@testing-library/user-event';
import { makeClaim } from '../../../testing/data';
import { ReceiptUpload } from './receipt-upload';

describe('ReceiptUpload', () => {
  const uploaded = vi.fn();
  let server: HttpTestingController;

  beforeEach(async () => {
    uploaded.mockClear();
    await render(ReceiptUpload, {
      inputs: { claimId: 5, lineId: 50, label: 'Receipt for cab' },
      on: { uploaded },
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    server = TestBed.inject(HttpTestingController);
  });

  function file(name: string, type: string, size = 10) {
    return new File([new Uint8Array(size)], name, { type });
  }

  it('shows the progress and gives back the claim', async () => {
    await userEvent.upload(
      screen.getByLabelText('Receipt for cab'),
      file('cab.pdf', 'application/pdf'),
    );
    const call = server.expectOne('/api/claims/5/lines/50/receipt');
    expect(call.request.body.get('file').name).toBe('cab.pdf');
    call.event({ type: HttpEventType.UploadProgress, loaded: 40, total: 100 });
    expect(await screen.findByLabelText('Uploading, 40%')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Upload bill' }).hasAttribute('disabled')).toBe(true);
    call.flush(makeClaim(5));
    expect(uploaded).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(screen.queryByLabelText(/Uploading/)).toBeNull());
  });

  it('refuses other file types before sending', async () => {
    const input = screen.getByLabelText('Receipt for cab');
    // applyAccept off so the test can pick a file the picker would hide
    await userEvent.setup({ applyAccept: false }).upload(input, file('notes.txt', 'text/plain'));
    expect(await screen.findByText('Only PDF, PNG or JPEG files')).toBeTruthy();
    server.expectNone('/api/claims/5/lines/50/receipt');
  });

  it('refuses files above 5 MB', async () => {
    const big = file('scan.png', 'image/png', 5 * 1024 * 1024 + 1);
    await userEvent.upload(screen.getByLabelText('Receipt for cab'), big);
    expect(await screen.findByText('The file is bigger than 5 MB')).toBeTruthy();
    server.expectNone('/api/claims/5/lines/50/receipt');
  });

  it('shows the duplicate message from the server', async () => {
    await userEvent.upload(
      screen.getByLabelText('Receipt for cab'),
      file('cab.pdf', 'application/pdf'),
    );
    server
      .expectOne('/api/claims/5/lines/50/receipt')
      .flush(
        { error: { code: 'DUPLICATE_RECEIPT', message: 'this receipt was already uploaded' } },
        { status: 409, statusText: 'Conflict' },
      );
    expect(await screen.findByText('This receipt was already uploaded')).toBeTruthy();
    expect(uploaded).not.toHaveBeenCalled();
  });
});
