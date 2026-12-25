"""
giant_grid_fetcher.py
Automated Playwright & In-Page API extractor for Giant Food Stores weekly circulars.
Extracts product catalog records, regular shelf prices, and solves Buy X Get Y / BOGO effective unit prices.
"""

import os
import sys
import re
import time
import json
import random
import logging
from typing import List, Tuple, Optional, Dict, Any

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

from .fetcher import FlyerMetadata
from .giant_browser_session import (
    is_temporarily_restricted,
    pin_store_cookies,
    save_checkpoint,
    select_disambiguation_targets,
    wait_for_captcha,
)
from .giant_card_parser import (
    build_flyer_metadata,
    load_flipp_page_map,
    merge_ads_batches,
    normalize_grid_ads,
)
from .normalizer.models import NormalizedDeal
from .normalizer.normalizer import ProductNormalizer
from .stores import resolve_store

logger = logging.getLogger(__name__)
_GIANT_STORE = resolve_store("giant") or {}
_GIANT_ZIP = _GIANT_STORE.get("zip", "17837")
_GIANT_MERCHANT = _GIANT_STORE.get("merchant", "Giant Food Stores")
_GIANT_STORE_ID = _GIANT_STORE.get("store_id", "50000262")
_GIANT_STORE_CODE = _GIANT_STORE.get("store_code", "6332")


class GiantGridFetcher:
    """Automated extractor for Giant Food Stores weekly ad grid and product catalog details."""

    def __init__(self, user_data_dir: Optional[str] = None, headless: bool = False):
        if user_data_dir is None:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            candidate_parent = os.path.join(base_dir, "..", "data")
            candidate_local = os.path.join(base_dir, "data")
            target_data_dir = candidate_parent if os.path.exists(candidate_parent) else candidate_local
            self.user_data_dir = os.path.join(target_data_dir, "chrome_profile")
        else:
            self.user_data_dir = user_data_dir
        os.makedirs(self.user_data_dir, exist_ok=True)

        # Fallback to headless on Linux when no X11/wayland display server is active
        if not headless and sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
            logger.warning("No X11 DISPLAY detected on Linux. Falling back to headless=True.")
            self.headless = True
        else:
            self.headless = headless

        self.normalizer = ProductNormalizer()

    def _wait_for_captcha(self, page, timeout_sec: int = 300) -> bool:
        """Check if DataDome CAPTCHA is visually present; if so, wait for user to solve it."""
        return wait_for_captcha(
            page,
            headless=self.headless,
            user_data_dir=self.user_data_dir,
            timeout_sec=timeout_sec,
        )

    @staticmethod
    def _pin_store_cookies(context, target_store_code: Optional[str]) -> None:
        """Pin store cookies for the given Giant store code if provided."""
        pin_store_cookies(context, target_store_code)

    @staticmethod
    def _save_checkpoint(checkpoint_dir: str, checkpoint_path: str, details_cache: Dict[int, Any]) -> None:
        """Persist captured ad detail products to the local JSON checkpoint."""
        save_checkpoint(checkpoint_dir, checkpoint_path, details_cache)

    @staticmethod
    def _is_temporarily_restricted(page) -> bool:
        """Return True if the page shows a temporary bot/rate restriction banner."""
        return is_temporarily_restricted(page)

    @staticmethod
    def _select_disambiguation_targets(
        ads_list: List[Dict[str, Any]],
        details_cache: Dict[int, Any],
        disambiguate_all: bool,
    ) -> List[Tuple[int, Any, str]]:
        """Select circular items that require detail-endpoint disambiguation."""
        return select_disambiguation_targets(ads_list, details_cache, disambiguate_all)

    def _recover_from_app_error(self, context, page, target_store_code: Optional[str]) -> None:
        """Clear stale Flipp/store site data while preserving DataDome cookies and reload."""
        try:
            has_app_error = page.evaluate("""() => {
                const txt = document.body ? document.body.innerText.toLowerCase() : '';
                return txt.includes('something went wrong');
            }""")
            if not has_app_error:
                return
            print("--- [GiantGrid] Detected 'Something went wrong' error state; clearing Flipp site data and reloading... ---")
            kept_cookies = [c for c in context.cookies() if "datadome" in (c.get("name") or "").lower()]
            context.clear_cookies()
            if kept_cookies:
                context.add_cookies(kept_cookies)
            page.evaluate("""async () => {
                try { localStorage.clear(); } catch(e) {}
                try { sessionStorage.clear(); } catch(e) {}
                try {
                    if (window.caches) {
                        const keys = await caches.keys();
                        await Promise.all(keys.map(k => caches.delete(k)));
                    }
                } catch(e) {}
                try {
                    if (navigator.serviceWorker) {
                        const regs = await navigator.serviceWorker.getRegistrations();
                        await Promise.all(regs.map(r => r.unregister()));
                    }
                } catch(e) {}
            }""")
            self._pin_store_cookies(context, target_store_code)
            page.reload(wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(4000)
            self._wait_for_captcha(page)
        except Exception as e_recover:
            logger.warning(f"[GiantGrid] Site-data recovery attempt failed: {e_recover}")

    def _ensure_lewisburg_store_selected(self, page, zip_code: str) -> None:
        """Switch the Giant UI store picker to Lewisburg if the page does not confirm it."""
        try:
            is_lewisburg = page.evaluate("""() => {
                const txt = document.body ? document.body.innerText : '';
                return /lewisburg|17837/i.test(txt);
            }""")
            if is_lewisburg:
                return
            switcher_btn = page.query_selector("#weekly-ad_store-change, button:has-text('Change Store'), a:has-text('Change Store')")
            if not switcher_btn:
                return
            logger.info("[GiantGrid] Lewisburg not confirmed on page. Opening 'Change Store' modal...")
            print(f"\n--- [GiantGrid] Lewisburg not active on page. Clicking 'Change Store' to select {zip_code}... ---")
            switcher_btn.click()
            page.wait_for_selector("#search-zip-code", timeout=8000)
            page.fill("#search-zip-code", zip_code)
            page.wait_for_timeout(500)
            find_btn = page.query_selector("#search-location, button:has-text('Find')")
            if find_btn:
                find_btn.click()
            else:
                page.press("#search-zip-code", "Enter")
            page.wait_for_timeout(2500)
            select_btn = page.query_selector("#location-block-button-6332, .pdl-location_select-btn, button:has-text('Select')")
            if not select_btn:
                return
            select_btn.click()
            page.wait_for_timeout(2000)
            print("--- [GiantGrid] Successfully selected Lewisburg store (#6332) in UI! ---")
            try:
                dismiss_btn = page.query_selector(
                    "button:has-text('Continue Shopping'), a:has-text('Continue Shopping'), "
                    "button:has-text('Continue'), button:has-text('Start Shopping'), "
                    "#close-button, [aria-label*='close dialog' i], .modal_close"
                )
                if dismiss_btn:
                    dismiss_btn.click()
                    page.wait_for_timeout(2000)
                else:
                    page.keyboard.press("Escape")
                    page.wait_for_timeout(1000)
            except Exception:
                pass
        except Exception as e_switch:
            logger.warning(f"[GiantGrid] Store switcher check: {e_switch}")

    def _load_details_checkpoint(self, checkpoint_path: str) -> Dict[int, List[Dict[str, Any]]]:
        """Restore cached /details API responses from disk if present."""
        if not os.path.exists(checkpoint_path):
            return {}
        try:
            with open(checkpoint_path, "r", encoding="utf-8") as cf:
                raw_ckpt = json.load(cf)
            cache = {int(k): v for k, v in raw_ckpt.items()}
            logger.info(f"[GiantGrid] Restored {len(cache)} items from checkpoint: {checkpoint_path}")
            print(f"--- [GiantGrid] Restored {len(cache)} items from checkpoint ---")
            return cache
        except Exception as e_ckpt:
            logger.warning(f"[GiantGrid] Could not load checkpoint {checkpoint_path}: {e_ckpt}")
            return {}

    def _click_tile_for_details(self, page, aid: int, ad_name: str, details_cache: Dict[int, Any], captcha_flag: List[bool]) -> bool:
        if not ad_name:
            return False
        try:
            loc = page.get_by_text(ad_name, exact=False).first
            if loc.count() <= 0:
                return False
            loc.scroll_into_view_if_needed(timeout=2000)
            time.sleep(random.uniform(0.15, 0.35))
            loc.click(timeout=3000)
            wait_start = time.time()
            while time.time() - wait_start < 3.5:
                if aid in details_cache or captcha_flag[0]:
                    break
                page.wait_for_timeout(150)
            try:
                page.keyboard.press("Escape")
                page.wait_for_timeout(250)
            except Exception:
                pass
            return True
        except Exception:
            return False

    def _fetch_details_via_api(self, page, store_id: str, cid: Any, aid: int, details_cache: Dict[int, Any], captcha_flag: List[bool]) -> bool:
        fetch_res = page.evaluate(
            """async (item) => {
                try {
                    const resp = await fetch(item.url, {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                            'Accept': 'application/json, text/plain, */*'
                        },
                        body: JSON.stringify(item.body)
                    });
                    if (resp.status === 200) {
                        const data = await resp.json();
                        return { products: data.products || [] };
                    }
                    if (resp.status === 403) {
                        return { captcha: true };
                    }
                } catch (e) {}
                return { products: [] };
            }""",
            {
                "url": f"https://giantfoodstores.com/api/v1.0/weekly/circular/users/2/{store_id}/ad/{cid}/details",
                "body": {
                    "query": {"start": 0, "size": 60, "loyaltyCardNumber": ""},
                    "includeAdInfo": False,
                    "enablePersonalization": True,
                    "preview": False,
                },
            },
        )
        if fetch_res and fetch_res.get("captcha"):
            captcha_flag[0] = True
        elif fetch_res is not None:
            details_cache[aid] = fetch_res.get("products") or []
        return True

    def _handle_details_captcha(self, page, t_idx: int, total: int, checkpoint_dir: str, checkpoint_path: str, details_cache: Dict[int, Any]) -> bool:
        """Handle DataDome restriction/403 during detail disambiguation; return True to abort loop."""
        self._save_checkpoint(checkpoint_dir, checkpoint_path, details_cache)
        if self._is_temporarily_restricted(page):
            logger.warning(f"[GiantGrid] DataDome 'Access temporarily restricted' at item {t_idx + 1}/{total}. Checkpoint saved ({len(details_cache)} items). Aborting cleanly.")
            print(f"\n--- [GiantGrid] DataDome temporary restriction hit at item {t_idx + 1}/{total}. Checkpoint saved ({len(details_cache)} items). Stopping cleanly. ---", flush=True)
            return True
        logger.warning(f"[GiantGrid] DataDome 403 detected at item {t_idx + 1}/{total}. Cooling down 20s before reload...")
        print(f"\n--- [GiantGrid] DataDome 403 detected at item {t_idx + 1}/{total}. Checkpoint saved ({len(details_cache)} items). Cooling down 20s... ---", flush=True)
        time.sleep(20.0)
        try:
            page.reload(wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(2500)
            page.bring_to_front()
        except Exception as e_reload:
            logger.warning(f"[GiantGrid] Page reload warning: {e_reload}")
        if not self._wait_for_captcha(page, timeout_sec=300):
            self._save_checkpoint(checkpoint_dir, checkpoint_path, details_cache)
            logger.warning(f"[GiantGrid] DataDome CAPTCHA not solved at item {t_idx + 1}/{total}. Aborting cleanly.")
            print(f"\n--- [GiantGrid] DataDome CAPTCHA timed out at item {t_idx + 1}/{total}. Checkpoint saved ({len(details_cache)} items). Stopping cleanly. ---", flush=True)
            return True
        time.sleep(random.uniform(2.5, 4.0))
        return False

    def _disambiguate_targets(
        self,
        page,
        targets: List[Tuple[int, Any, str]],
        store_id: str,
        checkpoint_dir: str,
        checkpoint_path: str,
        details_cache: Dict[int, List[Dict[str, Any]]],
    ) -> None:
        logger.info(f"Disambiguating {len(targets)} circular items via UI tile clicks (with paced API fallback)...")
        print(f"\n--- [GiantGrid] Disambiguating {len(targets)} circular items via UI tile clicks ---")
        cid_to_aid = {str(cid): aid for aid, cid, _ in targets}
        captcha_flag = [False]

        def on_detail_response(resp):
            if "/weekly/circular/users/2/" not in resp.url or "/details" not in resp.url:
                return
            m_cid = re.search(r"/ad/([^/]+)/details", resp.url)
            resp_aid = cid_to_aid.get(m_cid.group(1)) if m_cid else None
            if resp_aid is None:
                return
            if resp.status == 200:
                try:
                    details_cache[resp_aid] = resp.json().get("products") or []
                except Exception:
                    pass
            elif resp.status == 403:
                captcha_flag[0] = True

        page.on("response", on_detail_response)
        for t_idx, (aid, cid, ad_name) in enumerate(targets):
            if aid in details_cache:
                continue
            abort, clicked_ui = self._disambiguate_single_target(
                page, t_idx, len(targets), aid, cid, ad_name, store_id, checkpoint_dir, checkpoint_path, details_cache, captcha_flag
            )
            if abort or self._is_temporarily_restricted(page):
                break
            item_num = t_idx + 1
            if item_num % 10 == 0:
                self._save_checkpoint(checkpoint_dir, checkpoint_path, details_cache)
            pace_delay = random.uniform(1.6, 3.0) if clicked_ui else random.uniform(2.2, 4.0)
            if item_num % 10 == 0:
                pace_delay += random.uniform(2.5, 4.5)
            time.sleep(pace_delay)
            if item_num % 25 == 0 or item_num == len(targets):
                print(f"  [GiantGrid] Details progress: {item_num}/{len(targets)} circular items processed...")

    def _disambiguate_single_target(
        self, page, t_idx, total, aid, cid, ad_name, store_id, checkpoint_dir, checkpoint_path, details_cache, captcha_flag
    ) -> Tuple[bool, bool]:
        clicked_ui = False
        for _attempt in range(2):
            captcha_flag[0] = False
            clicked_ui = self._click_tile_for_details(page, aid, ad_name, details_cache, captcha_flag)
            if aid not in details_cache and not captcha_flag[0]:
                try:
                    self._fetch_details_via_api(page, store_id, cid, aid, details_cache, captcha_flag)
                except Exception as e_eval:
                    self._save_checkpoint(checkpoint_dir, checkpoint_path, details_cache)
                    logger.warning(f"[GiantGrid] Transient page.evaluate error at item {t_idx + 1}: {e_eval}")
                    time.sleep(random.uniform(1.5, 2.5))
                    continue
            if captcha_flag[0] or self._is_temporarily_restricted(page):
                if self._handle_details_captcha(page, t_idx, total, checkpoint_dir, checkpoint_path, details_cache):
                    return True, clicked_ui
                continue
            break
        return False, clicked_ui

    def fetch_circular_deals(
        self,
        grid_url: str = "https://giantfoodstores.com/savings/weekly-ad/grid-view",
        zip_code: str = _GIANT_ZIP,
        store_id_override: Optional[str] = None,
        disambiguate_all: bool = False,
    ) -> Tuple[FlyerMetadata, List[NormalizedDeal]]:
        """
        Launch persistent browser context, extract weekly circular items and resolve
        exact shelf prices and effective unit economics for all Buy X Get Y / bundle deals.
        """
        if sync_playwright is None:
            raise RuntimeError(
                "Playwright is not installed. Install with 'pip install playwright' and 'playwright install chromium'."
            )
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=self.user_data_dir,
                channel="chrome",
                headless=self.headless,
                ignore_https_errors=True,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--ignore-certificate-errors",
                    "--start-maximized",
                    "--window-position=0,0",
                ],
                viewport={"width": 1400, "height": 900},
            )
            page = context.pages[0] if context.pages else context.new_page()
            target_store_code = _GIANT_STORE_CODE if (zip_code == _GIANT_ZIP or store_id_override == _GIANT_STORE_ID) else None
            if target_store_code:
                self._pin_store_cookies(context, target_store_code)
                try:
                    page.add_init_script(f"""
                        try {{
                            window.localStorage.setItem('flipp-store-code_2901', '{target_store_code}');
                            window.localStorage.setItem('flipp-location_2901', JSON.stringify({{ storeCode: '{target_store_code}' }}));
                        }} catch(e) {{}}
                    """)
                except Exception as e_init:
                    logger.warning(f"Could not register initial store localStorage script: {e_init}")

            captured_ads_batches: List[Dict[str, Any]] = []
            ads_endpoint_url = ""

            def on_response(resp):
                nonlocal ads_endpoint_url
                if "/weekly/circular/users/2/" in resp.url and "/ads" in resp.url and resp.status == 200:
                    try:
                        captured_ads_batches.append(resp.json())
                        ads_endpoint_url = resp.url
                    except Exception:
                        pass

            page.on("response", on_response)
            logger.info(f"Navigating to Giant Grid View ({grid_url})...")
            page.goto(grid_url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(3000)
            if not self._wait_for_captcha(page) and not captured_ads_batches:
                return build_flyer_metadata(0, _GIANT_MERCHANT, zip_code, "", "", None), []

            if not captured_ads_batches:
                self._recover_from_app_error(context, page, target_store_code)
            if target_store_code:
                self._ensure_lewisburg_store_selected(page, zip_code)

            for _ in range(12):
                try:
                    page.evaluate("window.scrollBy(0, 3000)")
                except Exception:
                    page.wait_for_timeout(1500)
                page.wait_for_timeout(1000)

            ads_list, flyer_id, valid_from, valid_to, thumbnail_url = merge_ads_batches(captured_ads_batches)
            m_store = re.search(r"/users/2/(\d+)/ads", ads_endpoint_url) if ads_endpoint_url else None
            store_id = store_id_override or (m_store.group(1) if m_store else _GIANT_STORE_ID)
            flyer_meta = build_flyer_metadata(flyer_id, _GIANT_MERCHANT, zip_code, valid_from, valid_to, thumbnail_url)
            logger.info(f"Found {len(ads_list)} circular items from Giant (Flyer ID: {flyer_id}, Store: {store_id})")

            flipp_page_map = load_flipp_page_map(zip_code)
            start_date_str = str(valid_from).split("T")[0] if valid_from else "2026-10-02"
            end_date_str = str(valid_to).split("T")[0] if valid_to else "2026-10-08"
            checkpoint_dir = os.path.dirname(self.user_data_dir)
            checkpoint_path = os.path.join(
                checkpoint_dir,
                f"giant_details_checkpoint_{flyer_id}_{start_date_str}_{end_date_str}.json",
            )
            details_cache = self._load_details_checkpoint(checkpoint_path)
            targets = self._select_disambiguation_targets(ads_list, details_cache, disambiguate_all)
            if targets:
                self._disambiguate_targets(page, targets, store_id, checkpoint_dir, checkpoint_path, details_cache)
            self._save_checkpoint(checkpoint_dir, checkpoint_path, details_cache)

            normalized_deals = normalize_grid_ads(ads_list, details_cache, flipp_page_map, flyer_id, self.normalizer)
            context.close()
            return flyer_meta, normalized_deals
