import type { Category } from './types.ts';

export const PLASTIC_DESCRIPTION =
  'Only recyclable plastics are accepted. Non-recyclable plastic items are not accepted.';

const REMOVED_CATEGORY_NAMES = new Set([
  'mixed material',
  'mixed / other',
  'other',
  'other / unknown',
  'other/unknown',
  'unknown',
]);

export function isCustomerVisibleCategory(cat: Pick<Category, 'slug' | 'name'>): boolean {
  if (cat.slug === 'mixed-other') return false;
  return !REMOVED_CATEGORY_NAMES.has(cat.name.trim().toLowerCase());
}

export function hasValidRate(ratePerKg: number | null | undefined): ratePerKg is number {
  return typeof ratePerKg === 'number' && Number.isFinite(ratePerKg) && ratePerKg > 0;
}

export function calculateCategoryAmount(
  quantityKg: number,
  ratePerKg: number | null | undefined
): number | null {
  if (!Number.isFinite(quantityKg) || quantityKg <= 0) return 0;
  if (!hasValidRate(ratePerKg)) return null;
  return Math.round(quantityKg * ratePerKg * 100) / 100;
}

export function formatInr(amount: number): string {
  const rounded = Math.round(amount * 100) / 100;
  const hasDecimals = Math.abs(rounded % 1) > 1e-6;
  return `₹${rounded.toLocaleString('en-IN', {
    minimumFractionDigits: hasDecimals ? 2 : 0,
    maximumFractionDigits: 2,
  })}`;
}

export interface CalculatedLineItem {
  category_id: number;
  category_name: string;
  unit: string;
  est_weight: number;
  rate_per_kg: number;
  has_valid_rate: boolean;
  amount: number | null;
}

export function calculateCategoryLineItems(
  categories: Category[],
  weights: Record<number, number>
): {
  items: CalculatedLineItem[];
  totalWeight: number;
  grandTotal: number;
  hasUnavailablePrice: boolean;
} {
  const items: CalculatedLineItem[] = [];
  let totalWeight = 0;
  let grandTotal = 0;
  let hasUnavailablePrice = false;

  for (const c of categories) {
    if (!isCustomerVisibleCategory(c)) continue;
    const w = Math.round((Number(weights[c.id]) || 0) * 1000) / 1000;
    if (w <= 0) continue;

    const validRate = hasValidRate(c.rate_per_kg);
    const amount = calculateCategoryAmount(w, c.rate_per_kg);
    if (amount === null) {
      hasUnavailablePrice = true;
    } else {
      grandTotal += amount;
    }
    totalWeight += w;

    items.push({
      category_id: c.id,
      category_name: c.name,
      unit: c.unit || 'kg',
      est_weight: w,
      rate_per_kg: c.rate_per_kg,
      has_valid_rate: validRate,
      amount,
    });
  }

  return {
    items,
    totalWeight: Math.round(totalWeight * 1000) / 1000,
    grandTotal: Math.round(grandTotal * 100) / 100,
    hasUnavailablePrice,
  };
}
