import { Category } from '../core/models';

// same rules as backend/claimdesk/domain/policies.py, checked here so the
// employee sees the problem before sending. the server still checks again.

export interface Policy {
  label: string;
  max: number; // paise
  receiptAbove: number; // paise, 0 = always needs a receipt
}

export const POLICIES: Record<Category, Policy> = {
  TRAVEL: { label: 'Travel', max: 30000_00, receiptAbove: 0 },
  HOTEL: { label: 'Hotel', max: 8000_00, receiptAbove: 0 },
  MEALS: { label: 'Meals', max: 1500_00, receiptAbove: 500_00 },
  OFFICE: { label: 'Office', max: 5000_00, receiptAbove: 0 },
};

export const CATEGORIES = Object.keys(POLICIES) as Category[];
export const FINANCE_LIMIT = 25000_00;
export const MAX_LINES = 20;
export const MAX_AGE_DAYS = 60;

// yyyy-mm-dd in the local time zone
export function dateText(day: Date): string {
  const month = String(day.getMonth() + 1).padStart(2, '0');
  return `${day.getFullYear()}-${month}-${String(day.getDate()).padStart(2, '0')}`;
}

export function oldestDate(today: Date): string {
  const day = new Date(today);
  day.setDate(day.getDate() - MAX_AGE_DAYS);
  return dateText(day);
}

export function needsReceipt(category: Category, paise: number): boolean {
  return paise > POLICIES[category].receiptAbove;
}
