/**
 * Typed loader for the exported `deals.json` payload (zero DOM dependencies).
 */

import type { BadgeRegistry, Deal, DealsExport, FlyerMeta, StoreMeta, StoresIndexPayload } from '../types';

export interface LoadedDealsPayload {
  deals: Deal[];
  flyerMeta: FlyerMeta | null;
  storeMeta: StoreMeta | null;
  badgeRegistry: BadgeRegistry;
}

export async function fetchDealsPayload(url = 'deals.json'): Promise<LoadedDealsPayload> {
  const response = await fetch(`${url}?t=${Date.now()}`, { cache: 'no-store' });
  if (!response.ok) {
    throw new Error(`HTTP error! status: ${response.status}`);
  }
  const data = (await response.json()) as Deal[] | DealsExport;
  if (Array.isArray(data)) {
    return { deals: data, flyerMeta: null, storeMeta: null, badgeRegistry: {} };
  }
  return {
    deals: data?.deals ?? [],
    flyerMeta: data?.flyer ?? null,
    storeMeta: data?.store ?? null,
    badgeRegistry: data?.badge_registry ?? {},
  };
}

export async function fetchStoresIndex(url = 'stores.json'): Promise<StoresIndexPayload | null> {
  try {
    const response = await fetch(`${url}?t=${Date.now()}`, { cache: 'no-store' });
    if (!response.ok) return null;
    const payload = (await response.json()) as StoresIndexPayload;
    return Array.isArray(payload?.stores) ? payload : null;
  } catch {
    return null;
  }
}
