import { Component, computed, input } from '@angular/core';
import { ClaimStatus } from '../core/models';

const TEXT: Record<ClaimStatus, string> = {
  DRAFT: 'Draft',
  SUBMITTED: 'Waiting for manager',
  MANAGER_APPROVED: 'Waiting for finance',
  APPROVED: 'Approved',
  RETURNED: 'Returned',
  REJECTED: 'Rejected',
  PAID: 'Paid',
};

@Component({
  selector: 'app-status-label',
  template: `<span [class]="'label ' + status()">{{ text() }}</span>`,
  styles: `
    .label {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 600;
      white-space: nowrap;
    }
    /* small dot in the same colour as the text */
    .label::before {
      content: '';
      width: 6px;
      height: 6px;
      border-radius: 50%;
      background: currentColor;
    }
    .DRAFT {
      background: var(--draft);
      color: var(--draft-text);
    }
    .SUBMITTED,
    .MANAGER_APPROVED {
      background: var(--waiting);
      color: var(--waiting-text);
    }
    .APPROVED {
      background: var(--approved);
      color: var(--approved-text);
    }
    .PAID {
      background: var(--paid);
      color: var(--paid-text);
    }
    .RETURNED {
      background: var(--returned);
      color: var(--returned-text);
    }
    .REJECTED {
      background: var(--rejected);
      color: var(--rejected-text);
    }
  `,
})
export class StatusLabel {
  status = input.required<ClaimStatus>();
  text = computed(() => TEXT[this.status()]);
}
