/**
 * Shopping list drawer controller with 1-hop delegated DOM events.
 */

import {
  closeShoppingDrawer,
  copyShoppingListToClipboard,
  openShoppingDrawer,
  renderShoppingListUI,
} from '../lib/shopping_list';
import { persistShoppingList, type AppState } from '../state/app_state';

export interface DrawerControllerElements {
  shoppingListTrigger: HTMLElement | null;
  closeDrawerBtn: HTMLElement | null;
  drawerBackdrop: HTMLElement | null;
  shoppingDrawer: HTMLElement | null;
  shoppingListItems: HTMLElement | null;
  emptyListView: HTMLElement | null;
  listCountBadge: HTMLElement | null;
  drawerItemCount: HTMLElement | null;
  drawerTotalPrice: HTMLElement | null;
  copyListBtn: HTMLElement | null;
  clearListBtn: HTMLElement | null;
}

export interface DrawerController {
  updateUI: () => void;
  open: () => void;
  close: () => void;
  isOpen: () => boolean;
  bindEvents: () => void;
}

export function createDrawerController(
  state: AppState,
  elements: DrawerControllerElements,
  deps: { showToast: (msg: string) => void; renderFeed: () => void },
): DrawerController {
  function updateUI(): void {
    renderShoppingListUI(state.shoppingList, {
      listCountBadge: elements.listCountBadge,
      drawerItemCount: elements.drawerItemCount,
      emptyListView: elements.emptyListView,
      shoppingListItems: elements.shoppingListItems,
      drawerTotalPrice: elements.drawerTotalPrice,
    });
  }

  function open(): void {
    if (elements.shoppingDrawer && elements.drawerBackdrop) {
      openShoppingDrawer(elements.shoppingDrawer, elements.drawerBackdrop);
    }
  }

  function close(): void {
    if (elements.shoppingDrawer && elements.drawerBackdrop) {
      closeShoppingDrawer(elements.shoppingDrawer, elements.drawerBackdrop);
    }
  }

  function isOpen(): boolean {
    return Boolean(elements.shoppingDrawer?.classList.contains('active'));
  }

  function handleListChange(event: Event): void {
    const target = event.target as HTMLElement | null;
    const checkbox = target?.closest<HTMLInputElement>('[data-list-toggle-index]');
    if (!checkbox) return;
    const index = Number(checkbox.dataset.listToggleIndex);
    if (!Number.isInteger(index) || !state.shoppingList[index]) return;
    state.shoppingList[index].checked = !state.shoppingList[index].checked;
    persistShoppingList(state);
    updateUI();
  }

  function handleListClick(event: Event): void {
    const target = event.target as HTMLElement | null;
    const removeBtn = target?.closest<HTMLElement>('[data-list-remove-index]');
    if (!removeBtn) return;
    const index = Number(removeBtn.dataset.listRemoveIndex);
    if (!Number.isInteger(index) || !state.shoppingList[index]) return;
    state.shoppingList.splice(index, 1);
    persistShoppingList(state);
    updateUI();
    deps.renderFeed();
  }

  function bindEvents(): void {
    elements.shoppingListTrigger?.addEventListener('click', open);
    elements.closeDrawerBtn?.addEventListener('click', close);
    elements.drawerBackdrop?.addEventListener('click', close);
    elements.copyListBtn?.addEventListener('click', () => {
      copyShoppingListToClipboard(state.shoppingList, deps.showToast);
    });
    elements.clearListBtn?.addEventListener('click', () => {
      if (state.shoppingList.length === 0) return;
      if (confirm('Clear all items from your shopping list?')) {
        state.shoppingList = [];
        persistShoppingList(state);
        updateUI();
        deps.renderFeed();
        deps.showToast('Shopping list cleared');
      }
    });
    elements.shoppingListItems?.addEventListener('change', handleListChange);
    elements.shoppingListItems?.addEventListener('click', handleListClick);
  }

  return { updateUI, open, close, isOpen, bindEvents };
}
