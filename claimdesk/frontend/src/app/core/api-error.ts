import { HttpErrorResponse } from '@angular/common/http';

export function errorMessage(error: unknown): string {
  if (error instanceof HttpErrorResponse && error.error?.error?.message) {
    const message: string = error.error.error.message;
    return message.charAt(0).toUpperCase() + message.slice(1);
  }
  return 'Something went wrong. Please try again.';
}
