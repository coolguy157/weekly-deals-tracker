/**
 * Shopping list slide-over drawer UI and clipboard actions.
 */

import { escapeHtml, formatMoney, formatUnitPrice } from './formatters';

export function renderShoppingListUI(shoppingList, elements) {
  const { listCountBadge, drawerItemCount, emptyListView, shoppingListItems, drawerTotalPrice } = elements;
  listCountBadge.textContent = shoppingList.length;
  drawerItemCount.textContent = `${shoppingList.length} ${shoppingList.length === 1 ? 'item' : 'items'}`;

  if (shoppingList.length === 0) {
    emptyListView.style.display = 'block';
    shoppingListItems.innerHTML = '';
    drawerTotalPrice.textContent = '$0.00';
    return;
  }

  emptyListView.style.display = 'none';

  let total = 0;
  shoppingListItems.innerHTML = shoppingList.map((item, index) => {
    total += (item.price || 0);
    return `
      <div class="list-item-card ${item.checked ? 'checked' : ''}">
        <div class="item-left">
          <input type="checkbox" class="item-checkbox" ${item.checked ? 'checked' : ''} data-list-toggle-index="${index}">
          <div>
            <div class="item-name-text">${escapeHtml(item.name)}</div>
            <div class="item-unit-text">Pg ${item.page || 1} ${item.unit_price ? `• ${formatUnitPrice(item.unit_price, item.unit_type)}` : ''}</div>
          </div>
        </div>
        <div class="item-right">
          <div class="item-price-text">${formatMoney(item.price)}</div>
          <button class="item-remove-btn" title="Remove Item" data-list-remove-index="${index}">✕</button>
        </div>
      </div>
    `;
  }).join('');

  drawerTotalPrice.textContent = formatMoney(total);
}

export function openShoppingDrawer(shoppingDrawer, drawerBackdrop) {
  shoppingDrawer.classList.add('active');
  drawerBackdrop.classList.add('active');
}

export function closeShoppingDrawer(shoppingDrawer, drawerBackdrop) {
  shoppingDrawer.classList.remove('active');
  drawerBackdrop.classList.remove('active');
}

export function copyShoppingListToClipboard(shoppingList, showToast) {
  if (shoppingList.length === 0) {
    showToast('Shopping list is empty');
    return;
  }

  let text = `🛒 Giant Food Stores (Lewisburg PA) Shopping List\n`;
  text += `===========================================\n`;
  let total = 0;
  shoppingList.forEach(item => {
    total += (item.price || 0);
    text += `[${item.checked ? 'x' : ' '}] ${item.name} - ${formatMoney(item.price)} (Pg ${item.page})\n`;
  });
  text += `===========================================\n`;
  text += `Estimated Total: ${formatMoney(total)}\n`;

  navigator.clipboard.writeText(text).then(() => {
    showToast('📋 Shopping list copied to clipboard!');
  }).catch(() => {
    showToast('Could not copy to clipboard');
  });
}
