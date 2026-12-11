import { Pipe, PipeTransform } from '@angular/core';

// we add money in paise (whole numbers) so 0.1 + 0.2 problems can't happen

const MONEY = /^\d{1,10}(\.\d{1,2})?$/;

// "1250.5" -> 125050, or null if it isn't a valid amount
export function toPaise(text: string): number | null {
  const value = text.trim();
  if (!MONEY.test(value)) {
    return null;
  }
  const [rupees, paise = ''] = value.split('.');
  return Number(rupees) * 100 + Number(paise.padEnd(2, '0'));
}

// 125050 -> "1250.50"
export function fromPaise(paise: number): string {
  const rupees = Math.floor(paise / 100);
  return `${rupees}.${String(paise % 100).padStart(2, '0')}`;
}

const format = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' });

// "125000.00" -> "₹1,25,000.00". Number() is fine here, it's only for showing
export function rupees(amount: string | number): string {
  return format.format(Number(amount));
}

@Pipe({ name: 'rupees' })
export class RupeesPipe implements PipeTransform {
  transform(amount: string | number): string {
    return rupees(amount);
  }
}
