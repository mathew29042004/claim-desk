import { Component, OnInit, computed, inject, input, signal } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import {
  AbstractControl,
  FormBuilder,
  ReactiveFormsModule,
  ValidationErrors,
  Validators,
} from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { MatSnackBar } from '@angular/material/snack-bar';
import { Router, RouterLink } from '@angular/router';
import { lastValueFrom } from 'rxjs';
import { errorMessage } from '../../core/api-error';
import { Category, Claim, ClaimInput } from '../../core/models';
import { RupeesPipe, fromPaise, rupees, toPaise } from '../../shared/money';
import {
  CATEGORIES,
  FINANCE_LIMIT,
  MAX_LINES,
  POLICIES,
  dateText,
  needsReceipt,
  oldestDate,
} from '../../shared/policies';
import { ClaimsApi } from './claims-api';
import { BILL_TYPES, checkBill } from './bill-file';

export function checkAmount(control: AbstractControl): ValidationErrors | null {
  const paise = toPaise(control.value ?? '');
  if (paise === null || paise === 0) {
    return { amount: 'Write an amount like 1250.50' };
  }
  return null;
}

// date and category limit of one line, today is passed in so tests can fix it
export function checkLine(today: Date) {
  return (line: AbstractControl): ValidationErrors | null => {
    const { category, spent_on, amount } = line.value;
    if (spent_on && spent_on > dateText(today)) {
      return { line: 'The date is in the future' };
    }
    if (spent_on && spent_on < oldestDate(today)) {
      return { line: 'Expenses older than 60 days cannot be claimed' };
    }
    const paise = toPaise(amount ?? '');
    const policy = POLICIES[category as Category];
    if (paise !== null && policy && paise > policy.max) {
      return { line: `${policy.label} lines can be at most ${rupees(fromPaise(policy.max))}` };
    }
    return null;
  };
}

@Component({
  selector: 'app-claim-form-page',
  imports: [
    ReactiveFormsModule,
    RouterLink,
    RupeesPipe,
    MatButtonModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
  ],
  templateUrl: './claim-form-page.html',
  styleUrl: './claim-form-page.css',
})
export class ClaimFormPage implements OnInit {
  private api = inject(ClaimsApi);
  private router = inject(Router);
  private snackBar = inject(MatSnackBar);
  private fb = inject(FormBuilder).nonNullable;

  // from the url, only when editing
  id = input<string>();

  categories = CATEGORIES;
  policies = POLICIES;
  maxLines = MAX_LINES;
  today = new Date();
  sending = signal(false);
  serverError = signal('');
  loadError = signal('');
  // when editing, the form is shown only after the claim has loaded
  ready = signal(true);
  private version: number | undefined;
  billTypes = BILL_TYPES;

  form = this.fb.group({
    title: [
      '',
      [
        Validators.required,
        Validators.pattern(/\S/),
        Validators.minLength(3),
        Validators.maxLength(100),
      ],
    ],
    lines: this.fb.array([this.newLine()]),
  });
  lines = this.form.controls.lines;

  // the line values as a signal, so the total and the bills on the page update by
  // themselves (choosing a bill is async, angular would not redraw otherwise)
  values = toSignal(this.lines.valueChanges, { initialValue: this.lines.getRawValue() });
  total = computed(() => {
    let paise = 0;
    for (const line of this.values()) {
      paise += toPaise(line.amount ?? '') ?? 0;
    }
    return paise;
  });
  totalText = computed(() => fromPaise(this.total()));
  needsFinance = computed(() => this.total() > FINANCE_LIMIT);
  billCount = computed(() => {
    let count = 0;
    for (const line of this.values()) {
      if (line.bill || line.uploadedBill) {
        count++;
      }
    }
    return count;
  });
  // how many lines will need a receipt before submitting
  receiptCount = computed(() => {
    let count = 0;
    for (const line of this.values()) {
      const paise = toPaise(line.amount ?? '');
      if (paise !== null && line.category && needsReceipt(line.category, paise)) {
        count++;
      }
    }
    return count;
  });

  ngOnInit() {
    const id = this.id();
    if (id) {
      this.ready.set(false);
      this.api.get(Number(id)).subscribe({
        next: (claim) => this.fill(claim),
        error: (error) => this.loadError.set(errorMessage(error)),
      });
    }
  }

  newLine(category: Category = 'TRAVEL') {
    return this.fb.group(
      {
        id: this.fb.control<number | null>(null),
        category: [category, Validators.required],
        spent_on: [dateText(this.today), Validators.required],
        description: [
          '',
          [Validators.required, Validators.minLength(3), Validators.maxLength(200)],
        ],
        amount: ['', [Validators.required, checkAmount]],
        // the bill is not sent with the claim, it is uploaded right after saving
        bill: this.fb.control<File | null>(null),
        billError: [''],
        // name of the bill that is already on the server (when editing)
        uploadedBill: [''],
      },
      { validators: checkLine(this.today) },
    );
  }

  addLine() {
    this.lines.push(this.newLine());
  }

  removeLine(index: number) {
    this.lines.removeAt(index);
  }

  async chooseBill(index: number, picker: HTMLInputElement) {
    const file = picker.files?.[0];
    picker.value = '';
    if (!file) {
      return;
    }
    const line = this.lines.at(index);
    const bill = await checkBill(file);
    if (typeof bill === 'string') {
      line.patchValue({ bill: null, billError: bill });
    } else {
      line.patchValue({ bill, billError: '' });
    }
  }

  removeBill(index: number) {
    this.lines.at(index).patchValue({ bill: null });
  }

  receiptNeeded(index: number) {
    const { category, amount } = this.lines.at(index).getRawValue();
    const paise = toPaise(amount);
    return paise !== null && needsReceipt(category, paise);
  }

  private fill(claim: Claim) {
    if (claim.status !== 'DRAFT' && claim.status !== 'RETURNED') {
      this.loadError.set('Only a draft or a returned claim can be changed.');
      return;
    }
    this.version = claim.version;
    this.lines.clear();
    for (const line of claim.lines) {
      const group = this.newLine(line.category);
      group.patchValue({
        id: line.id,
        category: line.category,
        spent_on: line.spent_on,
        description: line.description,
        amount: line.amount,
        uploadedBill: line.receipt?.file_name ?? '',
      });
      this.lines.push(group);
    }
    this.form.controls.title.setValue(claim.title);
    this.ready.set(true);
  }

  save() {
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const value = this.form.getRawValue();
    const claim: ClaimInput = {
      title: value.title.trim(),
      lines: value.lines.map((line) => ({
        id: line.id ?? undefined,
        category: line.category,
        spent_on: line.spent_on,
        description: line.description.trim(),
        amount: fromPaise(toPaise(line.amount)!),
      })),
    };
    const id = this.id();
    if (id) {
      claim.version = this.version;
    }
    this.sending.set(true);
    this.serverError.set('');
    const call = id ? this.api.edit(Number(id), claim) : this.api.create(claim);
    call.subscribe({
      next: (saved) => this.sendBills(saved),
      error: (error) => {
        this.sending.set(false);
        this.serverError.set(errorMessage(error));
      },
    });
  }

  private async sendBills(saved: Claim) {
    const lines = this.lines.getRawValue();

    // which saved line is which: kept lines have their id, the new lines got new
    // ids and come back in the same order as in the form
    const sentIds = lines.map((line) => line.id);
    const newIds = [];
    for (const line of saved.lines) {
      if (!sentIds.includes(line.id)) {
        newIds.push(line.id);
      }
    }

    let sent = 0;
    try {
      for (const line of lines) {
        const lineId = line.id ?? newIds.shift();
        if (line.bill && lineId) {
          // one at a time, so a duplicate bill stops here with its message
          await lastValueFrom(this.api.upload(saved.id, lineId, line.bill));
          sent++;
        }
      }
    } catch (error) {
      this.done(saved, `Claim saved, but a bill was not uploaded: ${errorMessage(error)}`);
      return;
    }
    this.done(saved, sent > 0 ? 'Claim and bills saved.' : 'Claim saved.');
  }

  private done(saved: Claim, message: string) {
    this.snackBar.open(`${message} Check it and submit it.`, 'OK', { duration: 6000 });
    this.router.navigate(['/claims', saved.id]);
  }
}
