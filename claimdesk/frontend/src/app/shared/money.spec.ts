import { RupeesPipe, fromPaise, toPaise } from './money';
import { needsReceipt, oldestDate } from './policies';

describe('money', () => {
  it.each([
    ['1250', 125000],
    ['1250.5', 125050],
    ['0.10', 10],
    [' 99.99 ', 9999],
  ])('reads %s as %d paise', (text, paise) => {
    expect(toPaise(text)).toBe(paise);
  });

  it.each(['', 'abc', '-5', '1.234', '1e5', '12,000'])('refuses %j', (text) => {
    expect(toPaise(text)).toBeNull();
  });

  it('adds without float errors', () => {
    const total = (toPaise('0.10') ?? 0) + (toPaise('0.20') ?? 0);
    expect(fromPaise(total)).toBe('0.30');
  });

  it('shows rupees the Indian way', () => {
    expect(new RupeesPipe().transform('125000.00')).toBe('₹1,25,000.00');
  });
});

describe('policies', () => {
  it('needs a meals receipt only above ₹500', () => {
    expect(needsReceipt('MEALS', 500_00)).toBe(false);
    expect(needsReceipt('MEALS', 500_01)).toBe(true);
    expect(needsReceipt('TRAVEL', 1)).toBe(true);
  });

  it('goes back 60 days', () => {
    expect(oldestDate(new Date(2026, 5, 15))).toBe('2026-04-16');
  });
});
