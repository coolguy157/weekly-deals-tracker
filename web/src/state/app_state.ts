/**
 * Central typed application state store and persistence wrappers.
 */

import {
  getProductKey,
  getUniqueProducts as _getUniqueProducts,
  loadSavedItemRatings,
  loadSavedShoppingList as _loadSavedShoppingList,
  saveItemRatings as _saveItemRatings,
  saveShoppingList as _saveShoppingList,
} from '../lib/preferences';
import type {
  BadgeRegistry,
  Deal,
  FlyerMeta,
  ItemRating,
  NonNullItemRating,
  ShoppingListItem,
  StoreIndexEntry,
  StoreMeta,
  UniqueProduct,
} from '../types';

export interface AppState {
  allDeals: Deal[];
  flyerMeta: FlyerMeta | null;
  storeMeta: StoreMeta | null;
  availableStores: StoreIndexEntry[];
  activeStoreSlug: string | null;
  badgeRegistry: BadgeRegistry;
  activeCategory: string;
  activeFilter: string | null;
  searchQuery: string;
  activeSort: string;
  viewMode: 'grid' | 'table';
  groupByAd: boolean;
  expandedGroupIds: Set<string>;
  singleRateExpandedDealIds: Set<number>;
  shoppingList: ShoppingListItem[];
  itemRatings: Record<string, NonNullItemRating>;
  activeTab: 'deals' | 'categorize';
  pendingFeedRefresh: boolean;
  catSearchQuery: string;
  catActiveStatus: string;
  catActiveCategory: string;
  catActiveSort: string;
}

export function createInitialAppState(): AppState {
  return {
    allDeals: [],
    flyerMeta: null,
    storeMeta: null,
    availableStores: [],
    activeStoreSlug: null,
    badgeRegistry: {},
    activeCategory: 'ALL',
    activeFilter: null,
    searchQuery: '',
    activeSort: 'featured',
    viewMode: 'grid',
    groupByAd: true,
    expandedGroupIds: new Set<string>(),
    singleRateExpandedDealIds: new Set<number>(),
    shoppingList: [],
    itemRatings: {},
    activeTab: 'deals',
    pendingFeedRefresh: false,
    catSearchQuery: '',
    catActiveStatus: 'all',
    catActiveCategory: 'ALL',
    catActiveSort: 'name_asc',
  };
}

export function getItemRating(state: AppState, item: Deal | UniqueProduct): ItemRating {
  const key = getProductKey(item);
  return key ? (state.itemRatings[key] ?? null) : null;
}

export function getUniqueProducts(state: AppState): UniqueProduct[] {
  return _getUniqueProducts(state.allDeals) as UniqueProduct[];
}

export function hydrateShoppingList(state: AppState): void {
  state.shoppingList = _loadSavedShoppingList(state.storeMeta, state.flyerMeta) as ShoppingListItem[];
}

export function persistShoppingList(state: AppState): void {
  _saveShoppingList(state.shoppingList, state.storeMeta, state.flyerMeta);
}

export function hydrateItemRatings(state: AppState): void {
  state.itemRatings = loadSavedItemRatings() as Record<string, NonNullItemRating>;
}

export function persistItemRatings(state: AppState): void {
  _saveItemRatings(state.itemRatings);
}

export function toShoppingListItem(deal: Deal): ShoppingListItem {
  return {
    id: deal.deal_id,
    deal_id: deal.deal_id,
    name: deal.name,
    price: deal.price ?? 0,
    unit_price: deal.unit_price ?? null,
    unit_type: deal.unit_type ?? null,
    page: deal.page ?? 1,
    checked: false,
  };
}

export function createToastNotifier(toastEl: HTMLElement | null): (msg: string) => void {
  let timer: number | undefined;
  return (msg: string) => {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.classList.add('show');
    if (timer !== undefined) {
      window.clearTimeout(timer);
    }
    timer = window.setTimeout(() => {
      toastEl.classList.remove('show');
    }, 2500);
  };
}
