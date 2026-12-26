/**
 * Declarative badge HTML rendering backed by the exported Python badge_registry
 * and shared formatters.js predicates (zero DOM dependencies).
 */

import {
  badgeKey as _badgeKey,
  escapeHtml,
  isAtlBadge,
  isGreatBadge,
  isMatchAtl,
  isNewAtl,
  isPointsDeal,
  isPointsFreebie,
} from './formatters';

function _getRegistryEntry(badgeRegistry, key) {
  return (badgeRegistry && key && badgeRegistry[key]) || null;
}

function _resolvePrimaryBadge(d, rawBadge, badgeRegistry) {
  const newAtl = isNewAtl(d);
  const matchAtl = isMatchAtl(d);
  const atl = isAtlBadge(d);
  const isFree = isPointsFreebie(d) || (d.price != null && d.price === 0);
  const ptsDeal = isPointsDeal(d);
  const catBest = !!d.is_category_best;
  const great = isGreatBadge(d.badge);
  const isHike = rawBadge === 'PRICE_HIKE';

  let lookupKey = rawBadge;
  if (isFree) lookupKey = 'POINTS_FREEBIE';
  else if (newAtl) lookupKey = 'NEW_ALL_TIME_LOW';
  else if (matchAtl) lookupKey = 'MATCHES_ATL';
  else if (atl) lookupKey = 'ALL_TIME_LOW';
  else if (ptsDeal) lookupKey = 'POINTS_DEAL';
  else if (great) lookupKey = 'BEAT_AVERAGE';

  const entry = _getRegistryEntry(badgeRegistry, lookupKey);
  const label = (entry && entry.web_label) || '';
  const cssClass = (entry && entry.css_class) || '';
  const tier = (entry && entry.tier) || 'routine';
  return { entry, lookupKey, label, cssClass, tier, isFree, newAtl, matchAtl, atl, ptsDeal, catBest, great, isHike };
}

function _isPriceAboveAvg(d) {
  if (typeof d.is_price_above_avg === 'boolean') return d.is_price_above_avg;
  return d.diff_pct_vs_avg != null && d.diff_pct_vs_avg > 0;
}

import { GENERATED_RATING_SPECS } from '../generated/contracts';
import type { BadgeRegistry, Deal, ItemRating } from '../types';

function _renderAtlScopeBadge(d: Deal): string | null {
  if (d.atl_scope === 'area_and_store') {
    return '<span class="deal-badge atl-scope-both">📍 AREA & STORE ATL</span>';
  }
  if (d.atl_scope === 'area_only') {
    return '<span class="deal-badge atl-scope-area">📍 AREA ATL</span>';
  }
  if (d.atl_scope === 'store_only') {
    const areaTip = d.area_best_merchant && d.area_historical_min != null
      ? `Area low: $${Number(d.area_historical_min).toFixed(2)} at ${escapeHtml(String(d.area_best_merchant))}`
      : 'Store-specific all-time low';
    return `<span class="deal-badge atl-scope-store" title="${areaTip}">🏪 STORE ATL</span>`;
  }
  return null;
}

export function renderBadgeHtml(
  d: Deal | null | undefined,
  {
    badgeRegistry = {},
    getItemRating = () => null,
  }: { badgeRegistry?: BadgeRegistry; getItemRating?: (item: Deal) => ItemRating } = {},
) {
  if (!d) return '';
  const rawBadge = _badgeKey(d);
  const meta = _getRegistryEntry(badgeRegistry, rawBadge);
  const primary = _resolvePrimaryBadge(d, rawBadge, badgeRegistry);
  const badges: string[] = [];
  const rating = getItemRating(d);

  // Dual-state badges for user-rated items, reading labels/tiers from generated contracts
  const ratingSpec = rating ? GENERATED_RATING_SPECS[rating] : null;
  if (ratingSpec) {
    if (rating === 'love') {
      if (primary.isFree || primary.newAtl || primary.matchAtl || primary.atl) {
        badges.push(`<span class="deal-badge ${ratingSpec.badge_class} loved-best">${ratingSpec.badge_prefix} • ${escapeHtml(primary.label)}</span>`);
      } else if (primary.ptsDeal) {
        badges.push(`<span class="deal-badge ${ratingSpec.badge_class} loved-great">${ratingSpec.badge_prefix} • ${escapeHtml(primary.label)}</span>`);
      } else if (primary.catBest) {
        badges.push(`<span class="deal-badge ${ratingSpec.badge_class} loved-great">${ratingSpec.badge_prefix} • 🏆 BEST IN CATEGORY</span>`);
      } else if (primary.great) {
        badges.push(`<span class="deal-badge ${ratingSpec.badge_class} loved-great">${ratingSpec.badge_prefix} • ${escapeHtml(primary.label)}</span>`);
      } else if (primary.isHike || _isPriceAboveAvg(d)) {
        badges.push(`<span class="deal-badge ${ratingSpec.badge_class} loved-modest">${ratingSpec.badge_prefix} • ⚠️ MODEST DEAL</span>`);
      } else {
        badges.push(`<span class="deal-badge ${ratingSpec.badge_class} loved-routine">${ratingSpec.badge_prefix} • ℹ️ ROUTINE SALE</span>`);
      }
    } else if (rating === 'deal_only') {
      if (primary.isFree || primary.newAtl || primary.matchAtl || primary.atl) {
        badges.push(`<span class="deal-badge ${ratingSpec.badge_class} deal-only-best">${ratingSpec.badge_prefix} • ${escapeHtml(primary.label)}</span>`);
      } else if (primary.ptsDeal || primary.great) {
        badges.push(`<span class="deal-badge ${ratingSpec.badge_class} deal-only-great">${ratingSpec.badge_prefix} • ${escapeHtml(primary.label)}</span>`);
      } else if (primary.catBest) {
        badges.push(`<span class="deal-badge ${ratingSpec.badge_class} deal-only-great">${ratingSpec.badge_prefix} • 🏆 BEST IN CATEGORY</span>`);
      } else {
        badges.push(`<span class="deal-badge ${ratingSpec.badge_class}">${ratingSpec.badge_prefix}</span>`);
      }
    } else {
      badges.push(`<span class="deal-badge ${ratingSpec.badge_class}">${ratingSpec.badge_prefix}</span>`);
    }
  }

  // Primary deal badge for non-loved/deal-only items
  if (rating !== 'love' && rating !== 'deal_only') {
    const showPrimary =
      primary.newAtl ||
      primary.matchAtl ||
      primary.atl ||
      isPointsFreebie(d) ||
      primary.great ||
      primary.ptsDeal;
    if (showPrimary && primary.label && primary.cssClass) {
      badges.push(`<span class="deal-badge ${escapeHtml(primary.cssClass)}">${escapeHtml(primary.label)}</span>`);
    }
    if (d.is_category_best) {
      badges.push('<span class="deal-badge catbest">⭐ CAT BEST</span>');
    }
  }

  // Dual-scope metro Area ATL vs. Store ATL pill annotation
  const scopeBadge = _renderAtlScopeBadge(d);
  if (scopeBadge) badges.push(scopeBadge);

  // Extended store programs driven directly by exported badge_registry metadata
  if (meta && meta.is_extended && !(primary.isHike && rating === 'love')) {
    if (meta.web_label && meta.css_class) {
      badges.push(`<span class="deal-badge ${escapeHtml(meta.css_class)}">${escapeHtml(meta.web_label)}</span>`);
    }
  }

  return badges.join(' ');
}
