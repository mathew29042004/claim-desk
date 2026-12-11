import { Claim, Role } from '../app/core/models';

export function signIn(role: Role = 'EMPLOYEE') {
  const user = {
    id: 6,
    name: 'Divya Sharma',
    email: 'divya@example.com',
    department: 'Engineering',
    role,
  };
  sessionStorage.setItem('claimdesk-login', JSON.stringify({ access_token: 'abc', user }));
}

export function makeClaim(id: number, total = '1200.00'): Claim {
  return {
    id,
    employee_id: 6,
    employee_name: 'Divya Sharma',
    department: 'Engineering',
    title: `Claim ${id}`,
    status: 'SUBMITTED',
    total,
    needs_finance: Number(total) > 25000,
    note: null,
    version: 1,
    created_at: '2026-06-10T10:00:00Z',
    lines: [
      {
        id: id * 10,
        category: 'TRAVEL',
        spent_on: '2026-06-05',
        description: 'Cab to the client office',
        amount: total,
        receipt: { file_name: 'cab.pdf', content_type: 'application/pdf', size: 1200 },
      },
    ],
  };
}
