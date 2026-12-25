/**
 * Featured deal scoring, filtering, and sorting for grouped and flat views (zero DOM dependencies).
 */

import {
  badgeKey,
  getGroceryDepartment,
  isAtlBadge,
  isGreatBadge,
  isMatchAtl,
  isNewAtl,
  isPointsDeal,
  isPointsFreebie,
} from './formatters';

import { GENERATED_SCORING_CONFIG } from '../generated/contracts';
import type { BadgeRegistry, ItemRating, ScoringConfig } from '../types';

const DEFAULT_SCORING_CONFIG: ScoringConfig = GENERATED_SCORING_CONFIG;

function isPromoMatch(d) {
  if (typeof d.is_promo_offer === 'boolean') return d.is_promo_offer;
  return Boolean(d.promo_type && d.promo_type !== 'standard');
}

function isPointsMatch(d, badgeRegistry = {}) {
  if (typeof d.is_points_offer === 'boolean') return d.is_points_offer;
  const key = badgeKey(d);
  const meta = badgeRegistry && key && badgeRegistry[key];
  return Boolean(
    (meta && meta.is_points) ||
    (d.promo_type && d.promo_type.startsWith('points')) ||
    d.points_cost != null
  );
}

function computeFeaturedScore({
  isFree = false,
  newAtl = false,
  matchAtl = false,
  ptsDeal = false,
  catBest = false,
  great = false,
  hasPromo = false,
  isFrontPage = false,
  affinityType = null as ItemRating,
  hasGatedDealOnly = false,
  hasFreeGiveaway = false,
  scoringConfig = DEFAULT_SCORING_CONFIG,
}) {
  const qw = scoringConfig.quality_weights;
  const aw = scoringConfig.affinity_weights;
  let quality = scoringConfig.base_quality;
  if (isFree) {
    quality += qw.free;
  } else if (newAtl) {
    quality += qw.new_atl;
  } else if (matchAtl) {
    quality += qw.match_atl;
  } else if (ptsDeal) {
    quality += qw.points_deal;
  } else if (catBest) {
    quality += qw.cat_best;
  } else if (great) {
    quality += qw.great;
  } else if (hasPromo) {
    quality += qw.promo;
  }

  if (isFrontPage) quality += scoringConfig.front_page_bonus;

  let affinity = 0;
  if (affinityType === 'love') {
    affinity = aw.love;
  } else if (affinityType === 'deal_only') {
    affinity = hasGatedDealOnly ? aw.deal_only_gated : aw.deal_only_ungated;
  } else if (affinityType === 'giveaway') {
    affinity = hasFreeGiveaway ? aw.giveaway_free : aw.giveaway_paid;
  }

  return quality + affinity;
}

export function computeGroupFeaturedScore(g) {
  let affinityType: ItemRating = null;
  if (g.hasLoved) affinityType = 'love';
  else if (g.hasDealOnly) affinityType = 'deal_only';
  else if (g.hasGiveaway) affinityType = 'giveaway';

  return computeFeaturedScore({
    isFree: g.hasPointsFreebie || g.items.some(it => isPointsFreebie(it)) || (g.isMealDeal && g.items.some(it => it.price === 0)),
    newAtl: g.hasNewAtl,
    matchAtl: g.hasMatchAtl,
    ptsDeal: g.hasPointsDeal,
    catBest: g.hasCatBest,
    great: g.hasGreat,
    hasPromo: g.items.some(it => isPromoMatch(it)),
    isFrontPage: g.isFrontPage,
    affinityType,
    hasGatedDealOnly: g.hasGatedDealOnly,
    hasFreeGiveaway: g.hasFreeGiveaway,
  });
}

export function computeSingleDealFeaturedScore(d: any, getItemRating: (item: any) => ItemRating = () => null, scoringConfig: ScoringConfig = DEFAULT_SCORING_CONFIG) {
  const isFree = isPointsFreebie(d) || (d.price != null && d.price === 0);
  const newAtl = isNewAtl(d);
  const matchAtl = isMatchAtl(d);
  const ptsDeal = isPointsDeal(d);
  const catBest = !!d.is_category_best;
  const great = isGreatBadge(d.badge);
  const hasPromo = isPromoMatch(d);
  const rating = getItemRating(d);

  return computeFeaturedScore({
    isFree,
    newAtl,
    matchAtl,
    ptsDeal,
    catBest,
    great,
    hasPromo,
    isFrontPage: !!d.is_front_page,
    affinityType: rating,
    hasGatedDealOnly: isFree || newAtl || matchAtl || ptsDeal || catBest || great || hasPromo,
    hasFreeGiveaway: isFree || (d.price != null && d.price <= scoringConfig.free_giveaway_max_price),
    scoringConfig,
  });
}

type FilterContext = {
  getItemRating: (item: any) => ItemRating;
  badgeRegistry: BadgeRegistry;
};

function isDealGated(d: any): boolean {
  return Boolean(
    isAtlBadge(d.badge) ||
    isGreatBadge(d.badge) ||
    d.is_category_best ||
    isPointsFreebie(d) ||
    isPromoMatch(d)
  );
}

const FILTER_PREDICATES: Record<
  string,
  { group: (g: any, ctx: FilterContext) => boolean; deal: (d: any, ctx: FilterContext) => boolean }
> = {
  atl: {
    group: g => Boolean(g.hasAtl),
    deal: d => isAtlBadge(d.badge),
  },
  beat: {
    group: g => Boolean(g.hasGreat),
    deal: d => isGreatBadge(d.badge) || isAtlBadge(d.badge),
  },
  great: {
    group: g => Boolean(g.hasGreat),
    deal: d => isGreatBadge(d.badge) || isAtlBadge(d.badge),
  },
  cycle: {
    group: g => g.items.some(d => badgeKey(d) === 'CYCLE_REFRESH'),
    deal: d => badgeKey(d) === 'CYCLE_REFRESH',
  },
  firstseen: {
    group: g => g.items.some(d => badgeKey(d) === 'FIRST_SEEN'),
    deal: d => badgeKey(d) === 'FIRST_SEEN',
  },
  hike: {
    group: g => g.items.some(d => badgeKey(d) === 'PRICE_HIKE'),
    deal: d => badgeKey(d) === 'PRICE_HIKE',
  },
  front: {
    group: g => Boolean(g.isFrontPage),
    deal: d => Boolean(d.is_front_page),
  },
  catbest: {
    group: g => Boolean(g.hasCatBest),
    deal: d => Boolean(d.is_category_best),
  },
  bogo: {
    group: g => g.items.some(d => isPromoMatch(d)),
    deal: d => isPromoMatch(d),
  },
  points: {
    group: (g, ctx) => g.items.some(d => isPointsMatch(d, ctx.badgeRegistry)),
    deal: (d, ctx) => isPointsMatch(d, ctx.badgeRegistry),
  },
  favorites: {
    group: g => Boolean(g.hasLoved),
    deal: (d, ctx) => ctx.getItemRating(d) === 'love',
  },
  deal_picks: {
    group: g => Boolean(g.hasDealOnly && g.hasGatedDealOnly),
    deal: (d, ctx) => ctx.getItemRating(d) === 'deal_only' && isDealGated(d),
  },
  giveaways: {
    group: g => Boolean(g.hasGiveaway),
    deal: (d, ctx) => ctx.getItemRating(d) === 'giveaway',
  },
  hidden: {
    group: (g, ctx) => g.items.some(it => ctx.getItemRating(it) === 'hide'),
    deal: (d, ctx) => ctx.getItemRating(d) === 'hide',
  },
};

type SortEntry = {
  minUnitPrice: number | null;
  minPrice: number | null;
  maxPrice: number | null;
  page: number;
  label: string;
  featuredScore: number;
};

const SORT_COMPARATORS: Record<string, (a: SortEntry, b: SortEntry) => number> = {
  unit_price_asc: (a, b) => (a.minUnitPrice ?? 999999) - (b.minUnitPrice ?? 999999),
  price_asc: (a, b) => (a.minPrice ?? 999999) - (b.minPrice ?? 999999),
  price_desc: (a, b) => (b.maxPrice ?? -1) - (a.maxPrice ?? -1),
  page_asc: (a, b) => a.page - b.page,
  name_asc: (a, b) => a.label.localeCompare(b.label),
  featured: (a, b) => (a.featuredScore !== b.featuredScore ? b.featuredScore - a.featuredScore : a.page - b.page),
};

function sortBySpec<T>(items: T[], activeSort: string, toSortEntry: (item: T) => SortEntry): T[] {
  const comparator = SORT_COMPARATORS[activeSort] || SORT_COMPARATORS.featured;
  return items
    .map(item => ({ item, entry: toSortEntry(item) }))
    .sort((a, b) => comparator(a.entry, b.entry))
    .map(x => x.item);
}

export function filterAndSortGroups(
  groups: any[],
  {
    activeCategory = 'ALL',
    activeFilter = null,
    searchQuery = '',
    activeSort = 'featured',
    getItemRating = () => null,
    badgeRegistry = {},
  }: {
    activeCategory?: string;
    activeFilter?: string | null;
    searchQuery?: string;
    activeSort?: string;
    getItemRating?: (item: any) => ItemRating;
    badgeRegistry?: BadgeRegistry;
  } = {},
) {
  let filtered = [...groups];
  const ctx: FilterContext = { getItemRating, badgeRegistry };

  if (activeCategory !== 'ALL') {
    filtered = filtered.filter(g =>
      g.items.some(d => (d.department || getGroceryDepartment(d)) === activeCategory)
    );
  }

  const filterSpec = activeFilter ? FILTER_PREDICATES[activeFilter] : null;
  if (filterSpec) {
    filtered = filtered.filter(g => filterSpec.group(g, ctx));
  }

  if (activeFilter !== 'hidden' && !searchQuery.trim()) {
    filtered = filtered.filter(g => !g.allHidden);
  }

  if (searchQuery.trim()) {
    const tokens = searchQuery.toLowerCase().trim().split(/\s+/).filter(Boolean);
    filtered = filtered.filter(g => {
      const groupHeader = `${g.title || ''} ${g.promoDetail || ''} ${(g.brands || []).join(' ')} ${g.department || ''} ${g.category || ''}`.toLowerCase();
      if (tokens.every(t => groupHeader.includes(t))) return true;

      const anyItemMatches = g.items.some(d => {
        const itemBlob = `${d.name || ''} ${d.brand || ''} ${d.department || ''} ${d.category || ''} ${d.promo_detail || ''}`.toLowerCase();
        return tokens.every(t => itemBlob.includes(t));
      });
      if (anyItemMatches) return true;

      const groupTotalBlob = `${groupHeader} ${g.items.map(d => `${d.name || ''} ${d.brand || ''} ${d.department || ''} ${d.category || ''} ${d.promo_detail || ''}`).join(' ')}`.toLowerCase();
      return tokens.every(t => groupTotalBlob.includes(t));
    });
  }

  return sortBySpec(filtered, activeSort, g => ({
    minUnitPrice: g.minUnitPrice ?? null,
    minPrice: g.minPrice ?? null,
    maxPrice: g.maxPrice ?? null,
    page: g.page || 1,
    label: g.title || '',
    featuredScore: computeGroupFeaturedScore(g),
  }));
}

export function filterAndSortDealsFlat(
  allDeals: any[],
  {
    activeCategory = 'ALL',
    activeFilter = null,
    searchQuery = '',
    activeSort = 'featured',
    getItemRating = () => null,
    badgeRegistry = {},
  }: {
    activeCategory?: string;
    activeFilter?: string | null;
    searchQuery?: string;
    activeSort?: string;
    getItemRating?: (item: any) => ItemRating;
    badgeRegistry?: BadgeRegistry;
  } = {},
) {
  let filtered = [...allDeals];
  const ctx: FilterContext = { getItemRating, badgeRegistry };

  if (activeCategory !== 'ALL') {
    filtered = filtered.filter(d => (d.department || getGroceryDepartment(d)) === activeCategory);
  }

  const filterSpec = activeFilter ? FILTER_PREDICATES[activeFilter] : null;
  if (filterSpec) {
    filtered = filtered.filter(d => filterSpec.deal(d, ctx));
  }

  if (activeFilter !== 'hidden' && !searchQuery.trim()) {
    filtered = filtered.filter(d => getItemRating(d) !== 'hide');
  }

  if (searchQuery.trim()) {
    const tokens = searchQuery.toLowerCase().trim().split(/\s+/).filter(Boolean);
    filtered = filtered.filter(d => {
      const itemBlob = `${d.name || ''} ${d.brand || ''} ${d.department || ''} ${d.category || ''} ${d.promo_detail || ''}`.toLowerCase();
      return tokens.every(t => itemBlob.includes(t));
    });
  }

  return sortBySpec(filtered, activeSort, d => ({
    minUnitPrice: d.unit_price ?? null,
    minPrice: d.price ?? null,
    maxPrice: d.price ?? null,
    page: d.page || 1,
    label: d.name || '',
    featuredScore: computeSingleDealFeaturedScore(d, getItemRating),
  }));
}
