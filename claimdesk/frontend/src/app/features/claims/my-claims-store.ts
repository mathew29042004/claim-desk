import { computed, inject } from '@angular/core';
import { patchState, signalStore, withComputed, withMethods, withState } from '@ngrx/signals';
import { Claim, ClaimStatus, LoadState } from '../../core/models';
import { ClaimsApi } from './claims-api';

interface MyClaimsState {
  claims: Claim[];
  state: LoadState;
  status: ClaimStatus | '';
  // cursors of the pages we have seen, null = first page
  cursors: (string | null)[];
  nextCursor: string | null;
}

const start: MyClaimsState = {
  claims: [],
  state: 'loading',
  status: '',
  cursors: [null],
  nextCursor: null,
};

// tried the ngrx signal store here, the other pages use plain signals
export const MyClaimsStore = signalStore(
  withState(start),
  withComputed(({ cursors, nextCursor }) => ({
    hasNext: computed(() => nextCursor() !== null),
    hasPrevious: computed(() => cursors().length > 1),
  })),
  withMethods((store, api = inject(ClaimsApi)) => {
    function load() {
      const cursor = store.cursors()[store.cursors().length - 1];
      patchState(store, { state: 'loading' });
      api.list('mine', store.status(), cursor, 10).subscribe({
        next: (page) =>
          patchState(store, { claims: page.items, nextCursor: page.next_cursor, state: 'success' }),
        error: () => patchState(store, { state: 'error' }),
      });
    }

    return {
      load,
      setStatus(status: ClaimStatus | '') {
        patchState(store, { status, cursors: [null] });
        load();
      },
      nextPage() {
        patchState(store, { cursors: [...store.cursors(), store.nextCursor()] });
        load();
      },
      previousPage() {
        patchState(store, { cursors: store.cursors().slice(0, -1) });
        load();
      },
    };
  }),
);
