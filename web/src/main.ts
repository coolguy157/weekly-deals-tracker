/**
 * Giant Weekly Deals Tracker — application bootstrap and explicit controller wiring.
 */

import { fetchDealsPayload } from './lib/deals_api';
import { getGroceryDepartment, isAtlBadge, parseDateSafely } from './lib/formatters';
import {
  createInitialAppState,
  createToastNotifier,
  hydrateItemRatings,
  hydrateShoppingList,
} from './state/app_state';
import { createCategorizeController } from './views/categorize_controller';
import { createDrawerController } from './views/drawer_controller';
import { createFeedController } from './views/feed_controller';

function bootstrap(): void {
  const state = createInitialAppState();

  const loadingState = document.getElementById('loading-state');
  const circularValidity = document.getElementById('circular-validity');
  const searchInput = document.getElementById('search-input') as HTMLInputElement | null;
  const searchClearBtn = document.getElementById('search-clear-btn');
  const sortSelect = document.getElementById('sort-select') as HTMLSelectElement | null;
  const filterChips = document.querySelectorAll('.filter-chip');
  const toggleGroupingBtn = document.getElementById('toggle-grouping-btn');
  const expandCollapseAllBtn = document.getElementById('expand-collapse-all-btn');
  const viewGridBtn = document.getElementById('view-grid-btn');
  const viewTableBtn = document.getElementById('view-table-btn');
  const resetFiltersBtn = document.getElementById('reset-filters-btn');
  const emptyResetBtn = document.getElementById('empty-reset-btn');
  const statTotalCount = document.getElementById('stat-total-count');
  const statAtlCount = document.getElementById('stat-atl-count');
  const statFrontpageCount = document.getElementById('stat-frontpage-count');
  const statCatbestCount = document.getElementById('stat-catbest-count');

  const showToast = createToastNotifier(document.getElementById('toast'));

  let renderFeed = () => {};
  let updateRatingBadgesCount = () => {};
  let renderCategorizeView = () => {};
  let updateShoppingListUI = () => {};

  const drawer = createDrawerController(
    state,
    {
      shoppingListTrigger: document.getElementById('shopping-list-trigger'),
      closeDrawerBtn: document.getElementById('close-drawer-btn'),
      drawerBackdrop: document.getElementById('shopping-list-backdrop'),
      shoppingDrawer: document.getElementById('shopping-list-drawer'),
      shoppingListItems: document.getElementById('shopping-list-items'),
      emptyListView: document.getElementById('empty-list-view'),
      listCountBadge: document.getElementById('list-count-badge'),
      drawerItemCount: document.getElementById('drawer-item-count'),
      drawerTotalPrice: document.getElementById('drawer-total-price'),
      copyListBtn: document.getElementById('copy-list-btn'),
      clearListBtn: document.getElementById('clear-list-btn'),
    },
    { showToast, renderFeed: () => renderFeed() },
  );
  updateShoppingListUI = drawer.updateUI;

  const feed = createFeedController(
    state,
    {
      dealsFeedView: document.getElementById('deals-feed-view'),
      dealsGrid: document.getElementById('deals-grid'),
      dealsTableContainer: document.getElementById('deals-table-container'),
      dealsTableBody: document.getElementById('deals-table-body'),
      emptyState: document.getElementById('empty-state'),
      resultsCountText: document.getElementById('results-count-text'),
      resetFiltersBtn,
      categoryPillsContainer: document.getElementById('category-pills'),
      searchInput,
      searchClearBtn,
      filterChips,
      expandCollapseAllBtn,
      expandCollapseIcon: document.getElementById('expand-collapse-icon'),
      expandCollapseText: document.getElementById('expand-collapse-text'),
    },
    {
      showToast,
      updateShoppingListUI: () => updateShoppingListUI(),
      updateRatingBadgesCount: () => updateRatingBadgesCount(),
      renderCategorizeView: () => renderCategorizeView(),
    },
  );
  renderFeed = feed.renderDeals;

  const categorize = createCategorizeController(
    state,
    {
      navTabDeals: document.getElementById('nav-tab-deals'),
      navTabCategorize: document.getElementById('nav-tab-categorize'),
      navRatedBadge: document.getElementById('nav-rated-badge'),
      dealsFeedView: document.getElementById('deals-feed-view'),
      categorizeView: document.getElementById('categorize-view'),
      prefStatLoved: document.getElementById('pref-stat-loved'),
      prefStatGiveaway: document.getElementById('pref-stat-giveaway'),
      prefStatHidden: document.getElementById('pref-stat-hidden'),
      prefStatUnrated: document.getElementById('pref-stat-unrated'),
      catSearchInput: document.getElementById('categorize-search-input') as HTMLInputElement | null,
      catSearchClear: document.getElementById('categorize-search-clear'),
      catSortSelect: document.getElementById('categorize-sort-select') as HTMLSelectElement | null,
      catCategoryPills: document.getElementById('categorize-category-pills'),
      catItemsList: document.getElementById('categorize-items-list'),
      catCountText: document.getElementById('categorize-count-text'),
      catEmptyState: document.getElementById('categorize-empty-state'),
      catClearAllBtn: document.getElementById('categorize-clear-all-btn'),
    },
    {
      showToast,
      onRateDeal: feed.setItemRatingByDealId,
      flushPendingFeedRefresh: feed.flushPendingFeedRefresh,
    },
  );
  updateRatingBadgesCount = categorize.updateRatingBadgesCount;
  renderCategorizeView = categorize.renderView;

  function renderValidityBanner(): void {
    if (!circularValidity) return;
    if (state.flyerMeta?.valid_from && state.flyerMeta?.valid_to) {
      const fromObj = parseDateSafely(state.flyerMeta.valid_from);
      const toObj = parseDateSafely(state.flyerMeta.valid_to);
      if (fromObj && toObj) {
        const fromDate = fromObj.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
        const toDate = toObj.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
        circularValidity.textContent = `${fromDate} – ${toDate}`;
        return;
      }
    }
    circularValidity.textContent = 'Active Weekly Circular';
  }

  function renderStatsBanner(): void {
    if (statTotalCount) statTotalCount.textContent = String(state.allDeals.length);
    if (statAtlCount) statAtlCount.textContent = String(state.allDeals.filter(d => isAtlBadge(d.badge)).length);
    if (statFrontpageCount) statFrontpageCount.textContent = String(state.allDeals.filter(d => d.is_front_page).length);
    if (statCatbestCount) statCatbestCount.textContent = String(state.allDeals.filter(d => d.is_category_best).length);
  }

  function toggleStatFilter(filterName: string): void {
    state.activeFilter = state.activeFilter === filterName ? null : filterName;
    filterChips.forEach(c => {
      c.classList.toggle('active', (c as HTMLElement).dataset.filter === filterName && state.activeFilter === filterName);
    });
    feed.renderDeals();
  }

  function bindGlobalControls(): void {
    searchInput?.addEventListener('input', (e) => {
      state.searchQuery = (e.target as HTMLInputElement).value;
      if (searchClearBtn) searchClearBtn.style.display = state.searchQuery ? 'flex' : 'none';
      feed.renderDeals();
    });
    searchClearBtn?.addEventListener('click', () => {
      state.searchQuery = '';
      if (searchInput) {
        searchInput.value = '';
        searchInput.focus();
      }
      if (searchClearBtn) searchClearBtn.style.display = 'none';
      feed.renderDeals();
    });
    sortSelect?.addEventListener('change', (e) => {
      state.activeSort = (e.target as HTMLSelectElement).value;
      feed.renderDeals();
    });
    filterChips.forEach(chip => {
      chip.addEventListener('click', () => {
        const filterType = (chip as HTMLElement).dataset.filter || null;
        if (state.activeFilter === filterType) {
          state.activeFilter = null;
          chip.classList.remove('active');
        } else {
          filterChips.forEach(c => c.classList.remove('active'));
          state.activeFilter = filterType;
          chip.classList.add('active');
        }
        feed.renderDeals();
      });
    });
    toggleGroupingBtn?.addEventListener('click', () => {
      state.groupByAd = !state.groupByAd;
      toggleGroupingBtn.classList.toggle('active', state.groupByAd);
      feed.renderDeals();
      showToast(state.groupByAd ? 'Grouping by circular ad' : 'Showing all individual items');
    });
    expandCollapseAllBtn?.addEventListener('click', feed.toggleExpandCollapseAll);

    document.getElementById('stat-all-deals')?.addEventListener('click', feed.resetAllFilters);
    document.getElementById('stat-atl-filter')?.addEventListener('click', () => toggleStatFilter('atl'));
    document.getElementById('stat-frontpage-filter')?.addEventListener('click', () => toggleStatFilter('front'));
    document.getElementById('stat-catbest-filter')?.addEventListener('click', () => toggleStatFilter('catbest'));

    viewGridBtn?.addEventListener('click', () => {
      state.viewMode = 'grid';
      viewGridBtn.classList.add('active');
      viewTableBtn?.classList.remove('active');
      feed.renderDeals();
    });
    viewTableBtn?.addEventListener('click', () => {
      state.viewMode = 'table';
      viewTableBtn.classList.add('active');
      viewGridBtn?.classList.remove('active');
      feed.renderDeals();
    });

    resetFiltersBtn?.addEventListener('click', feed.resetAllFilters);
    emptyResetBtn?.addEventListener('click', feed.resetAllFilters);

    document.addEventListener('keydown', (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        searchInput?.focus();
      }
      if (e.key === 'Escape' && drawer.isOpen()) {
        drawer.close();
      }
    });
  }

  async function init(): Promise<void> {
    hydrateShoppingList(state);
    drawer.updateUI();
    feed.bindEvents();
    drawer.bindEvents();
    categorize.bindEvents();
    bindGlobalControls();

    try {
      const payload = await fetchDealsPayload('deals.json');
      state.allDeals = payload.deals;
      state.flyerMeta = payload.flyerMeta;
      state.storeMeta = payload.storeMeta;
      state.badgeRegistry = payload.badgeRegistry;

      if (loadingState) loadingState.style.display = 'none';
      for (const d of state.allDeals) d.department = getGroceryDepartment(d);
      hydrateShoppingList(state);
      drawer.updateUI();
      hydrateItemRatings(state);
      renderValidityBanner();
      renderStatsBanner();
      feed.buildCategoryPills();
      categorize.updateRatingBadgesCount();
      feed.renderDeals();
    } catch (err) {
      console.warn('Failed to load deals.json, attempting fallback', err);
      if (loadingState) {
        loadingState.innerHTML = `
          <div class="empty-icon">⚠️</div>
          <h3>Waiting for Circular Sync</h3>
          <p>No active deals.json file found yet. Run the weekly sync action or CLI to generate deals.</p>
        `;
      }
    }
  }

  void init();
}

bootstrap();
