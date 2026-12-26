/**
 * LocalStorage persistence for shopping list and user item preferences/ratings.
 */

import { getGroceryDepartment } from './formatters';

export const ITEM_RATINGS_STORAGE_KEY = 'grocery_item_ratings_v1';

export function getShoppingListStorageKey(storeMeta, flyerMeta) {
  const merchant = (storeMeta && storeMeta.merchant) || (flyerMeta && flyerMeta.merchant);
  if (merchant) {
    const cleanMerchant = merchant.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '');
    return `${cleanMerchant}_shopping_list`;
  }
  return 'giant_lewisburg_shopping_list';
}

export function loadSavedShoppingList(storeMeta, flyerMeta) {
  try {
    const key = getShoppingListStorageKey(storeMeta, flyerMeta);
    const saved = localStorage.getItem(key) || localStorage.getItem('giant_lewisburg_shopping_list');
    if (saved) {
      return JSON.parse(saved);
    }
  } catch (e) {
    console.warn('Could not load shopping list from localStorage', e);
  }
  return [];
}

export function saveShoppingList(list, storeMeta, flyerMeta) {
  try {
    const key = getShoppingListStorageKey(storeMeta, flyerMeta);
    localStorage.setItem(key, JSON.stringify(list));
  } catch (e) {
    console.warn('Could not save shopping list', e);
  }
}

export function loadSavedItemRatings() {
  try {
    const saved = localStorage.getItem(ITEM_RATINGS_STORAGE_KEY);
    if (saved) {
      return JSON.parse(saved);
    }
  } catch (e) {
    console.warn('Could not load item ratings from localStorage', e);
  }
  return {};
}

export function saveItemRatings(ratings) {
  try {
    localStorage.setItem(ITEM_RATINGS_STORAGE_KEY, JSON.stringify(ratings));
  } catch (e) {
    console.warn('Could not save item ratings to localStorage', e);
  }
}

const ACTIVE_STORE_STORAGE_KEY = 'deals_active_store_slug';

export function loadActiveStoreSlug(): string | null {
  try {
    return localStorage.getItem(ACTIVE_STORE_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function saveActiveStoreSlug(slug: string): void {
  try {
    localStorage.setItem(ACTIVE_STORE_STORAGE_KEY, slug);
  } catch {
    // Ignore storage quota/privacy mode failures
  }
}

export function getProductKey(item) {
  if (!item) return '';
  if (item.product_id != null && item.product_id !== 0) {
    return `pid_${item.product_id}`;
  }
  const cleanName = (item.name || '').toLowerCase().replace(/[^a-z0-9]/g, '_').slice(0, 50);
  return `name_${cleanName}`;
}

export function getUniqueProducts(allDeals) {
  const productsMap = new Map();
  allDeals.forEach(d => {
    const key = getProductKey(d);
    if (!productsMap.has(key)) {
      productsMap.set(key, {
        key,
        product_id: d.product_id,
        name: d.name,
        brand: d.brand || '',
        category: d.category || 'Other',
        department: d.department || getGroceryDepartment(d),
        price: d.price,
        unit_price: d.unit_price,
        unit_type: d.unit_type,
        deal_id: d.deal_id,
        badge: d.badge || '',
        is_front_page: d.is_front_page || false,
      });
    } else {
      const existing = productsMap.get(key);
      if (d.price != null && (existing.price == null || d.price < existing.price)) {
        existing.price = d.price;
        existing.unit_price = d.unit_price;
        existing.deal_id = d.deal_id;
      }
    }
  });
  return Array.from(productsMap.values());
}
