/**
 * Grid and table HTML rendering helpers for grouped and flat deal views.
 */

import {
  escapeHtml,
  formatDealHistoryHtml,
  formatMoney,
  formatUnitPrice,
  getGroceryDepartment,
  getPointsExtrapolatedInfo,
  isAtlBadge,
  isMatchAtl,
  isNewAtl,
  isPointsDeal,
  isPointsFreebie,
  isPointsRedemption,
} from './formatters';

export function createDealRenderer(ctx) {
  const {
    getBadgeHtml,
    getItemRating,
    getProductKey,
    getShoppingList,
    getExpandedGroupIds,
    getSingleRateExpandedDealIds,
    getDealsTableBody,
    getDealsGrid,
  } = ctx;

  function renderMultiItemGroupCard(g) {
    const isExpanded = getExpandedGroupIds().has(g.groupId);
    const isAllInList = g.items.every(it => getShoppingList().some(s => s.id === it.deal_id));
    const someInList = g.items.some(it => getShoppingList().some(s => s.id === it.deal_id));
    const rep = g.representativeDeal;
    let badgeHtml = getBadgeHtml(rep);
    if (g.hasLoved && !badgeHtml.includes('user-loved')) {
      if (g.hasNewAtl || g.hasPointsFreebie) {
        badgeHtml = `<span class="deal-badge user-loved loved-best">❤️ FAVORITE • 🔥 BEST PRICE</span> ${badgeHtml}`;
      } else if (g.hasMatchAtl || g.hasGreat || g.hasCatBest) {
        badgeHtml = `<span class="deal-badge user-loved loved-great">❤️ FAVORITE • ✨ GREAT DEAL</span> ${badgeHtml}`;
      } else {
        badgeHtml = `<span class="deal-badge user-loved loved-routine">❤️ FAVORITE • ℹ️ ROUTINE SALE</span> ${badgeHtml}`;
      }
    } else if (g.hasDealOnly && !badgeHtml.includes('user-deal-only')) {
      if (g.hasNewAtl || g.hasPointsFreebie || g.hasMatchAtl) {
        badgeHtml = `<span class="deal-badge user-deal-only deal-only-best">🎯 DEAL PICK • 🔥 BEST PRICE</span> ${badgeHtml}`;
      } else if (g.hasGreat || g.hasCatBest) {
        badgeHtml = `<span class="deal-badge user-deal-only deal-only-great">🎯 DEAL PICK • ✨ GREAT DEAL</span> ${badgeHtml}`;
      } else {
        badgeHtml = `<span class="deal-badge user-deal-only">🎯 DEAL PICK INCLUDED</span> ${badgeHtml}`;
      }
    } else if (g.hasGiveaway && !badgeHtml.includes('user-giveaway')) {
      badgeHtml = `<span class="deal-badge user-giveaway">🎁 GIVEAWAY</span> ${badgeHtml}`;
    } else if (g.allHidden && !badgeHtml.includes('user-hidden')) {
      badgeHtml = `<span class="deal-badge user-hidden">🚫 ALL HIDDEN</span> ${badgeHtml}`;
    }

    // Price range display
    let priceDisplay = '—';
    let unitPriceDisplay = '';
    const isGroupFreebie = g.hasPointsFreebie || isPointsFreebie(rep) || g.items.every(it => isPointsFreebie(it));
    const repPtsInfo = getPointsExtrapolatedInfo(rep) || (g.items[0] ? getPointsExtrapolatedInfo(g.items[0]) : null);

    if (g.isMealDeal && g.anchorItem && g.anchorItem.price != null) {
      priceDisplay = formatMoney(g.anchorItem.price);
      if (g.anchorItem.unit_price != null) {
        unitPriceDisplay = formatUnitPrice(g.anchorItem.unit_price, g.anchorItem.unit_type);
      }
    } else if (isGroupFreebie) {
      priceDisplay = '<span class="free-price">FREE</span>';
      if (repPtsInfo && repPtsInfo.yieldTag) {
        unitPriceDisplay = `<span class="unit-price-tag points-yield-tag">${escapeHtml(repPtsInfo.yieldTag)}</span>`;
      }
    } else if (repPtsInfo && repPtsInfo.pts && (g.minPrice == null || g.minPrice === 0 || g.items.every(it => isPointsRedemption(it) || isPointsDeal(it)))) {
      priceDisplay = `<span class="points-price">${repPtsInfo.pts} pts</span>`;
      if (repPtsInfo.yieldTag) {
        unitPriceDisplay = `<span class="unit-price-tag points-yield-tag">${escapeHtml(repPtsInfo.yieldTag)}</span>`;
      }
    } else if (g.minPrice != null && g.maxPrice != null) {
      if (Math.abs(g.minPrice - g.maxPrice) < 0.01) {
        priceDisplay = formatMoney(g.minPrice);
      } else {
        priceDisplay = `${formatMoney(g.minPrice)} – ${formatMoney(g.maxPrice)}`;
      }
      if (g.minUnitPrice != null && g.maxUnitPrice != null) {
        if (Math.abs(g.minUnitPrice - g.maxUnitPrice) < 0.005) {
          unitPriceDisplay = formatUnitPrice(g.minUnitPrice, g.primaryUnitType);
        } else {
          unitPriceDisplay = `$${g.minUnitPrice.toFixed(2)} – $${g.maxUnitPrice.toFixed(2)}/${g.primaryUnitType || 'unit'}`;
        }
      }
    }

    // Promo details note
    let promoDetailHtml = '';
    if (g.isMealDeal && g.anchorItem) {
      const anchorClean = escapeHtml(g.anchorItem.name.split(' - ')[0]);
      const priceTag = (g.anchorItem.price != null && g.anchorItem.price > 0) ? ` (${formatMoney(g.anchorItem.price)}${g.anchorItem.unit_price ? `/${g.anchorItem.unit_type || 'lb'}` : ''})` : '';
      promoDetailHtml = `<div class="meal-deal-qualifier-note">✨ Buy <strong>${anchorClean}</strong>${priceTag}, get bundled items <strong>FREE</strong></div>`;
    } else if (g.promoDetail) {
      promoDetailHtml = `<div class="promo-detail-note">🏷️ ${escapeHtml(g.promoDetail)}</div>`;
    }

    const historyHtml = formatDealHistoryHtml(rep);

    // Brand display string
    const brandStr = g.brands.length > 0 ? g.brands.slice(0, 4).join(' • ') + (g.brands.length > 4 ? ' • ...' : '') : '';

    // Variety preview chips (when collapsed)
    let previewChipsHtml = '';
    if (!isExpanded) {
      const topItems = g.items.slice(0, 4);
      const remaining = g.items.length - topItems.length;
      previewChipsHtml = `
        <div class="group-varieties-preview" title="Items included in this ad promotion">
          ${topItems.map(it => {
            const r = getItemRating(it);
            const prefix = r === 'love' ? '❤️ ' : (r === 'deal_only' ? '🎯 ' : (r === 'giveaway' ? '🎁 ' : ''));
            return `<span class="variety-chip">${prefix}${escapeHtml(it.name.split(' - ')[0])}</span>`;
          }).join(' ')}
          ${remaining > 0 ? `<span class="variety-chip more">+${remaining} more varieties</span>` : ''}
        </div>
      `;
    }

    // Expanded child items list
    let expandedSectionHtml = '';
    if (isExpanded) {
      expandedSectionHtml = `
        <div class="group-expanded-container">
          <div class="group-expanded-title">
            <span>Varieties & Items (${g.items.length}):</span>
            <span style="font-size:0.7rem; color:var(--primary-700); cursor:pointer;" data-toggle-group="${g.groupId}">▲ Collapse</span>
          </div>
          <div class="group-items-list">
            ${g.items.map(item => {
              const itemInList = getShoppingList().some(s => s.id === item.deal_id);
              const isItemFreebie = isPointsFreebie(item);
              const isItemDeal = isPointsDeal(item);
              const isItemRedeem = isPointsRedemption(item);
              const itemPtsInfo = (isItemFreebie || isItemDeal || isItemRedeem) ? getPointsExtrapolatedInfo(item) : null;
              const itemUnit = itemPtsInfo && itemPtsInfo.pts ? `🪙 ${itemPtsInfo.pts} pts` : formatUnitPrice(item.unit_price, item.unit_type);
              let itemBadge = '';
              if (isNewAtl(item)) {
                itemBadge = '<span class="deal-badge atl new-atl" style="font-size:0.65rem; padding:1px 4px;">NEW ATL</span>';
              } else if (isMatchAtl(item)) {
                itemBadge = '<span class="deal-badge match-atl" style="font-size:0.65rem; padding:1px 4px;">MATCH ATL</span>';
              } else if (isAtlBadge(item.badge)) {
                itemBadge = '<span class="deal-badge atl" style="font-size:0.65rem; padding:1px 4px;">ATL</span>';
              }
              const isMain = g.isMealDeal && g.anchorItem && (item.deal_id === g.anchorItem.deal_id || item.name === g.anchorItem.name);
              let itemPriceHtml = `<span class="group-item-price">${formatMoney(item.price)}</span>`;
              let itemRoleBadge = '';
              if (isItemFreebie) {
                itemRoleBadge = '<span class="deal-badge points-freebie" style="font-size:0.65rem; padding:1px 4px; margin-right:4px;">🪙 FREE w/ Points</span>';
                itemPriceHtml = `<span class="group-item-price free-price" style="color:#7e22ce; font-weight:800;">FREE</span>`;
              } else if (isItemDeal) {
                itemRoleBadge = '<span class="deal-badge points-deal" style="font-size:0.65rem; padding:1px 4px; margin-right:4px;">🪙 High-Yield</span>';
                itemPriceHtml = `<span class="group-item-price points-price">${itemPtsInfo && itemPtsInfo.pts ? `${itemPtsInfo.pts} pts` : formatMoney(item.price)}</span>`;
              } else if (isItemRedeem) {
                itemRoleBadge = '<span class="deal-badge points-redemption" style="font-size:0.65rem; padding:1px 4px; margin-right:4px;">🪙 Redeem</span>';
                itemPriceHtml = `<span class="group-item-price points-price">${itemPtsInfo && itemPtsInfo.pts ? `${itemPtsInfo.pts} pts` : formatMoney(item.price)}</span>`;
              } else if (g.isMealDeal) {
                if (isMain) {
                  itemRoleBadge = '<span class="deal-badge" style="font-size:0.65rem; background:#dbeafe; color:#1e40af; margin-right:4px;">Main Item</span>';
                  itemPriceHtml = `<span class="group-item-price" style="font-weight:700;">${formatMoney(item.price)}</span>`;
                } else {
                  itemRoleBadge = '<span class="deal-badge" style="font-size:0.65rem; background:#dcfce7; color:#166534; margin-right:4px;">FREE with purchase</span>';
                  itemPriceHtml = `<span class="group-item-price" style="color:#059669; font-weight:700;">$0.00 <span style="text-decoration:line-through; color:var(--slate-400); font-weight:400; font-size:0.75rem;">${formatMoney(item.price)}</span></span>`;
                }
              }

              const rating = getItemRating(item);
              let ratingTagHtml = '';
              if (rating === 'love') {
                ratingTagHtml = '<span class="item-rating-tag rating-love">❤️ Favorite</span>';
              } else if (rating === 'deal_only') {
                ratingTagHtml = '<span class="item-rating-tag rating-deal-only">🎯 Deal Only</span>';
              } else if (rating === 'giveaway') {
                ratingTagHtml = '<span class="item-rating-tag rating-giveaway">🎁 Giveaway</span>';
              } else if (rating === 'hide') {
                ratingTagHtml = '<span class="item-rating-tag rating-hide">🚫 Hidden</span>';
              }

              return `
                <div class="group-item-row" data-deal-id="${item.deal_id}" data-product-key="${getProductKey(item)}">
                  <div class="group-item-info">
                    <div class="group-item-name">${escapeHtml(item.name)}</div>
                    <div class="group-item-sub">
                      ${itemRoleBadge}
                      ${item.brand ? `<span>${escapeHtml(item.brand)}</span>` : ''}
                      ${itemUnit ? `<span>• ${itemUnit}</span>` : ''}
                      ${itemBadge}
                      ${ratingTagHtml}
                    </div>
                  </div>
                  <div class="group-item-actions">
                    <div class="item-rating-group" title="Rate your preference for this specific item">
                      <button class="btn-rate-icon ${rating === 'love' ? 'active-love' : ''}" data-rate="love" data-rate-deal-id="${item.deal_id}" data-rate-value="love" data-rate-source="feed" title="❤️ Love / Favorite (bubbles to top)">❤️</button>
                      <button class="btn-rate-icon ${rating === 'deal_only' ? 'active-deal-only' : ''}" data-rate="deal_only" data-rate-deal-id="${item.deal_id}" data-rate-value="deal_only" data-rate-source="feed" title="🎯 Deal Only (bubbles when ATL or great discount)">🎯</button>
                      <button class="btn-rate-icon ${rating === 'giveaway' ? 'active-giveaway' : ''}" data-rate="giveaway" data-rate-deal-id="${item.deal_id}" data-rate-value="giveaway" data-rate-source="feed" title="🎁 Giveaway (prioritize if free)">🎁</button>
                      <button class="btn-rate-icon ${rating === 'hide' ? 'active-hide' : ''}" data-rate="hide" data-rate-deal-id="${item.deal_id}" data-rate-value="hide" data-rate-source="feed" title="🚫 Hide / Never show">🚫</button>
                    </div>
                    ${itemPriceHtml}
                    <button class="btn-item-add ${itemInList ? 'in-list' : ''}" data-toggle-shopping-item="${item.deal_id}">
                      ${itemInList ? '✓ In List' : '+ List'}
                    </button>
                  </div>
                </div>
              `;
            }).join('')}
          </div>
        </div>
      `;
    }

    const cardAtlClass = g.hasNewAtl ? 'is-atl' : (g.hasMatchAtl ? 'is-match-atl' : (g.hasAtl ? 'is-atl' : ''));
    return `
      <div class="deal-card is-group ${cardAtlClass}" data-group-id="${g.groupId}">
        <div>
          <div class="card-top">
            <div class="badge-row">
              ${badgeHtml}
              <span class="deal-badge group-count">📦 ${g.items.length} ${g.items.length === 1 ? 'Item' : 'Varieties'}</span>
            </div>
            <span class="page-indicator">Pg ${g.page || 1}</span>
          </div>

          ${brandStr ? `<div class="product-brand">${escapeHtml(brandStr)}</div>` : ''}
          <h3 class="product-name">${escapeHtml(g.title)}</h3>

          <div class="price-container">
            <span class="current-price">${priceDisplay}</span>
            ${unitPriceDisplay ? `<span class="unit-price-tag">${unitPriceDisplay}</span>` : ''}
          </div>

          ${promoDetailHtml}
          ${historyHtml}
          ${previewChipsHtml}
        </div>

        <div class="card-action-row">
          <button class="btn-expand-group ${isExpanded ? 'expanded' : ''}" data-toggle-group="${g.groupId}">
            ${isExpanded ? '▲ Hide Individual Items' : `▼ View All ${g.items.length} Items`}
          </button>
          <button class="btn-add-list ${isAllInList ? 'in-list' : ''}" data-toggle-group-all="${g.groupId}">
            ${isAllInList ? `✓ All ${g.items.length} In List` : someInList ? `+ Add All (${g.items.length})` : `+ Add All (${g.items.length})`}
          </button>
        </div>

        ${expandedSectionHtml}
      </div>
    `;
  }

  function renderSingleItemCard(d) {
    const isInList = getShoppingList().some(item => item.id === d.deal_id);
    const isAtl = isAtlBadge(d.badge);
    const isFreebie = isPointsFreebie(d);
    const isDeal = isPointsDeal(d);
    const isRedeem = isPointsRedemption(d);
    const ptsInfo = (isFreebie || isDeal || isRedeem) ? getPointsExtrapolatedInfo(d) : null;
    const unitStr = formatUnitPrice(d.unit_price, d.unit_type);
    const badgeHtml = getBadgeHtml(d);
    const dRating = getItemRating(d);
    const isRateOpen = getSingleRateExpandedDealIds().has(d.deal_id);
    const rateBtnText = dRating === 'love' ? '❤️ Favorite' : (dRating === 'deal_only' ? '🎯 Deal Only' : (dRating === 'giveaway' ? '🎁 Giveaway' : (dRating === 'hide' ? '🚫 Hidden' : '⭐ Rate')));
    const rateBtnClass = dRating === 'love' ? 'active-loved' : (dRating === 'deal_only' ? 'active-deal-only' : (dRating === 'giveaway' ? 'active-giveaway' : (dRating === 'hide' ? 'active-hidden' : '')));

    let priceDisplayHtml = `<span class="current-price">${formatMoney(d.price)}</span>`;
    let unitDisplayHtml = unitStr ? `<span class="unit-price-tag">${unitStr}</span>` : '';

    if (isFreebie) {
      priceDisplayHtml = `<span class="current-price free-price">FREE</span>`;
      if (ptsInfo && ptsInfo.yieldTag) {
        unitDisplayHtml = `<span class="unit-price-tag points-yield-tag">${escapeHtml(ptsInfo.yieldTag)}</span>`;
      }
    } else if (ptsInfo && ptsInfo.pts && (isDeal || isRedeem || d.price == null || d.price === 0)) {
      priceDisplayHtml = `<span class="current-price points-price">${ptsInfo.pts} pts</span>`;
      if (ptsInfo.yieldTag) {
        unitDisplayHtml = `<span class="unit-price-tag points-yield-tag">${escapeHtml(ptsInfo.yieldTag)}</span>`;
      }
    }

    let promoDetailHtml = '';
    if (d.promo_detail) {
      promoDetailHtml = `<div class="promo-detail-note">🏷️ ${escapeHtml(d.promo_detail)}</div>`;
    }

    const historyHtml = formatDealHistoryHtml(d);

    const cardAtlClass = isNewAtl(d) ? 'is-atl' : (isMatchAtl(d) ? 'is-match-atl' : (isAtl ? 'is-atl' : ''));

    return `
      <div class="deal-card ${cardAtlClass}" data-id="${d.deal_id}" data-product-key="${getProductKey(d)}">
        <div>
          <div class="card-top">
            <div class="badge-row">
              ${badgeHtml}
            </div>
            <span class="page-indicator">Pg ${d.page || 1}</span>
          </div>

          ${d.brand ? `<div class="product-brand">${escapeHtml(d.brand)}</div>` : ''}
          <h3 class="product-name">${escapeHtml(d.name)}</h3>

          <div class="price-container">
            ${priceDisplayHtml}
            ${unitDisplayHtml}
          </div>

          ${promoDetailHtml}
          ${historyHtml}
        </div>

        <div class="card-action-row">
          <button class="btn-rate-toggle ${rateBtnClass}" data-toggle-single-rate="${d.deal_id}" title="Rate item preference">
            ${rateBtnText}
          </button>
          <button class="btn-add-list ${isInList ? 'in-list' : ''}" data-toggle-shopping-item="${d.deal_id}">
            ${isInList ? '✓ In List' : '+ Add to List'}
          </button>
        </div>

        ${isRateOpen ? `
          <div class="single-card-rating-drawer">
            <span class="drawer-label">Preference:</span>
            <div class="item-rating-group">
              <button class="btn-rate-icon ${dRating === 'love' ? 'active-love' : ''}" data-rate="love" data-rate-deal-id="${d.deal_id}" data-rate-value="love" data-rate-source="feed" title="❤️ Love / Favorite (bubbles to top)">❤️ Love</button>
              <button class="btn-rate-icon ${dRating === 'deal_only' ? 'active-deal-only' : ''}" data-rate="deal_only" data-rate-deal-id="${d.deal_id}" data-rate-value="deal_only" data-rate-source="feed" title="🎯 Deal Only (bubbles when ATL or great discount)">🎯 Deal Only</button>
              <button class="btn-rate-icon ${dRating === 'giveaway' ? 'active-giveaway' : ''}" data-rate="giveaway" data-rate-deal-id="${d.deal_id}" data-rate-value="giveaway" data-rate-source="feed" title="🎁 Giveaway (prioritize if free)">🎁 Giveaway</button>
              <button class="btn-rate-icon ${dRating === 'hide' ? 'active-hide' : ''}" data-rate="hide" data-rate-deal-id="${d.deal_id}" data-rate-value="hide" data-rate-source="feed" title="🚫 Hide">🚫 Hide</button>
            </div>
          </div>
        ` : ''}
      </div>
    `;
  }

  // Render Grouped Table View
  function renderGroupedTableView(groups) {
    getDealsTableBody().innerHTML = groups.map(g => {
      if (g.isMulti) {
        const isExpanded = getExpandedGroupIds().has(g.groupId);
        const isAllInList = g.items.every(it => getShoppingList().some(s => s.id === it.deal_id));
        const isGroupFreebie = g.hasPointsFreebie || isPointsFreebie(g.representativeDeal) || g.items.every(it => isPointsFreebie(it));
        const repPts = getPointsExtrapolatedInfo(g.representativeDeal) || (g.items[0] ? getPointsExtrapolatedInfo(g.items[0]) : null);
        const badgeHtml = getBadgeHtml(g.representativeDeal);
        let priceDisplay = formatMoney(g.minPrice);
        let unitDisplay = formatUnitPrice(g.minUnitPrice, g.primaryUnitType);

        if (g.isMealDeal && g.anchorItem && g.anchorItem.price != null) {
          priceDisplay = formatMoney(g.anchorItem.price);
        } else if (isGroupFreebie) {
          priceDisplay = `<span class="free-price" style="font-size:1.1rem;">FREE</span>`;
          if (repPts && repPts.yieldTag) {
            unitDisplay = `<span class="unit-price-tag points-yield-tag">${escapeHtml(repPts.yieldTag)}</span>`;
          }
        } else if (repPts && repPts.pts && (g.minPrice == null || g.minPrice === 0 || g.items.every(it => isPointsRedemption(it) || isPointsDeal(it)))) {
          priceDisplay = `<span class="points-price" style="font-size:1.1rem;">${repPts.pts} pts</span>`;
          if (repPts.yieldTag) {
            unitDisplay = `<span class="unit-price-tag points-yield-tag">${escapeHtml(repPts.yieldTag)}</span>`;
          }
        } else if (g.minPrice != null && g.maxPrice != null && Math.abs(g.minPrice - g.maxPrice) >= 0.01) {
          priceDisplay = `${formatMoney(g.minPrice)} – ${formatMoney(g.maxPrice)}`;
        }

        if (g.isMealDeal && g.anchorItem && g.anchorItem.unit_price != null) {
          unitDisplay = formatUnitPrice(g.anchorItem.unit_price, g.anchorItem.unit_type);
        } else if (!isGroupFreebie && g.minUnitPrice != null && g.maxUnitPrice != null && Math.abs(g.minUnitPrice - g.maxUnitPrice) >= 0.005) {
          unitDisplay = `$${g.minUnitPrice.toFixed(2)} – $${g.maxUnitPrice.toFixed(2)}/${g.primaryUnitType || 'unit'}`;
        }

        const tablePriceTag = (g.anchorItem && g.anchorItem.price != null && g.anchorItem.price > 0) ? ` (${formatMoney(g.anchorItem.price)}${g.anchorItem.unit_price ? `/${g.anchorItem.unit_type || 'lb'}` : ''})` : '';
        const promoText = g.isMealDeal && g.anchorItem ? `✨ Buy ${escapeHtml(g.anchorItem.name.split(' - ')[0])}${tablePriceTag}, Get Bundled Items FREE` : g.promoDetail;

        const parentRow = `
          <tr class="table-group-header-row">
            <td><span class="page-indicator">Pg ${g.page || 1}</span></td>
            <td>
              <div style="display:flex; align-items:center; gap:8px;">
                <button class="btn-table-expand" data-toggle-group="${g.groupId}">
                  ${isExpanded ? '▲' : '▼'} ${g.items.length} items
                </button>
                <strong>${escapeHtml(g.title)}</strong>
              </div>
              ${g.brands.length ? `<div style="font-size:0.75rem; color:var(--slate-500); text-transform:uppercase; margin-left:32px;">${escapeHtml(g.brands.join(', '))}</div>` : ''}
            </td>
            <td><span class="cat-pill" style="font-size:0.75rem; padding:2px 6px;">${escapeHtml(g.department || g.category || 'Other')}</span></td>
            <td><strong style="font-size:1.1rem; color:var(--slate-900);">${priceDisplay}</strong></td>
            <td>${unitDisplay ? (unitDisplay.startsWith('<span') ? unitDisplay : `<span class="unit-price-tag">${unitDisplay}</span>`) : '—'}</td>
            <td>
              ${badgeHtml}
              ${promoText ? `<div style="font-size:0.75rem; color:var(--primary-700); font-weight:600; margin-top:2px;">🏷️ ${escapeHtml(promoText)}</div>` : ''}
            </td>
            <td>
              <button class="btn-add-list ${isAllInList ? 'in-list' : ''}" style="padding:6px 10px; font-size:0.75rem;" data-toggle-group-all="${g.groupId}">
                ${isAllInList ? '✓ All In' : `+ All (${g.items.length})`}
              </button>
            </td>
          </tr>
        `;

        const childRows = g.items.map(item => {
          const itemInList = getShoppingList().some(s => s.id === item.deal_id);
          const isItemFreebie = isPointsFreebie(item);
          const isItemDeal = isPointsDeal(item);
          const isItemRedeem = isPointsRedemption(item);
          const itemPtsInfo = (isItemFreebie || isItemDeal || isItemRedeem) ? getPointsExtrapolatedInfo(item) : null;
          const itemUnit = itemPtsInfo && itemPtsInfo.pts ? `🪙 ${itemPtsInfo.pts} pts` : formatUnitPrice(item.unit_price, item.unit_type);
          let itemBadge = '';
          if (isNewAtl(item)) {
            itemBadge = '<span class="deal-badge atl new-atl" style="font-size:0.65rem; padding:1px 4px;">NEW ATL</span>';
          } else if (isMatchAtl(item)) {
            itemBadge = '<span class="deal-badge match-atl" style="font-size:0.65rem; padding:1px 4px;">MATCH ATL</span>';
          } else if (isAtlBadge(item.badge)) {
            itemBadge = '<span class="deal-badge atl" style="font-size:0.65rem; padding:1px 4px;">ATL</span>';
          }
          const isMain = g.isMealDeal && g.anchorItem && (item.deal_id === g.anchorItem.deal_id || item.name === g.anchorItem.name);
          let priceCell = `<strong>${formatMoney(item.price)}</strong>`;
          let badgeCell = itemBadge;

          if (isItemFreebie) {
            badgeCell = `<span class="deal-badge points-freebie" style="font-size:0.65rem; padding:1px 4px;">🪙 FREE w/ Points</span> ${itemBadge}`;
            priceCell = `<strong class="free-price" style="color:#7e22ce;">FREE</strong>`;
          } else if (isItemDeal) {
            badgeCell = `<span class="deal-badge points-deal" style="font-size:0.65rem; padding:1px 4px;">🪙 High-Yield</span> ${itemBadge}`;
            priceCell = `<strong class="points-price">${itemPtsInfo && itemPtsInfo.pts ? `${itemPtsInfo.pts} pts` : formatMoney(item.price)}</strong>`;
          } else if (isItemRedeem) {
            badgeCell = `<span class="deal-badge points-redemption" style="font-size:0.65rem; padding:1px 4px;">🪙 Redeem</span> ${itemBadge}`;
            priceCell = `<strong class="points-price">${itemPtsInfo && itemPtsInfo.pts ? `${itemPtsInfo.pts} pts` : formatMoney(item.price)}</strong>`;
          } else if (g.isMealDeal) {
            if (isMain) {
              badgeCell = `<span class="deal-badge" style="font-size:0.65rem; background:#dbeafe; color:#1e40af;">Main Item</span> ${itemBadge}`;
            } else {
              badgeCell = `<span class="deal-badge" style="font-size:0.65rem; background:#dcfce7; color:#166534;">FREE with purchase</span> ${itemBadge}`;
              priceCell = `<strong style="color:#059669;">$0.00</strong> <span style="text-decoration:line-through; color:var(--slate-400); font-size:0.75rem;">${formatMoney(item.price)}</span>`;
            }
          }

          const rating = getItemRating(item);
          return `
            <tr class="table-child-row ${isExpanded ? '' : 'collapsed'}">
              <td></td>
              <td style="padding-left:36px;">
                <span>${escapeHtml(item.name)}</span>
                ${item.brand ? `<span style="font-size:0.7rem; color:var(--slate-400); margin-left:6px;">(${escapeHtml(item.brand)})</span>` : ''}
              </td>
              <td><span style="font-size:0.75rem; color:var(--slate-500);">${escapeHtml(item.category && item.category !== 'Other' ? item.category : (item.department || ''))}</span></td>
              <td>${priceCell}</td>
              <td>${itemUnit ? `<span class="unit-price-tag" style="font-size:0.75rem;">${itemUnit}</span>` : '—'}</td>
              <td>${badgeCell}</td>
              <td>
                <div style="display:inline-flex; align-items:center; gap:6px;">
                  <div class="item-rating-group" title="Rate this item preference">
                    <button class="btn-rate-icon ${rating === 'love' ? 'active-love' : ''}" data-rate="love" data-rate-deal-id="${item.deal_id}" data-rate-value="love" data-rate-source="feed" title="❤️ Love">❤️</button>
                    <button class="btn-rate-icon ${rating === 'deal_only' ? 'active-deal-only' : ''}" data-rate="deal_only" data-rate-deal-id="${item.deal_id}" data-rate-value="deal_only" data-rate-source="feed" title="🎯 Deal Only">🎯</button>
                    <button class="btn-rate-icon ${rating === 'giveaway' ? 'active-giveaway' : ''}" data-rate="giveaway" data-rate-deal-id="${item.deal_id}" data-rate-value="giveaway" data-rate-source="feed" title="🎁 Giveaway">🎁</button>
                    <button class="btn-rate-icon ${rating === 'hide' ? 'active-hide' : ''}" data-rate="hide" data-rate-deal-id="${item.deal_id}" data-rate-value="hide" data-rate-source="feed" title="🚫 Hide">🚫</button>
                  </div>
                  <button class="btn-item-add ${itemInList ? 'in-list' : ''}" data-toggle-shopping-item="${item.deal_id}">
                    ${itemInList ? '✓ In' : '+ Add'}
                  </button>
                </div>
              </td>
            </tr>
          `;
        }).join('');

        return parentRow + childRows;
      } else {
        const d = g.items[0];
        const isInList = getShoppingList().some(item => item.id === d.deal_id);
        const isFreebie = isPointsFreebie(d);
        const isDeal = isPointsDeal(d);
        const isRedeem = isPointsRedemption(d);
        const ptsInfo = (isFreebie || isDeal || isRedeem) ? getPointsExtrapolatedInfo(d) : null;
        const unitStr = formatUnitPrice(d.unit_price, d.unit_type);
        const badgeHtml = getBadgeHtml(d);
        let priceDisplay = `<strong style="font-size:1.1rem; color:var(--slate-900);">${formatMoney(d.price)}</strong>`;
        let unitDisplay = unitStr ? `<span class="unit-price-tag">${unitStr}</span>` : '—';

        if (isFreebie) {
          priceDisplay = `<strong class="free-price" style="font-size:1.1rem;">FREE</strong>`;
          if (ptsInfo && ptsInfo.yieldTag) {
            unitDisplay = `<span class="unit-price-tag points-yield-tag">${escapeHtml(ptsInfo.yieldTag)}</span>`;
          }
        } else if (ptsInfo && ptsInfo.pts && (isDeal || isRedeem || d.price == null || d.price === 0)) {
          priceDisplay = `<strong class="points-price" style="font-size:1.1rem;">${ptsInfo.pts} pts</strong>`;
          if (ptsInfo.yieldTag) {
            unitDisplay = `<span class="unit-price-tag points-yield-tag">${escapeHtml(ptsInfo.yieldTag)}</span>`;
          }
        }

        return `
          <tr>
            <td><span class="page-indicator">Pg ${d.page || 1}</span></td>
            <td>
              <strong>${escapeHtml(d.name)}</strong>
              ${d.brand ? `<div style="font-size:0.75rem; color:var(--slate-500); text-transform:uppercase;">${escapeHtml(d.brand)}</div>` : ''}
            </td>
            <td><span class="cat-pill" style="font-size:0.75rem; padding:2px 6px;">${escapeHtml(d.department || d.category || 'Other')}</span></td>
            <td>${priceDisplay}</td>
            <td>${unitDisplay}</td>
            <td>
              ${badgeHtml}
              <div style="font-size:0.75rem; color:var(--slate-500); margin-top:2px;">${escapeHtml(d.analysis || '')}</div>
            </td>
            <td>
              <button class="btn-add-list ${isInList ? 'in-list' : ''}" style="padding:6px 10px; font-size:0.75rem;" data-toggle-shopping-item="${d.deal_id}">
                ${isInList ? '✓ In List' : '+ Add'}
              </button>
            </td>
          </tr>
        `;
      }
    }).join('');
  }

  // Flat rendering fallbacks
  function renderFlatGridView(deals) {
    getDealsGrid().innerHTML = deals.map(d => renderSingleItemCard(d)).join('');
  }

  function renderFlatTableView(deals) {
    getDealsTableBody().innerHTML = deals.map(d => {
      const isInList = getShoppingList().some(item => item.id === d.deal_id);
      const isFreebie = isPointsFreebie(d);
      const isDeal = isPointsDeal(d);
      const isRedeem = isPointsRedemption(d);
      const ptsInfo = (isFreebie || isDeal || isRedeem) ? getPointsExtrapolatedInfo(d) : null;
      const unitStr = formatUnitPrice(d.unit_price, d.unit_type);
      const badgeHtml = getBadgeHtml(d);
      let priceDisplay = `<strong style="font-size:1.1rem; color:var(--slate-900);">${formatMoney(d.price)}</strong>`;
      let unitDisplay = unitStr ? `<span class="unit-price-tag">${unitStr}</span>` : '—';

      if (isFreebie) {
        priceDisplay = `<strong class="free-price" style="font-size:1.1rem;">FREE</strong>`;
        if (ptsInfo && ptsInfo.yieldTag) {
          unitDisplay = `<span class="unit-price-tag points-yield-tag">${escapeHtml(ptsInfo.yieldTag)}</span>`;
        }
      } else if (ptsInfo && ptsInfo.pts && (isDeal || isRedeem || d.price == null || d.price === 0)) {
        priceDisplay = `<strong class="points-price" style="font-size:1.1rem;">${ptsInfo.pts} pts</strong>`;
        if (ptsInfo.yieldTag) {
          unitDisplay = `<span class="unit-price-tag points-yield-tag">${escapeHtml(ptsInfo.yieldTag)}</span>`;
        }
      }

      return `
        <tr>
          <td><span class="page-indicator">Pg ${d.page || 1}</span></td>
          <td>
            <strong>${escapeHtml(d.name)}</strong>
            ${d.brand ? `<div style="font-size:0.75rem; color:var(--slate-500); text-transform:uppercase;">${escapeHtml(d.brand)}</div>` : ''}
          </td>
          <td><span class="cat-pill" style="font-size:0.75rem; padding:2px 6px;">${escapeHtml(d.department || d.category || 'Other')}</span></td>
          <td>${priceDisplay}</td>
          <td>${unitDisplay}</td>
          <td>
            ${badgeHtml}
            <div style="font-size:0.75rem; color:var(--slate-500); margin-top:2px;">${escapeHtml(d.analysis || '')}</div>
          </td>
          <td>
            <button class="btn-add-list ${isInList ? 'in-list' : ''}" style="padding:6px 10px; font-size:0.75rem;" data-toggle-shopping-item="${d.deal_id}">
              ${isInList ? '✓ In List' : '+ Add'}
            </button>
          </td>
        </tr>
      `;
    }).join('');
  }


  return {
    renderMultiItemGroupCard,
    renderSingleItemCard,
    renderGroupedTableView,
    renderFlatGridView,
    renderFlatTableView,
  };
}
