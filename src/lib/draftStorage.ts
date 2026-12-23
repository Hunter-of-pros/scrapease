export interface PickupDraft {
  weights?: Record<number, number>;
  notes?: string;
  line1?: string;
  line2?: string;
  pincode?: string;
  area?: string;
}

const DRAFT_KEY = 'scrapease_pickup_draft';

export function loadPickupDraft(): PickupDraft {
  try {
    const raw = window.sessionStorage.getItem(DRAFT_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    return typeof parsed === 'object' && parsed !== null ? (parsed as PickupDraft) : {};
  } catch {
    return {};
  }
}

export function savePickupDraft(patch: Partial<PickupDraft>): void {
  try {
    const current = loadPickupDraft();
    const next = { ...current, ...patch };
    window.sessionStorage.setItem(DRAFT_KEY, JSON.stringify(next));
  } catch {
    // Ignore storage quota or private-mode errors
  }
}

export function clearPickupDraft(): void {
  try {
    window.sessionStorage.removeItem(DRAFT_KEY);
  } catch {
    // Ignore
  }
}
