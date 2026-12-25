/**
 * Categorization workspace filtering, sorting, pill rendering, and card HTML rendering.
 */

import { escapeHtml, formatMoney, formatUnitPrice, getGroceryDepartment } from './formatters';

export function buildCategorizeCategoryPillsUI({
  catCategoryPills,
  uniqueProducts,
  catActiveCategory,
  onSelectCategory,
}) {
  if (!catCategoryPills) return;
  const counts = {};
  uniqueProducts.forEach(p => {
    const dept = p.department || getGroceryDepartment(p);
    counts[dept] = (counts[dept] || 0) + 1;
  });

  const sortedCats = Object.keys(counts).sort((a, b) => {
    if (a === 'Other') return 1;
    if (b === 'Other') return -1;
    return counts[b] - counts[a];
  });

  catCategoryPills.innerHTML = '';
  const allBtn = document.createElement('button');
  allBtn.className = `cat-pill ${catActiveCategory === 'ALL' ? 'active' : ''}`;
  allBtn.dataset.catDept = 'ALL';
  allBtn.textContent = `All Categories (${uniqueProducts.length})`;
  allBtn.addEventListener('click', () => onSelectCategory('ALL'));
  catCategoryPills.appendChild(allBtn);

  sortedCats.forEach(cat => {
    const btn = document.createElement('button');
    btn.className = `cat-pill ${catActiveCategory === cat ? 'active' : ''}`;
    btn.dataset.catDept = cat;
    btn.textContent = `${cat} (${counts[cat]})`;
    btn.addEventListener('click', () => onSelectCategory(cat));
    catCategoryPills.appendChild(btn);
  });
}

import { GENERATED_RATING_SPECS } from '../generated/contracts';
import type { ItemRating, NonNullItemRating } from '../types';

const RATING_KEYS: readonly NonNullItemRating[] = ['love', 'deal_only', 'giveaway', 'hide'];

export function renderCategorizeItemsHTML(
  products: any[],
  {
    catSearchQuery = '',
    catActiveStatus = 'all',
    catActiveCategory = 'ALL',
    catActiveSort = 'name_asc',
    getItemRating = () => null,
  }: {
    catSearchQuery?: string;
    catActiveStatus?: string;
    catActiveCategory?: string;
    catActiveSort?: string;
    getItemRating?: (item: any) => ItemRating;
  } = {},
) {
  let filtered = [...products];

  if (catSearchQuery.trim()) {
    const q = catSearchQuery.toLowerCase().trim();
    filtered = filtered.filter(p => {
      const n = (p.name || '').toLowerCase();
      const b = (p.brand || '').toLowerCase();
      const c = (p.category || '').toLowerCase();
      const d = (p.department || getGroceryDepartment(p)).toLowerCase();
      return n.includes(q) || b.includes(q) || c.includes(q) || d.includes(q);
    });
  }

  if (catActiveStatus === 'unrated') {
    filtered = filtered.filter(p => !getItemRating(p));
  } else if (catActiveStatus === 'love') {
    filtered = filtered.filter(p => getItemRating(p) === 'love');
  } else if (catActiveStatus === 'deal_only') {
    filtered = filtered.filter(p => getItemRating(p) === 'deal_only');
  } else if (catActiveStatus === 'giveaway') {
    filtered = filtered.filter(p => getItemRating(p) === 'giveaway');
  } else if (catActiveStatus === 'hide') {
    filtered = filtered.filter(p => getItemRating(p) === 'hide');
  }

  if (catActiveCategory !== 'ALL') {
    filtered = filtered.filter(p => (p.department || getGroceryDepartment(p)) === catActiveCategory);
  }

  filtered.sort((a, b) => {
    if (catActiveSort === 'price_asc') {
      return (a.price != null ? a.price : 999999) - (b.price != null ? b.price : 999999);
    }
    if (catActiveSort === 'category') {
      const aDept = a.department || getGroceryDepartment(a);
      const bDept = b.department || getGroceryDepartment(b);
      const catCmp = aDept.localeCompare(bDept);
      if (catCmp !== 0) return catCmp;
      return (a.name || '').localeCompare(b.name || '');
    }
    if (catActiveSort === 'unrated_first') {
      const aRated = getItemRating(a) ? 1 : 0;
      const bRated = getItemRating(b) ? 1 : 0;
      if (aRated !== bRated) return aRated - bRated;
      return (a.name || '').localeCompare(b.name || '');
    }
    if (catActiveSort === 'rated_first') {
      const aRated = getItemRating(a) ? 1 : 0;
      const bRated = getItemRating(b) ? 1 : 0;
      if (aRated !== bRated) return bRated - aRated;
      return (a.name || '').localeCompare(b.name || '');
    }
    return (a.name || '').localeCompare(b.name || '');
  });

  const html = filtered.map(p => {
    const currentRating = getItemRating(p);
    const activeSpec = currentRating ? GENERATED_RATING_SPECS[currentRating] : null;
    const ratingClass = activeSpec ? activeSpec.card_class : '';
    const ratingTagHtml = activeSpec
      ? `<span class="item-rating-tag ${activeSpec.tag_class}">${escapeHtml(activeSpec.tag_label)}</span>`
      : '<span style="color:var(--slate-400); font-size:0.7rem;">⚡ Unrated</span>';

    const priceStr = p.price != null ? `<span class="cat-deal-price">${formatMoney(p.price)}${p.unit_price ? ` <span style="font-size:0.75rem; color:var(--slate-500); font-weight:400;">(${formatUnitPrice(p.unit_price, p.unit_type)})</span>` : ''}</span>` : '<span style="color:var(--slate-400); font-size:0.75rem;">Regular Price</span>';
    const buttonsHtml = RATING_KEYS.map(key => {
      const spec = GENERATED_RATING_SPECS[key];
      const activeClass = currentRating === key ? 'active' : '';
      return `<button class="cat-rate-btn ${spec.btn_class} ${activeClass}" data-rate-deal-id="${p.deal_id}" data-rate-value="${key}" data-rate-source="categorize">${escapeHtml(spec.button_label)}</button>`;
    }).join('\n            ');

    return `
      <div class="categorize-item-card ${ratingClass}" data-product-key="${p.key}">
        <div class="cat-card-top">
          <div style="flex:1; min-width:0;">
            <div class="cat-item-name">${escapeHtml(p.name)}</div>
            ${p.brand ? `<div class="cat-item-brand">${escapeHtml(p.brand)}</div>` : ''}
          </div>
          <span class="cat-pill" style="font-size:0.7rem; padding:2px 6px;">${escapeHtml(p.department || getGroceryDepartment(p))}</span>
        </div>

        <div class="cat-card-sub">
          ${priceStr}
          ${ratingTagHtml}
        </div>

        <div class="cat-card-actions">
          <div class="cat-btn-group">
            ${buttonsHtml}
          </div>
        </div>
      </div>
    `;
  }).join('');

  return { count: filtered.length, html };
}
