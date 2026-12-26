/**
 * Shared TypeScript contracts mirroring Python's exported `deals.json` schema.
 */

export type ItemRating = 'love' | 'deal_only' | 'giveaway' | 'hide' | null;

export interface BadgeMeta {
  priority: number;
  label: string;
  web_label: string;
  css_class: string;
  family: 'atl' | 'points' | 'great' | 'extended' | 'hike' | 'neutral' | string;
  tier: 'best' | 'great' | 'modest' | 'routine' | string;
  is_extended: boolean;
  is_points: boolean;
}

export type BadgeRegistry = Record<string, BadgeMeta>;

export interface FlyerMeta {
  flyer_id?: number;
  postal_code?: string;
  merchant?: string;
  name?: string;
  valid_from?: string;
  valid_to?: string;
  scraped_at?: string;
}

export interface StoreMeta {
  slug?: string;
  merchant?: string;
  zip?: string;
  metro_area?: string;
  banner_family?: string;
  fetcher_type?: string;
  [key: string]: unknown;
}

export interface StoreIndexEntry {
  slug: string;
  display_name: string;
  merchant: string;
  zip?: string | null;
  metro_area?: string | null;
  data_url: string;
  is_default?: boolean;
  total_deals: number;
  atl_count: number;
  area_atl_count?: number;
  valid_from?: string | null;
  valid_to?: string | null;
  updated_at?: string | null;
}

export interface StoresIndexPayload {
  schema_version: number;
  updated_at: string;
  default_store?: string | null;
  stores: StoreIndexEntry[];
}

export type NonNullItemRating = Exclude<ItemRating, null>;

export interface HistorySummaryPolicy {
  near_avg_multiplier: number;
  modest_above_min_pct: number;
  show_vs_low_pill_pct: number;
}

export interface RatingSpec {
  label: string;
  tag_label: string;
  badge_prefix: string;
  button_label: string;
  card_class: string;
  tag_class: string;
  badge_class: string;
  btn_class: string;
}

export type RatingSpecs = Record<NonNullItemRating, RatingSpec>;

export interface ScoringConfig {
  base_quality: number;
  free_giveaway_max_price: number;
  front_page_bonus: number;
  quality_weights: {
    free: number;
    new_atl: number;
    match_atl: number;
    points_deal: number;
    cat_best: number;
    great: number;
    promo: number;
  };
  affinity_weights: {
    love: number;
    deal_only_gated: number;
    deal_only_ungated: number;
    giveaway_free: number;
    giveaway_paid: number;
  };
}

export interface Deal {
  deal_id: number;
  product_id?: number | null;
  ad_id?: number | string | null;
  ad_title?: string | null;
  group_key?: string | null;
  group_title?: string | null;
  is_meal_deal?: boolean;
  is_meal_deal_anchor?: boolean;
  is_promo_offer?: boolean;
  is_points_offer?: boolean;
  name: string;
  brand?: string | null;
  category?: string | null;
  department?: string | null;
  price?: number | null;
  unit_price?: number | null;
  unit_type?: string | null;
  unit_size?: number | null;
  badge?: string | null;
  is_new_atl?: boolean;
  is_match_atl?: boolean;
  area_historical_min?: number | null;
  area_historical_avg?: number | null;
  area_best_merchant?: string | null;
  is_area_atl?: boolean;
  is_store_atl?: boolean;
  atl_scope?: 'area_and_store' | 'store_only' | 'area_only' | null;
  is_category_best?: boolean;
  is_front_page?: boolean;
  is_price_above_avg?: boolean;
  diff_pct_vs_avg?: number | null;
  historical_min?: number | null;
  historical_avg?: number | null;
  promo_type?: string | null;
  promo_detail?: string | null;
  points_cost?: number | null;
  points_saved_value?: number | null;
  points_rate_cents?: number | null;
  base_price?: number | null;
  page?: number | null;
  page_number?: number | null;
  image_url?: string | null;
  [key: string]: unknown;
}

export interface DealsExport {
  export_schema_version?: number;
  flyer?: FlyerMeta;
  store?: StoreMeta;
  scoring_config?: ScoringConfig;
  badge_registry?: BadgeRegistry;
  deals: Deal[];
}

export interface ShoppingListItem {
  id?: number;
  deal_id?: number;
  name: string;
  price?: number | null;
  unit_price?: number | null;
  unit_type?: string | null;
  page?: number;
  checked?: boolean;
}

export interface GroupedDeal {
  groupId: string;
  title: string;
  items: Deal[];
  isMulti: boolean;
  isMealDeal?: boolean;
  anchorItem?: Deal | null;
  brands: string[];
  department?: string;
  category?: string;
  page?: number;
  minPrice: number | null;
  maxPrice: number | null;
  minUnitPrice: number | null;
  maxUnitPrice: number | null;
  primaryUnitType: string | null;
  promoDetail: string;
  promoType: string;
  isFrontPage: boolean;
  hasNewAtl: boolean;
  hasMatchAtl: boolean;
  hasAtl: boolean;
  hasGreat: boolean;
  hasCatBest: boolean;
  hasPointsFreebie: boolean;
  hasPointsDeal: boolean;
  hasLoved: boolean;
  hasDealOnly: boolean;
  hasGatedDealOnly: boolean;
  hasGiveaway: boolean;
  hasFreeGiveaway?: boolean;
  allHidden: boolean;
  [key: string]: unknown;
}

export interface UniqueProduct {
  key: string;
  product_id?: number | null;
  name: string;
  brand: string;
  category: string;
  department: string;
  price?: number | null;
  unit_price?: number | null;
  unit_type?: string | null;
  deal_id: number;
  badge: string;
  is_front_page: boolean;
}
