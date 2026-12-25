/**
 * Ad grouping logic and group data model for deals_tracker/web (zero DOM dependencies).
 */

import {
  getGroceryDepartment,
  isAtlBadge,
  isGreatBadge,
  isMatchAtl,
  isNewAtl,
  isPointsDeal,
  isPointsFreebie,
} from './formatters';

export function getGroupKey(deal) {
  if (deal.group_key) {
    return deal.group_key;
  }
  if (deal.ad_id) {
    return `ad_${deal.ad_id}`;
  }
  return `deal_${deal.deal_id}`;
}

export function synthesizeGroupTitle(items) {
  if (!items || items.length === 0) {
    return 'Deal Item';
  }
  const exportedTitle = items.find(it => it.group_title)?.group_title;
  if (exportedTitle) {
    return exportedTitle;
  }
  if (items.length === 1) {
    return items[0].name || 'Deal Item';
  }
  const adTitle = items.find(it => it.ad_title)?.ad_title;
  if (adTitle && adTitle.trim()) {
    return adTitle.trim();
  }
  const rep = items[0];
  const cat = (rep.category && rep.category !== 'Other') ? rep.category : (rep.department || getGroceryDepartment(rep) || 'Featured');
  return `${cat} Selection (${items.length} Items)`;
}

import type { ItemRating } from '../types';

export function buildGroupObject(groupId: string, items: any[], getItemRating: (item: any) => ItemRating = () => null) {
  const isMulti = items.length > 1;
  const brands = Array.from(new Set(items.map(it => it.brand).filter(Boolean))).sort();
  const prices = items.map(it => it.price).filter(p => p != null && !isNaN(p));
  const minPrice = prices.length ? Math.min(...prices) : null;
  const maxPrice = prices.length ? Math.max(...prices) : null;

  // Determine most common unit type in the group
  const unitTypeCounts = {};
  items.forEach(it => {
    if (it.unit_type) unitTypeCounts[it.unit_type] = (unitTypeCounts[it.unit_type] || 0) + 1;
  });
  const sortedUnitTypes = Object.keys(unitTypeCounts).sort((a, b) => unitTypeCounts[b] - unitTypeCounts[a]);
  const primaryUnitType = sortedUnitTypes[0] || null;

  // Only compute unit price range across items sharing the primary unit type
  const matchingUnitItems = primaryUnitType ? items.filter(it => it.unit_type === primaryUnitType && it.unit_price != null && !isNaN(it.unit_price)) : [];
  const minUnitPrice = matchingUnitItems.length ? Math.min(...matchingUnitItems.map(it => it.unit_price)) : null;
  const maxUnitPrice = matchingUnitItems.length ? Math.max(...matchingUnitItems.map(it => it.unit_price)) : null;

  const promoDetail = items.find(it => it.promo_detail)?.promo_detail || items[0].promo_detail || '';
  const promoType = items.find(it => it.promo_type && it.promo_type !== 'standard')?.promo_type || items[0].promo_type || 'standard';

  const hasNewAtl = items.some(it => isNewAtl(it));
  const hasMatchAtl = items.some(it => isMatchAtl(it));
  const hasAtl = hasNewAtl || hasMatchAtl || items.some(it => isAtlBadge(it.badge));
  const hasGreat = items.some(it => isGreatBadge(it.badge) || isAtlBadge(it.badge));
  const hasCatBest = items.some(it => it.is_category_best);
  const hasPointsFreebie = items.some(it => isPointsFreebie(it));
  const hasPointsDeal = items.some(it => isPointsDeal(it));
  const hasLoved = items.some(it => getItemRating(it) === 'love');
  const hasDealOnly = items.some(it => getItemRating(it) === 'deal_only');
  const isQualifyingDealItem = (it) => isAtlBadge(it.badge) || isGreatBadge(it.badge) || it.is_category_best || isPointsFreebie(it) || (it.promo_type && it.promo_type !== 'standard');
  const hasGatedDealOnly = items.some(it => getItemRating(it) === 'deal_only' && isQualifyingDealItem(it));
  const hasGiveaway = items.some(it => getItemRating(it) === 'giveaway');
  const allHidden = items.length > 0 && items.every(it => getItemRating(it) === 'hide');
  const hasFreeGiveaway = items.some(it => getItemRating(it) === 'giveaway' && (it.price == null || it.price <= 0.25 || isPointsFreebie(it)));
  const isFrontPage = items.some(it => it.is_front_page);
  const page = items[0].page || 1;
  const category = items[0].category || 'Other';
  const department = items[0].department || getGroceryDepartment(items[0]);

  const title = synthesizeGroupTitle(items);
  // Consume backend-computed meal-deal flags instead of regex-parsing prose titles/details.
  const isMealDeal =
    items.some(it => it.is_meal_deal === true) ||
    groupId.startsWith('meal_deal_') ||
    promoType === 'meal_deal';
  let anchorItem = null;
  if (isMealDeal && items.length > 0) {
    anchorItem = items.find(it => it.is_meal_deal_anchor === true) || null;
    if (!anchorItem) {
      const pricedItems = items.filter(it => (it.price || 0) > 0);
      if (pricedItems.length > 0) {
        anchorItem = pricedItems.reduce((prev, curr) => ((curr.price || 0) > (prev.price || 0) ? curr : prev), pricedItems[0]);
      } else {
        anchorItem = items[0];
      }
    }
  }

  let representativeDeal = anchorItem;
  if (!representativeDeal) {
    if (hasNewAtl) {
      representativeDeal = items.find(it => isNewAtl(it));
    } else if (hasMatchAtl) {
      representativeDeal = items.find(it => isMatchAtl(it));
    } else {
      representativeDeal = items[0];
    }
  }

  return {
    groupId,
    isMulti,
    isMealDeal,
    anchorItem,
    items,
    title,
    page,
    isFrontPage,
    category,
    department,
    brands,
    minPrice,
    maxPrice,
    minUnitPrice,
    maxUnitPrice,
    primaryUnitType,
    promoDetail,
    promoType,
    hasPointsFreebie,
    hasPointsDeal,
    hasNewAtl,
    hasMatchAtl,
    hasAtl,
    hasGreat,
    hasCatBest,
    hasLoved,
    hasDealOnly,
    hasGatedDealOnly,
    hasGiveaway,
    allHidden,
    hasFreeGiveaway,
    representativeDeal,
  };
}

export function buildAllGroups(allDeals: any[], getItemRating: (item: any) => ItemRating = () => null) {
  const groupsMap = new Map();
  allDeals.forEach(d => {
    const key = getGroupKey(d);
    if (!groupsMap.has(key)) {
      groupsMap.set(key, []);
    }
    const existingItems = groupsMap.get(key);
    // Deduplicate identical product instances inside the same group
    if (!existingItems.some(it => it.product_id === d.product_id && it.deal_id === d.deal_id)) {
      if (!existingItems.some(it => it.name === d.name && Math.abs((it.price || 0) - (d.price || 0)) < 0.01)) {
        existingItems.push(d);
      }
    }
  });

  // Meal-deal sub-ad merging is performed canonically in Python (export_service.py / grouping.py).
  const groups: ReturnType<typeof buildGroupObject>[] = [];
  groupsMap.forEach((items, key) => {
    groups.push(buildGroupObject(key, items, getItemRating));
  });
  return groups;
}
