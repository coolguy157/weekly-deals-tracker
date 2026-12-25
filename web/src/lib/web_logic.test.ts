import { describe, expect, it } from 'vitest';
import { renderBadgeHtml } from './badges';
import {
  formatMoney,
  formatUnitPrice,
  isAtlBadge,
  isGreatBadge,
  isPointsDeal,
  isPointsFreebie,
} from './formatters';
import { buildGroupObject, getGroupKey, synthesizeGroupTitle } from './grouping';
import { computeSingleDealFeaturedScore, filterAndSortGroups } from './scoring';
import type { BadgeRegistry, Deal } from '../types';

const SAMPLE_REGISTRY: BadgeRegistry = {
  POINTS_FREEBIE: {
    priority: 0,
    label: '[FREEBIE]',
    web_label: '🪙 FREE W/ POINTS',
    css_class: 'points-freebie',
    family: 'points',
    tier: 'best',
    is_extended: false,
    is_points: true,
  },
  NEW_ALL_TIME_LOW: {
    priority: 1,
    label: '[NEW ATL]',
    web_label: '🔥 NEW ALL-TIME LOW',
    css_class: 'atl new-atl',
    family: 'atl',
    tier: 'best',
    is_extended: false,
    is_points: false,
  },
  BEAT_AVERAGE: {
    priority: 6,
    label: '[^ BEAT AVERAGE]',
    web_label: '✨ GREAT DEAL',
    css_class: 'great',
    family: 'great',
    tier: 'great',
    is_extended: false,
    is_points: false,
  },
};

describe('formatters', () => {
  it('formats currency and unit prices safely', () => {
    expect(formatMoney(3.5)).toBe('$3.50');
    expect(formatMoney(null)).toBe('—');
    expect(formatUnitPrice(0.25, 'oz')).toBe('$0.25/oz');
    expect(formatUnitPrice(null, 'oz')).toBe('');
  });

  it('classifies canonical badge keys accurately', () => {
    expect(isAtlBadge('NEW_ALL_TIME_LOW')).toBe(true);
    expect(isAtlBadge('BEAT_AVERAGE')).toBe(false);
    expect(isGreatBadge('BEAT_AVERAGE')).toBe(true);
    expect(isGreatBadge('BEAT_AVG_NON_CANONICAL')).toBe(false);
    expect(isPointsFreebie({ badge: 'POINTS_FREEBIE' })).toBe(true);
    expect(isPointsDeal({ badge: 'POINTS_DEAL' })).toBe(true);
  });
});

describe('grouping', () => {
  it('prefers exported group_key and group_title', () => {
    const deal: Deal = {
      deal_id: 1,
      ad_id: 99,
      group_key: 'custom_group_1',
      group_title: 'Canonical Exported Title',
      name: 'Item A',
      price: 2.99,
      badge: 'BEAT_AVERAGE',
    };
    expect(getGroupKey(deal)).toBe('custom_group_1');
    expect(synthesizeGroupTitle([deal])).toBe('Canonical Exported Title');

    const grp = buildGroupObject('custom_group_1', [deal]);
    expect(grp.hasGreat).toBe(true);
    expect(grp.hasAtl).toBe(false);
  });
});

describe('badges & scoring', () => {
  it('renders badge HTML from exported badge_registry metadata', () => {
    const html = renderBadgeHtml(
      { deal_id: 1, name: 'Bacon', badge: 'NEW_ALL_TIME_LOW', is_new_atl: true },
      { badgeRegistry: SAMPLE_REGISTRY },
    );
    expect(html).toContain('🔥 NEW ALL-TIME LOW');
    expect(html).toContain('atl new-atl');
  });

  it('ranks points freebies above new ATL and filters groups cleanly', () => {
    const freeScore = computeSingleDealFeaturedScore({ deal_id: 1, name: 'Free Item', badge: 'POINTS_FREEBIE' });
    const atlScore = computeSingleDealFeaturedScore({ deal_id: 2, name: 'ATL Item', badge: 'NEW_ALL_TIME_LOW', is_new_atl: true });
    expect(freeScore).toBeGreaterThan(atlScore);

    const g1 = buildGroupObject('g1', [{ deal_id: 1, name: 'Bacon', department: 'Meat', price: 4.99, badge: 'NEW_ALL_TIME_LOW' }]);
    const g2 = buildGroupObject('g2', [{ deal_id: 2, name: 'Milk', department: 'Dairy', price: 3.49, badge: 'BEAT_AVERAGE' }]);
    const onlyMeat = filterAndSortGroups([g1, g2], { activeCategory: 'Meat' });
    expect(onlyMeat).toHaveLength(1);
    expect(onlyMeat[0].groupId).toBe('g1');
  });
});
