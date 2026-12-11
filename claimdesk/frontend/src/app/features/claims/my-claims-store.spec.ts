import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { makeClaim } from '../../../testing/data';
import { MyClaimsStore } from './my-claims-store';

describe('MyClaimsStore', () => {
  let store: InstanceType<typeof MyClaimsStore>;
  let server: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [MyClaimsStore, provideHttpClient(), provideHttpClientTesting()],
    });
    store = TestBed.inject(MyClaimsStore);
    server = TestBed.inject(HttpTestingController);
  });

  function answer(params: string, items = [makeClaim(1)], next: string | null = null) {
    const call = server.expectOne((request) => request.url === '/api/claims');
    expect(call.request.params.toString()).toBe(params);
    call.flush({ items, next_cursor: next });
  }

  it('loads my claims', () => {
    store.load();
    expect(store.state()).toBe('loading');
    answer('view=mine&limit=10');
    expect(store.state()).toBe('success');
    expect(store.claims().length).toBe(1);
  });

  it('goes to the next page and back with the cursor', () => {
    store.load();
    answer('view=mine&limit=10', [makeClaim(1)], 'abc');
    expect(store.hasNext()).toBe(true);
    store.nextPage();
    answer('view=mine&limit=10&cursor=abc', [makeClaim(2)]);
    expect(store.hasPrevious()).toBe(true);
    expect(store.hasNext()).toBe(false);
    store.previousPage();
    answer('view=mine&limit=10');
    expect(store.hasPrevious()).toBe(false);
  });

  it('starts from page one when the filter changes', () => {
    store.load();
    answer('view=mine&limit=10', [makeClaim(1)], 'abc');
    store.nextPage();
    answer('view=mine&limit=10&cursor=abc');
    store.setStatus('PAID');
    answer('view=mine&limit=10&status=PAID');
    expect(store.hasPrevious()).toBe(false);
  });

  it('remembers a failed load', () => {
    store.load();
    server
      .expectOne((request) => request.url === '/api/claims')
      .flush(null, { status: 500, statusText: 'Error' });
    expect(store.state()).toBe('error');
  });
});
