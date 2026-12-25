/**
 * Categorization workspace & tab controller with 1-hop delegated click events.
 */

import { buildCategorizeCategoryPillsUI, renderCategorizeItemsHTML } from '../lib/categorize';
import {
  getItemRating,
  getUniqueProducts,
  persistItemRatings,
  type AppState,
} from '../state/app_state';
import type { NonNullItemRating } from '../types';

export interface CategorizeControllerElements {
  navTabDeals: HTMLElement | null;
  navTabCategorize: HTMLElement | null;
  navRatedBadge: HTMLElement | null;
  dealsFeedView: HTMLElement | null;
  categorizeView: HTMLElement | null;
  prefStatLoved: HTMLElement | null;
  prefStatGiveaway: HTMLElement | null;
  prefStatHidden: HTMLElement | null;
  prefStatUnrated: HTMLElement | null;
  catSearchInput: HTMLInputElement | null;
  catSearchClear: HTMLElement | null;
  catSortSelect: HTMLSelectElement | null;
  catCategoryPills: HTMLElement | null;
  catItemsList: HTMLElement | null;
  catCountText: HTMLElement | null;
  catEmptyState: HTMLElement | null;
  catClearAllBtn: HTMLElement | null;
}

export interface CategorizeController {
  updateRatingBadgesCount: () => void;
  buildCategoryPills: () => void;
  renderView: () => void;
  switchTab: (targetTab: 'deals' | 'categorize') => void;
  bindEvents: () => void;
}

function setCountSpan(el: HTMLElement | null, value: number): void {
  const span = el?.querySelector('span');
  if (span) span.textContent = String(value);
}

export function createCategorizeController(
  state: AppState,
  elements: CategorizeControllerElements,
  deps: {
    showToast: (msg: string) => void;
    onRateDeal: (dealId: number, rating: NonNullItemRating, source: string) => void;
    flushPendingFeedRefresh: () => void;
  },
): CategorizeController {
  function updateRatingBadgesCount(): void {
    let loved = 0;
    let dealOnly = 0;
    let giveaway = 0;
    let hidden = 0;
    for (const r of Object.values(state.itemRatings)) {
      if (r === 'love') loved++;
      else if (r === 'deal_only') dealOnly++;
      else if (r === 'giveaway') giveaway++;
      else if (r === 'hide') hidden++;
    }
    const totalRated = loved + dealOnly + giveaway + hidden;
    if (elements.navRatedBadge) {
      elements.navRatedBadge.textContent = totalRated > 0 ? String(totalRated) : '0';
    }

    const totalProducts = getUniqueProducts(state).length;
    const unrated = Math.max(0, totalProducts - totalRated);

    setCountSpan(elements.prefStatLoved, loved);
    setCountSpan(document.getElementById('pref-stat-deal-only'), dealOnly);
    setCountSpan(elements.prefStatGiveaway, giveaway);
    setCountSpan(elements.prefStatHidden, hidden);
    setCountSpan(elements.prefStatUnrated, unrated);

    const countsById: Record<string, number> = {
      'cat-count-all': totalProducts,
      'cat-count-unrated': unrated,
      'cat-count-love': loved,
      'cat-count-deal-only': dealOnly,
      'cat-count-giveaway': giveaway,
      'cat-count-hide': hidden,
    };
    for (const [id, value] of Object.entries(countsById)) {
      const el = document.getElementById(id);
      if (el) el.textContent = String(value);
    }
  }

  function buildCategoryPills(): void {
    buildCategorizeCategoryPillsUI({
      catCategoryPills: elements.catCategoryPills,
      uniqueProducts: getUniqueProducts(state),
      catActiveCategory: state.catActiveCategory,
      onSelectCategory: (cat: string) => {
        state.catActiveCategory = cat;
        elements.catCategoryPills?.querySelectorAll<HTMLElement>('.cat-pill').forEach(b => {
          b.classList.toggle('active', b.dataset.catDept === cat);
        });
        renderView();
      },
    });
  }

  function renderView(): void {
    if (!elements.categorizeView || state.activeTab !== 'categorize') return;
    updateRatingBadgesCount();

    const { count, html } = renderCategorizeItemsHTML(getUniqueProducts(state), {
      catSearchQuery: state.catSearchQuery,
      catActiveStatus: state.catActiveStatus,
      catActiveCategory: state.catActiveCategory,
      catActiveSort: state.catActiveSort,
      getItemRating: (item) => getItemRating(state, item),
    });

    if (elements.catCountText) {
      elements.catCountText.textContent = `Showing ${count} ${count === 1 ? 'product' : 'products'}`;
    }
    if (count === 0) {
      if (elements.catItemsList) elements.catItemsList.innerHTML = '';
      if (elements.catEmptyState) elements.catEmptyState.style.display = 'block';
      return;
    }
    if (elements.catEmptyState) elements.catEmptyState.style.display = 'none';
    if (elements.catItemsList) elements.catItemsList.innerHTML = html;
  }

  function switchTab(targetTab: 'deals' | 'categorize'): void {
    if (state.activeTab === targetTab) return;
    state.activeTab = targetTab;

    elements.navTabDeals?.classList.toggle('active', state.activeTab === 'deals');
    elements.navTabCategorize?.classList.toggle('active', state.activeTab === 'categorize');

    if (state.activeTab === 'deals') {
      if (elements.categorizeView) elements.categorizeView.style.display = 'none';
      if (elements.dealsFeedView) elements.dealsFeedView.style.display = 'block';
      deps.flushPendingFeedRefresh();
    } else {
      if (elements.dealsFeedView) elements.dealsFeedView.style.display = 'none';
      if (elements.categorizeView) elements.categorizeView.style.display = 'block';
      buildCategoryPills();
      renderView();
    }
  }

  function handleCategorizeClick(event: Event): void {
    const target = event.target as HTMLElement | null;
    const rateBtn = target?.closest<HTMLElement>('[data-rate-deal-id][data-rate-value]');
    if (!rateBtn) return;
    const dealId = Number(rateBtn.dataset.rateDealId);
    const rating = rateBtn.dataset.rateValue as NonNullItemRating;
    const source = rateBtn.dataset.rateSource || 'categorize';
    if (Number.isFinite(dealId) && rating) {
      deps.onRateDeal(dealId, rating, source);
    }
  }

  function bindEvents(): void {
    elements.navTabDeals?.addEventListener('click', () => switchTab('deals'));
    elements.navTabCategorize?.addEventListener('click', () => switchTab('categorize'));
    elements.categorizeView?.addEventListener('click', handleCategorizeClick);

    elements.catSearchInput?.addEventListener('input', (e) => {
      state.catSearchQuery = (e.target as HTMLInputElement).value;
      if (elements.catSearchClear) {
        elements.catSearchClear.style.display = state.catSearchQuery ? 'flex' : 'none';
      }
      renderView();
    });

    elements.catSearchClear?.addEventListener('click', () => {
      state.catSearchQuery = '';
      if (elements.catSearchInput) {
        elements.catSearchInput.value = '';
        elements.catSearchInput.focus();
      }
      if (elements.catSearchClear) elements.catSearchClear.style.display = 'none';
      renderView();
    });

    elements.catSortSelect?.addEventListener('change', (e) => {
      state.catActiveSort = (e.target as HTMLSelectElement).value;
      renderView();
    });

    document.querySelectorAll<HTMLElement>('[data-cat-status]').forEach(chip => {
      chip.addEventListener('click', () => {
        state.catActiveStatus = chip.dataset.catStatus || 'all';
        document.querySelectorAll<HTMLElement>('[data-cat-status]').forEach(c => {
          c.classList.toggle('active', c.dataset.catStatus === state.catActiveStatus);
        });
        renderView();
      });
    });

    elements.catClearAllBtn?.addEventListener('click', () => {
      if (confirm('Are you sure you want to clear all your saved item preferences?')) {
        state.itemRatings = {};
        persistItemRatings(state);
        updateRatingBadgesCount();
        renderView();
        state.pendingFeedRefresh = true;
        deps.showToast('All item preferences cleared');
      }
    });
  }

  return { updateRatingBadgesCount, buildCategoryPills, renderView, switchTab, bindEvents };
}
