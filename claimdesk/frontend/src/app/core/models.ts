export type Role = 'EMPLOYEE' | 'MANAGER' | 'FINANCE';
export type Category = 'TRAVEL' | 'HOTEL' | 'MEALS' | 'OFFICE';
export type ClaimStatus =
  'DRAFT' | 'SUBMITTED' | 'MANAGER_APPROVED' | 'APPROVED' | 'RETURNED' | 'REJECTED' | 'PAID';
export type LoadState = 'loading' | 'success' | 'error';

export interface User {
  id: number;
  name: string;
  email: string;
  department: string;
  role: Role;
}

export interface LoginResult {
  access_token: string;
  user: User;
}

// money always comes as a string like "1250.00", never a float
export interface Receipt {
  file_name: string;
  content_type: string;
  size: number;
}

export interface ExpenseLine {
  id: number;
  category: Category;
  spent_on: string;
  description: string;
  amount: string;
  receipt: Receipt | null;
}

export interface Claim {
  id: number;
  employee_id: number;
  employee_name: string;
  department: string;
  title: string;
  status: ClaimStatus;
  total: string;
  needs_finance: boolean;
  note: string | null;
  version: number;
  created_at: string;
  lines: ExpenseLine[];
}

export interface HistoryStep {
  action: string;
  actor_name: string;
  note: string | null;
  at: string;
}

export interface LineInput {
  id?: number;
  category: Category;
  spent_on: string;
  description: string;
  amount: string;
}

export interface ClaimInput {
  title: string;
  lines: LineInput[];
  version?: number;
}

export interface Budget {
  department: string;
  year: number;
  month: number;
  amount: string;
  used: string;
  remaining: string;
}

export interface AppNotification {
  id: number;
  event: string;
  message: string;
  claim_id: number;
  read: boolean;
  created_at: string;
}

export interface Page<T> {
  items: T[];
  next_cursor: string | null;
}
