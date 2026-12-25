/**
 * Deals feed controller: filtering, rendering, in-place rating updates, and
 * single 1-hop delegated click handling on `dealsFeedView`.
 */

import { GENERATED_RATING_SPECS } from '../generated/contracts';
import { renderBadgeHtml } from '../lib/badges';
import { getGroceryDepartment } from '../lib/formatters';
import { buildAllGroups } from '../lib/grouping';
import { getProductKey } from '../lib/preferences';
import { createDealRenderer } from '../lib/renderer';
import { filterAndSortDealsFlat, filterAndSortGroups } from '../lib/scoring';
import {
  getItemRating,
  persistItemRatings,
  persistShoppingList,
  toShoppingListItem,
  type AppState,
} from '../state/app_state';
import type { Deal, GroupedDeal, ItemRating, NonNullItemRating } from '../types';

export interface FeedControllerElements {
  dealsFeedView: HTMLElement | null;
  dealsGrid: HTMLElement | null;
  dealsTableContainer: HTMLElement | null;
  dealsTableBody: HTMLElement | null;
  emptyState: HTMLElement | null;
  resultsCountText: HTMLElement | null;
  resetFiltersBtn: HTMLElement | null;
  categoryPillsContainer: HTMLElement | null;
  searchInput: HTMLInputElement | null;
  searchClearBtn: HTMLElement | null;
  filterChips: NodeListOf<Element>;
  expandCollapseAllBtn: HTMLElement | null;
  expandCollapseIcon: HTMLElement | null;
  expandCollapseText: HTMLElement | null;
}

export interface FeedController {
  buildCategoryPills: () => void;
  renderDeals: () => void;
  resetAllFilters: () => void;
  setItemRatingByDealId: (dealId: number, rating: NonNullItemRating, source?: string) => void;
  flushPendingFeedRefresh: () => void;
  toggleExpandCollapseAll: () => void;
  bindEvents: () => void;
}

const RATING_KEYS: readonly NonNullItemRating[] = ['love', 'deal_only', 'giveaway', 'hide'];

export function createFeedController(
  state: AppState,
  elements: FeedControllerElements,
  deps: {
    showToast: (msg: string) => void;
    updateShoppingListUI: () => void;
    updateRatingBadgesCount: () => void;
    renderCategorizeView: () => void;
  },
): FeedController {
  const dealRenderer = createDealRenderer({
    getBadgeHtml: (d: Deal) =>
      renderBadgeHtml(d, {
        badgeRegistry: state.badgeRegistry,
        getItemRating: (item) => getItemRating(state, item),
      }),
    getItemRating: (item: Deal) => getItemRating(state, item),
    getProductKey,
    getShoppingList: () => state.shoppingList,
    getExpandedGroupIds: () => state.expandedGroupIds,
    getSingleRateExpandedDealIds: () => state.singleRateExpandedDealIds,
    getDealsTableBody: () => elements.dealsTableBody,
    getDealsGrid: () => elements.dealsGrid,
  });

  function getAllGroups(): GroupedDeal[] {
    return buildAllGroups(state.allDeals, (item) => getItemRating(state, item)) as GroupedDeal[];
  }

  function getFilteredGroups(): GroupedDeal[] {
    return filterAndSortGroups(getAllGroups(), {
      activeCategory: state.activeCategory,
      activeFilter: state.activeFilter,
      searchQuery: state.searchQuery,
      activeSort: state.activeSort,
      getItemRating: (item) => getItemRating(state, item),
      badgeRegistry: state.badgeRegistry,
    }) as GroupedDeal[];
  }

  function getFilteredDealsFlat(): Deal[] {
    return filterAndSortDealsFlat(state.allDeals, {
      activeCategory: state.activeCategory,
      activeFilter: state.activeFilter,
      searchQuery: state.searchQuery,
      activeSort: state.activeSort,
      getItemRating: (item) => getItemRating(state, item),
      badgeRegistry: state.badgeRegistry,
    }) as Deal[];
  }

  function updateExpandAllButtonState(): void {
    const btn = elements.expandCollapseAllBtn;
    if (!btn) return;
    if (!state.groupByAd) {
      btn.style.display = 'none';
      return;
    }
    btn.style.display = 'inline-flex';
    const multiGroups = getFilteredGroups().filter(g => g.isMulti);
    const allExpanded = multiGroups.length > 0 && multiGroups.every(g => state.expandedGroupIds.has(g.groupId));
    if (elements.expandCollapseIcon) elements.expandCollapseIcon.textContent = allExpanded ? '▲' : '▼';
    if (elements.expandCollapseText) elements.expandCollapseText.textContent = allExpanded ? 'Collapse All' : 'Expand All';
  }

  function toggleExpandCollapseAll(): void {
    const multiGroups = getFilteredGroups().filter(g => g.isMulti);
    const allExpanded = multiGroups.length > 0 && multiGroups.every(g => state.expandedGroupIds.has(g.groupId));
    for (const g of multiGroups) {
      if (allExpanded) state.expandedGroupIds.delete(g.groupId);
      else state.expandedGroupIds.add(g.groupId);
    }
    renderDeals();
  }

  function toggleDisplayForEmpty(isEmpty: boolean): void {
    if (isEmpty) {
      if (elements.dealsGrid) elements.dealsGrid.style.display = 'none';
      if (elements.dealsTableContainer) elements.dealsTableContainer.style.display = 'none';
      if (elements.emptyState) elements.emptyState.style.display = 'block';
    } else if (elements.emptyState) {
      elements.emptyState.style.display = 'none';
    }
  }

  function renderDeals(): void {
    const hasFilters = state.activeCategory !== 'ALL' || state.activeFilter !== null || state.searchQuery.trim() !== '';
    if (elements.resetFiltersBtn) elements.resetFiltersBtn.style.display = hasFilters ? 'inline' : 'none';

    if (state.groupByAd) {
      const groups = getFilteredGroups();
      const totalItems = groups.reduce((acc, g) => acc + g.items.length, 0);
      if (elements.resultsCountText) {
        elements.resultsCountText.textContent = `Showing ${groups.length} ${groups.length === 1 ? 'circular ad' : 'circular ads'} (${totalItems} ${totalItems === 1 ? 'item' : 'items'})`;
      }
      if (groups.length === 0) {
        toggleDisplayForEmpty(true);
        return;
      }
      toggleDisplayForEmpty(false);
      if (state.viewMode === 'grid') {
        if (elements.dealsGrid) {
          elements.dealsGrid.style.display = 'grid';
          elements.dealsGrid.innerHTML = groups
            .map(g => (g.isMulti ? dealRenderer.renderMultiItemGroupCard(g) : dealRenderer.renderSingleItemCard(g.items[0])))
            .join('');
        }
        if (elements.dealsTableContainer) elements.dealsTableContainer.style.display = 'none';
      } else {
        if (elements.dealsGrid) elements.dealsGrid.style.display = 'none';
        if (elements.dealsTableContainer) elements.dealsTableContainer.style.display = 'block';
        dealRenderer.renderGroupedTableView(groups);
      }
    } else {
      const deals = getFilteredDealsFlat();
      if (elements.resultsCountText) {
        elements.resultsCountText.textContent = `Showing ${deals.length} ${deals.length === 1 ? 'deal' : 'deals'}`;
      }
      if (deals.length === 0) {
        toggleDisplayForEmpty(true);
        return;
      }
      toggleDisplayForEmpty(false);
      if (state.viewMode === 'grid') {
        if (elements.dealsGrid) elements.dealsGrid.style.display = 'grid';
        if (elements.dealsTableContainer) elements.dealsTableContainer.style.display = 'none';
        dealRenderer.renderFlatGridView(deals);
      } else {
        if (elements.dealsGrid) elements.dealsGrid.style.display = 'none';
        if (elements.dealsTableContainer) elements.dealsTableContainer.style.display = 'block';
        dealRenderer.renderFlatTableView(deals);
      }
    }
    updateExpandAllButtonState();
  }

  function setCategory(cat: string): void {
    state.activeCategory = cat;
    document.querySelectorAll<HTMLElement>('.cat-pill').forEach(btn => {
      btn.classList.toggle('active', btn.dataset.category === cat);
    });
    renderDeals();
  }

  function buildCategoryPills(): void {
    const container = elements.categoryPillsContainer;
    if (!container) return;
    const counts: Record<string, number> = {};
    for (const d of state.allDeals) {
      const dept = d.department || getGroceryDepartment(d);
      counts[dept] = (counts[dept] || 0) + 1;
    }
    const sorted = Object.keys(counts).sort((a, b) => {
      if (a === 'Other') return 1;
      if (b === 'Other') return -1;
      return counts[b] - counts[a];
    });
    container.innerHTML = '';

    const addPill = (cat: string, label: string) => {
      const btn = document.createElement('button');
      btn.className = `cat-pill ${state.activeCategory === cat ? 'active' : ''}`;
      btn.dataset.category = cat;
      btn.textContent = label;
      btn.addEventListener('click', () => setCategory(cat));
      container.appendChild(btn);
    };
    addPill('ALL', `All Categories (${state.allDeals.length})`);
    for (const cat of sorted) addPill(cat, `${cat} (${counts[cat]})`);
  }

  function resetAllFilters(): void {
    state.activeCategory = 'ALL';
    state.activeFilter = null;
    state.searchQuery = '';
    if (elements.searchInput) elements.searchInput.value = '';
    if (elements.searchClearBtn) elements.searchClearBtn.style.display = 'none';
    document.querySelectorAll<HTMLElement>('.cat-pill').forEach(btn => {
      btn.classList.toggle('active', btn.dataset.category === 'ALL');
    });
    elements.filterChips.forEach(chip => chip.classList.remove('active'));
    renderDeals();
  }

  function updateRatingButtonStates(container: Element, rating: ItemRating): void {
    for (const key of RATING_KEYS) {
      const btn = container.querySelector(`.btn-rate-icon[data-rate="${key}"]`);
      const cls = key === 'deal_only' ? 'active-deal-only' : `active-${key}`;
      btn?.classList.toggle(cls, rating === key);
    }
  }

  function updateInPlaceFeedRow(productKey: string, rating: ItemRating): void {
    const spec = rating ? GENERATED_RATING_SPECS[rating] : null;
    document.querySelectorAll(`.group-item-row[data-product-key="${productKey}"]`).forEach(row => {
      updateRatingButtonStates(row, rating);
      const subDiv = row.querySelector('.group-item-sub');
      if (!subDiv) return;
      subDiv.querySelector('.item-rating-tag')?.remove();
      if (spec) {
        const tag = document.createElement('span');
        tag.className = `item-rating-tag ${spec.tag_class}`;
        tag.textContent = spec.tag_label;
        subDiv.appendChild(tag);
      }
    });
    document.querySelectorAll(`.deal-card[data-product-key="${productKey}"]`).forEach(card => {
      const toggleBtn = card.querySelector('.btn-rate-toggle');
      if (toggleBtn) {
        const activeClass = spec ? `active-${rating === 'love' ? 'loved' : rating === 'hide' ? 'hidden' : rating}` : '';
        toggleBtn.className = `btn-rate-toggle ${activeClass}`.trim();
        toggleBtn.textContent = spec ? spec.tag_label : '⭐ Rate';
      }
      updateRatingButtonStates(card, rating);
    });
  }

  function flushPendingFeedRefresh(): void {
    if (!state.pendingFeedRefresh) return;
    state.pendingFeedRefresh = false;
    renderDeals();
  }

  function setItemRatingByDealId(dealId: number, rating: NonNullItemRating, source = 'feed'): void {
    const deal = state.allDeals.find(d => d.deal_id === dealId);
    if (!deal) return;
    const key = getProductKey(deal);
    if (!key) return;
    const isClearing = state.itemRatings[key] === rating;
    if (isClearing) {
      delete state.itemRatings[key];
      deps.showToast(`Reset rating for ${deal.name.split(' - ')[0]}`);
    } else {
      state.itemRatings[key] = rating;
      deps.showToast(`Marked ${deal.name.split(' - ')[0]} as ${GENERATED_RATING_SPECS[rating].tag_label}`);
    }
    persistItemRatings(state);
    deps.updateRatingBadgesCount();

    if (source === 'categorize') {
      deps.renderCategorizeView();
      state.pendingFeedRefresh = true;
    } else {
      updateInPlaceFeedRow(key, isClearing ? null : rating);
      state.pendingFeedRefresh = true;
    }
  }

  function toggleGroupExpand(groupId: string): void {
    if (state.expandedGroupIds.has(groupId)) {
      state.expandedGroupIds.delete(groupId);
      state.pendingFeedRefresh = false;
    } else {
      state.expandedGroupIds.add(groupId);
    }
    renderDeals();
  }

  function toggleSingleRate(dealId: number): void {
    if (state.singleRateExpandedDealIds.has(dealId)) {
      state.singleRateExpandedDealIds.delete(dealId);
      state.pendingFeedRefresh = false;
    } else {
      state.singleRateExpandedDealIds.add(dealId);
    }
    renderDeals();
  }

  function toggleGroupAll(groupId: string): void {
    const group = getAllGroups().find(g => g.groupId === groupId);
    if (!group) return;
    const allInList = group.items.every(it => state.shoppingList.some(s => s.id === it.deal_id));
    if (allInList) {
      for (const it of group.items) {
        const idx = state.shoppingList.findIndex(s => s.id === it.deal_id);
        if (idx >= 0) state.shoppingList.splice(idx, 1);
      }
      deps.showToast(`Removed all ${group.items.length} items from shopping list`);
    } else {
      let addedCount = 0;
      for (const it of group.items) {
        if (!state.shoppingList.some(s => s.id === it.deal_id)) {
          state.shoppingList.push(toShoppingListItem(it));
          addedCount++;
        }
      }
      deps.showToast(`Added ${addedCount} varieties to shopping list!`);
    }
    persistShoppingList(state);
    deps.updateShoppingListUI();
    renderDeals();
  }

  function toggleShoppingItem(dealId: number): void {
    const deal = state.allDeals.find(d => d.deal_id === dealId);
    if (!deal) return;
    const idx = state.shoppingList.findIndex(item => item.id === dealId);
    if (idx >= 0) {
      state.shoppingList.splice(idx, 1);
      deps.showToast(`Removed "${deal.name}" from shopping list`);
    } else {
      state.shoppingList.push(toShoppingListItem(deal));
      deps.showToast(`Added "${deal.name}" to shopping list!`);
    }
    persistShoppingList(state);
    deps.updateShoppingListUI();
    renderDeals();
  }

  function handleFeedClick(event: Event): void {
    const target = event.target as HTMLElement | null;
    if (!target) return;

    const rateBtn = target.closest<HTMLElement>('[data-rate-deal-id][data-rate-value]');
    if (rateBtn) {
      setItemRatingByDealId(
        Number(rateBtn.dataset.rateDealId),
        rateBtn.dataset.rateValue as NonNullItemRating,
        rateBtn.dataset.rateSource || 'feed',
      );
      return;
    }
    const groupExpandBtn = target.closest<HTMLElement>('[data-toggle-group]');
    if (groupExpandBtn?.dataset.toggleGroup) {
      toggleGroupExpand(groupExpandBtn.dataset.toggleGroup);
      return;
    }
    const groupAllBtn = target.closest<HTMLElement>('[data-toggle-group-all]');
    if (groupAllBtn?.dataset.toggleGroupAll) {
      toggleGroupAll(groupAllBtn.dataset.toggleGroupAll);
      return;
    }
    const singleRateBtn = target.closest<HTMLElement>('[data-toggle-single-rate]');
    if (singleRateBtn?.dataset.toggleSingleRate) {
      toggleSingleRate(Number(singleRateBtn.dataset.toggleSingleRate));
      return;
    }
    const listBtn = target.closest<HTMLElement>('[data-toggle-shopping-item]');
    if (listBtn?.dataset.toggleShoppingItem) {
      toggleShoppingItem(Number(listBtn.dataset.toggleShoppingItem));
    }
  }

  function bindEvents(): void {
    elements.dealsFeedView?.addEventListener('click', handleFeedClick);
    document.addEventListener('click', (e) => {
      if (!state.pendingFeedRefresh) return;
      const target = e.target as HTMLElement | null;
      if (!target) return;
      if (target.closest('.group-expanded-container, .single-card-rating-drawer, .item-rating-group, .btn-rate-toggle, .btn-expand-group')) {
        return;
      }
      flushPendingFeedRefresh();
    });
  }

  return {
    buildCategoryPills,
    renderDeals,
    resetAllFilters,
    setItemRatingByDealId,
    flushPendingFeedRefresh,
    toggleExpandCollapseAll,
    bindEvents,
  };
}
