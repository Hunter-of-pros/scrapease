import React from 'react';
import { formatInr, type CalculatedLineItem } from '../shared/pricing.ts';

interface CategoryBreakdownTableProps {
  items: CalculatedLineItem[];
  grandTotal: number;
  hasUnavailablePrice?: boolean;
}

export function CategoryBreakdownTable({
  items,
  grandTotal,
  hasUnavailablePrice = false,
}: CategoryBreakdownTableProps) {
  if (items.length === 0) return null;

  return (
    <div className="border border-slate-200 rounded-xl overflow-x-auto bg-white">
      <table className="w-full text-sm text-left">
        <thead className="bg-slate-50 border-b border-slate-200 text-xs font-semibold text-slate-600">
          <tr>
            <th className="py-2.5 px-4">Waste Category</th>
            <th className="py-2.5 px-4 text-right">Quantity</th>
            <th className="py-2.5 px-4 text-right">Rate</th>
            <th className="py-2.5 px-4 text-right">Amount</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {items.map((it) => (
            <tr key={it.category_id}>
              <td className="py-2.5 px-4 font-medium text-slate-900">{it.category_name}</td>
              <td className="py-2.5 px-4 text-right font-mono text-slate-700">
                {it.est_weight} {it.unit}
              </td>
              <td className="py-2.5 px-4 text-right font-mono text-slate-600">
                {it.has_valid_rate ? `${formatInr(it.rate_per_kg)}/${it.unit}` : 'Price unavailable'}
              </td>
              <td className="py-2.5 px-4 text-right font-mono font-semibold text-emerald-700">
                {it.amount !== null ? formatInr(it.amount) : 'Price unavailable'}
              </td>
            </tr>
          ))}
        </tbody>
        <tfoot className="bg-emerald-50/60 border-t border-slate-200">
          <tr>
            <td colSpan={3} className="py-3 px-4 font-bold text-slate-900">
              Grand Total{hasUnavailablePrice ? ' (excluding unavailable rates)' : ''}
            </td>
            <td className="py-3 px-4 text-right font-mono text-base font-bold text-emerald-800">
              {formatInr(grandTotal)}
            </td>
          </tr>
        </tfoot>
      </table>
    </div>
  );
}
