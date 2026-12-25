/**
 * Pure formatting, escaping, date, department, and badge-predicate helpers
 * shared across deals_tracker/web ES modules (zero DOM dependencies).
 */

import {
  GENERATED_BADGE_REGISTRY,
  GENERATED_HISTORY_SUMMARY_POLICY,
  PROMO_TYPES,
} from '../generated/contracts';
import type { BadgeRegistry } from '../types';

export function getGroceryDepartment(deal) {
  if (!deal) return 'Other';
  if (deal.department) return deal.department;
  return (deal.category && deal.category !== 'Other') ? deal.category : 'Other';
}

export function parseDateSafely(str) {
  if (!str) return null;
  const clean = String(str).replace(/ZT.*$/, 'Z').split('T')[0];
  let d = new Date(clean + 'T12:00:00');
  if (isNaN(d.getTime())) {
    d = new Date(str);
  }
  return isNaN(d.getTime()) ? null : d;
}

export function badgeKey(d) {
  if (!d) return '';
  return String(typeof d === 'string' ? d : (d.badge || '')).toUpperCase();
}

export function isAtlBadge(badge, badgeRegistry: BadgeRegistry = GENERATED_BADGE_REGISTRY) {
  const meta = badgeRegistry[badgeKey(badge)];
  return Boolean(meta && meta.family === 'atl');
}

export function isNewAtl(d, badgeRegistry: BadgeRegistry = GENERATED_BADGE_REGISTRY) {
  if (!d) return false;
  if (typeof d === 'object' && d.is_new_atl !== undefined) return Boolean(d.is_new_atl);
  const meta = badgeRegistry[badgeKey(d)];
  return Boolean(meta && meta.family === 'atl' && meta.priority === GENERATED_BADGE_REGISTRY.NEW_ALL_TIME_LOW.priority);
}

export function isMatchAtl(d, badgeRegistry: BadgeRegistry = GENERATED_BADGE_REGISTRY) {
  if (!d) return false;
  if (typeof d === 'object' && d.is_match_atl !== undefined) return Boolean(d.is_match_atl);
  const meta = badgeRegistry[badgeKey(d)];
  return Boolean(meta && meta.family === 'atl' && meta.priority === GENERATED_BADGE_REGISTRY.MATCHES_ATL.priority);
}

export function isGreatBadge(badge, badgeRegistry: BadgeRegistry = GENERATED_BADGE_REGISTRY) {
  const meta = badgeRegistry[badgeKey(badge)];
  return Boolean(meta && meta.family === 'great');
}

export function isPointsFreebie(d, badgeRegistry: BadgeRegistry = GENERATED_BADGE_REGISTRY) {
  if (!d) return false;
  const meta = badgeRegistry[badgeKey(d)];
  return Boolean(meta && meta.is_points && meta.tier === 'best');
}

export function isPointsDeal(d, badgeRegistry: BadgeRegistry = GENERATED_BADGE_REGISTRY) {
  if (!d) return false;
  const meta = badgeRegistry[badgeKey(d)];
  return Boolean(meta && meta.is_points && meta.tier === 'great' && !meta.is_extended);
}

export function isPointsRedemption(d, badgeRegistry: BadgeRegistry = GENERATED_BADGE_REGISTRY) {
  if (!d) return false;
  const pType = typeof d === 'object' ? (d.promo_type || '') : '';
  const meta = badgeRegistry[badgeKey(d)];
  return Boolean((meta && meta.is_points && meta.tier === 'routine') || pType === PROMO_TYPES.POINTS_REDEMPTION);
}

export function getPointsExtrapolatedInfo(d) {
  if (!d || (!isPointsFreebie(d) && !isPointsDeal(d) && !isPointsRedemption(d))) return null;

  const pts = (typeof d.points_cost === 'number' && d.points_cost > 0) ? d.points_cost : null;
  let savedVal = (typeof d.points_saved_value === 'number' && d.points_saved_value > 0) ? d.points_saved_value : null;
  if (savedVal == null) {
    if (d.base_price && d.base_price > 0) {
      savedVal = d.base_price;
    } else if (d.price && d.price > 0) {
      savedVal = d.price;
    }
  }

  let rateCents: string | null = null;
  if (typeof d.points_rate_cents === 'number' && d.points_rate_cents > 0) {
    rateCents = d.points_rate_cents.toFixed(1);
  } else if (pts && savedVal && pts > 0) {
    rateCents = ((savedVal / pts) * 100).toFixed(1);
  }

  let yieldTag = '';
  const isFree = isPointsFreebie(d);
  if (pts && savedVal && rateCents) {
    yieldTag = isFree
      ? `🪙 ${pts} pts • Save $${savedVal.toFixed(2)} (${rateCents}¢/pt)`
      : `🪙 ${pts} pts • $${savedVal.toFixed(2)} val (${rateCents}¢/pt)`;
  } else if (pts && savedVal) {
    yieldTag = isFree
      ? `🪙 ${pts} pts • Save $${savedVal.toFixed(2)}`
      : `🪙 ${pts} pts • $${savedVal.toFixed(2)} val`;
  } else if (pts) {
    yieldTag = isFree ? `🪙 FREE with ${pts} pts` : `🪙 ${pts} pts`;
  }

  return { pts, savedVal, rateCents, yieldTag };
}

export function formatMoney(val) {
  if (val == null || isNaN(val)) return '—';
  return `$${Number(val).toFixed(2)}`;
}

export function formatUnitPrice(val, unitType) {
  if (val == null || isNaN(val)) return '';
  const unit = unitType ? `/${unitType}` : '/unit';
  return `$${Number(val).toFixed(2)}${unit}`;
}

export function escapeHtml(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

export function formatDealHistoryHtml(d) {
  if (!d || d.price == null) return '';
  const price = d.price;
  const min = d.historical_min;
  const avg = d.historical_avg;
  const isNew = isNewAtl(d);
  const isMatch = isMatchAtl(d);
  const isAtl = isNew || isMatch || isAtlBadge(d.badge) || (min != null && price <= min);

  if (isAtl && avg) {
    const savingsPct = Math.round(((avg - price) / avg) * 100);
    const savingsPill = savingsPct > 0 ? ` <span class="history-pill best">-${savingsPct}% vs avg</span>` : '';
    return `<div class="history-summary history-best">🔥 Best price recorded (Avg: <strong>${formatMoney(avg)}</strong>)${savingsPill}</div>`;
  }

  if (min && avg && min < price) {
    const pctAboveMin = Math.round(((price - min) / min) * 100);
    let warningCallout = '';
    let pillClass = 'caution';

    if (price >= avg * GENERATED_HISTORY_SUMMARY_POLICY.near_avg_multiplier) {
      pillClass = 'warning';
      warningCallout = `<div class="history-warning-callout">⚠️ Near/above typical sale avg (${formatMoney(avg)}) — wait for ATL if well-stocked</div>`;
    } else if (pctAboveMin >= GENERATED_HISTORY_SUMMARY_POLICY.modest_above_min_pct) {
      warningCallout = `<div class="history-warning-callout modest">⚠️ Modest discount: Past low was ${formatMoney(min)} (+${pctAboveMin}% above min)</div>`;
    }

    return `
        <div class="history-summary">
          Avg: <strong>${formatMoney(avg)}</strong> • Min: <strong>${formatMoney(min)}</strong>
          ${pctAboveMin >= GENERATED_HISTORY_SUMMARY_POLICY.show_vs_low_pill_pct ? `<span class="history-pill ${pillClass}">+${pctAboveMin}% vs low</span>` : ''}
        </div>
        ${warningCallout}
      `;
  }

  return '';
}
