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

from .fetcher import FlyerMetadata, FlyerItem
from .normalizer.models import NormalizedDeal
from .normalizer.units import extract_unit_info, is_per_lb_advertised_price, recalc_unit_price
from .normalizer.categories import infer_category, infer_department
from .normalizer.cleaner import normalize_text, clean_sales_notes
from .normalizer.normalizer import ProductNormalizer
from .promo_extractor import PromoExtractor, PromoInfo
from .stores import resolve_store

logger = logging.getLogger(__name__)
_GIANT_STORE = resolve_store("giant") or {}
_GIANT_ZIP = _GIANT_STORE.get("zip", "17837")
_GIANT_MERCHANT = _GIANT_STORE.get("merchant", "Giant Food Stores")
_GIANT_STORE_ID = _GIANT_STORE.get("store_id", "50000262")
_GIANT_STORE_CODE = _GIANT_STORE.get("store_code", "6332")

# Fallback print-circular page numbers for extended online grid items by department.
DEPT_PAGE_MAP: Dict[str, int] = {
    "Produce": 12,
    "Meat & Seafood": 4,
    "Deli": 17,
    "Bakery": 2,
    "Dairy": 13,
    "Frozen": 14,
    "Pantry": 15,
    "Beverages": 11,
    "Snacks & Candy": 15,
    "Canned Goods": 15,
    "Personal Care": 19,
    "Health": 19,
    "Household": 20,
    "Pet Care": 19,
    "Baby": 23,
    "General Merchandise": 22,
}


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
        def detect_captcha() -> Optional[str]:
            try:
                # 1. Check if the page itself was redirected to a challenge page
                current_url = page.url.lower()
                if "captcha-delivery" in current_url or "datadome.co" in current_url:
                    return f"url={page.url}"

                # 2. Check title for human verification challenge
                title = page.title().lower()
                if "datadome" in title or "robot or human" in title or "security check" in title:
                    return f"title={page.title()!r}"

                # 3. Check for explicitly visible DataDome CAPTCHA iframes (avoid broad 'captcha' match on unrelated widgets)
                el = page.query_selector("iframe[src*='captcha-delivery'], iframe[src*='datadome']")
                if el and el.is_visible():
                    box = el.bounding_box()
                    if box and box["width"] > 50 and box["height"] > 50:
                        return f"iframe={el.get_attribute('src')} ({int(box['width'])}x{int(box['height'])})"

                # 4. Check if any DataDome child frame element is visually displayed (width/height > 50)
                for f in page.frames:
                    if ("captcha-delivery" in f.url or "datadome" in f.url) and f != page.main_frame:
                        try:
                            f_el = f.frame_element()
                            if f_el and f_el.is_visible():
                                box = f_el.bounding_box()
                                if box and box["width"] > 50 and box["height"] > 50:
                                    return f"frame={f.url} ({int(box['width'])}x{int(box['height'])})"
                        except Exception:
                            pass
            except Exception:
                pass
            return None

        reason = detect_captcha()
        if not reason:
            return True

        # t=bv in DataDome's captcha-delivery URL is a hard block ("Access temporarily restricted"), not a solvable puzzle
        if "t=bv" in reason.lower():
            logger.warning("=" * 60)
            logger.warning(f"DataDome hard block (t=bv / temporary restriction) detected ({reason}). Aborting immediately.")
            logger.warning("=" * 60)
            print(f"\n--- [GiantGrid] DataDome temporary restriction (t=bv) detected ({reason}). Aborting without waiting. ---")
            return False

        logger.warning("=" * 60)
        logger.warning(f"DataDome challenge detected on Giant Food Stores ({reason}).")
        logger.warning(f"Please solve the puzzle in the Chrome browser window (timeout: {timeout_sec}s).")
        logger.warning("=" * 60)
        print(f"\n--- [GiantGrid] DataDome challenge detected ({reason}). Waiting up to {timeout_sec}s... ---")

        try:
            page.bring_to_front()
        except Exception:
            pass

        if self.headless and sys.platform.startswith("win"):
            try:
                import subprocess
                ps_script = (
                    f'$action = New-ScheduledTaskAction -Execute "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe" '
                    f'-Argument \'--user-data-dir="{self.user_data_dir}" {page.url}\'; '
                    f'$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries; '
                    f'Register-ScheduledTask -TaskName "GiantAdWindow" -Action $action -Settings $settings -Force; '
                    f'Start-ScheduledTask -TaskName "GiantAdWindow"'
                )
                subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], capture_output=True, timeout=10)
                logger.info("[GiantGrid] Popped open interactive Chrome window via Windows Task Scheduler.")
            except Exception as e_pop:
                logger.warning(f"[GiantGrid] Could not pop window via Task Scheduler: {e_pop}")

        start_time = time.time()
        while time.time() - start_time < timeout_sec:
            time.sleep(1.5)
            if not detect_captcha():
                print("--- [GiantGrid] CAPTCHA resolved! Continuing sync... ---\n")
                time.sleep(1.5)
                return True

        logger.warning("Timed out waiting for DataDome CAPTCHA to be solved.")
        return False

    @staticmethod
    def _pin_store_cookies(context, target_store_code: Optional[str]) -> None:
        """Pin store cookies for the given Giant store code if provided."""
        if not target_store_code:
            return
        try:
            context.add_cookies([
                {"name": "flipp-store-code_2901", "value": target_store_code, "domain": ".giantfoodstores.com", "path": "/"},
                {"name": "flipp-store-code_2901", "value": target_store_code, "domain": "giantfoodstores.com", "path": "/"},
            ])
        except Exception as e_cookie:
            logger.warning(f"Could not inject initial store cookies: {e_cookie}")

    @staticmethod
    def _save_checkpoint(checkpoint_dir: str, checkpoint_path: str, details_cache: Dict[int, Any]) -> None:
        """Persist captured ad detail products to the local JSON checkpoint."""
        if not details_cache:
            return
        try:
            os.makedirs(checkpoint_dir, exist_ok=True)
            with open(checkpoint_path, "w", encoding="utf-8") as cf:
                json.dump({str(k): v for k, v in details_cache.items()}, cf)
        except Exception as e_save:
            logger.warning(f"[GiantGrid] Could not save checkpoint: {e_save}")

    @staticmethod
    def _is_temporarily_restricted(page) -> bool:
        """Return True if the page shows a temporary bot/rate restriction banner."""
        try:
            return bool(page.evaluate("""() => {
                const txt = (document.body ? document.body.innerText : '').toLowerCase();
                return txt.includes('access temporarily restricted') || txt.includes('temporarily restricted');
            }"""))
        except Exception:
            return False

    @staticmethod
    def _select_disambiguation_targets(
        ads_list: List[Dict[str, Any]],
        details_cache: Dict[int, Any],
        disambiguate_all: bool,
    ) -> List[Tuple[int, Any, str]]:
        """Select circular items that require detail-endpoint disambiguation."""
        targets: List[Tuple[int, Any, str]] = []
        for item in ads_list:
            cid = item.get("circularId")
            aid = int(item.get("id") or 0)
            nm = (item.get("name") or "").strip()
            if not cid or not aid or aid in details_cache:
                continue
            if disambiguate_all:
                targets.append((aid, cid, nm))
                continue
            s_txt = (item.get("salesText") or "").strip()
            ds = (item.get("description") or "").strip()
            dp = item.get("price")
            try:
                dp_val = float(dp) if dp is not None and dp != "" else None
            except (ValueError, TypeError):
                dp_val = None
            p_inf = PromoExtractor.extract_promo(s_txt, [nm, ds], price=dp_val)
            is_multi = bool(
                re.search(r"\b(?:or|varieties|select|assorted|mix\s*&\s*match)\b", f"{nm} {ds}", re.IGNORECASE)
                or (p_inf and p_inf.promo_type in ("must_buy", "quantity_threshold", "mix_and_match"))
            )
            if (dp is None or dp == "") or (p_inf and p_inf.promo_type in ("bogo", "percent_off", "dollar_off")) or is_multi:
                targets.append((aid, cid, nm))
        return targets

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

            # Ensure Lewisburg store cookies and localStorage are pinned if targeting Lewisburg
            target_store_code = _GIANT_STORE_CODE if (zip_code == _GIANT_ZIP or store_id_override == _GIANT_STORE_ID) else None

            def _pin_store_cookies() -> None:
                self._pin_store_cookies(context, target_store_code)

            if target_store_code:
                _pin_store_cookies()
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
            ads_endpoint_url: str = ""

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
                return (
                    FlyerMetadata(
                        id=0,
                        merchant=_GIANT_MERCHANT,
                        merchant_id=2901,
                        name="Giant Weekly Ad (Grid View)",
                        postal_code=zip_code,
                        valid_from="",
                        valid_to="",
                    ),
                    [],
                )

            # Recover automatically if stale cookies/storage/caches trigger Giant's "Something went wrong" modal
            if not captured_ads_batches:
                try:
                    has_app_error = page.evaluate("""() => {
                        const txt = document.body ? document.body.innerText.toLowerCase() : '';
                        return txt.includes('something went wrong');
                    }""")
                    if has_app_error:
                        print("--- [GiantGrid] Detected 'Something went wrong' error state; clearing Flipp site data and reloading... ---")
                        # Preserve datadome trust cookies; only clear Flipp/store state
                        kept_cookies = [
                            c for c in context.cookies()
                            if "datadome" in (c.get("name") or "").lower()
                        ]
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
                        _pin_store_cookies()
                        page.reload(wait_until="domcontentloaded", timeout=30000)
                        page.wait_for_timeout(4000)
                        self._wait_for_captcha(page)
                except Exception as e_recover:
                    logger.warning(f"[GiantGrid] Site-data recovery attempt failed: {e_recover}")

            # Automated store verification and switcher if wrong store displayed
            if target_store_code:
                try:
                    is_lewisburg = page.evaluate("""() => {
                        const txt = document.body ? document.body.innerText : '';
                        return /lewisburg|17837/i.test(txt);
                    }""")
                    if not is_lewisburg:
                        switcher_btn = page.query_selector("#weekly-ad_store-change, button:has-text('Change Store'), a:has-text('Change Store')")
                        if switcher_btn:
                            logger.info("[GiantGrid] Lewisburg not confirmed on page. Opening 'Change Store' modal...")
                            print(f"\n--- [GiantGrid] Lewisburg not active on page. Clicking 'Change Store' to select {zip_code}... ---")
                            switcher_btn.click()
                            page.wait_for_selector("#search-zip-code", timeout=8000)
                            page.fill("#search-zip-code", zip_code)
                            page.wait_for_timeout(500)
                            # Click Find button (#search-location)
                            find_btn = page.query_selector("#search-location, button:has-text('Find')")
                            if find_btn:
                                find_btn.click()
                            else:
                                page.press("#search-zip-code", "Enter")
                            page.wait_for_timeout(2500)
                            # Click Lewisburg Store Select button (#location-block-button-6332)
                            select_btn = page.query_selector("#location-block-button-6332, .pdl-location_select-btn, button:has-text('Select')")
                            if select_btn:
                                select_btn.click()
                                page.wait_for_timeout(2000)
                                print("--- [GiantGrid] Successfully selected Lewisburg store (#6332) in UI! ---")

                                # Dismiss post-selection confirmation dialog ("Continue Shopping" or "X" / Escape)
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

            # Scroll through page to load all lazy-loaded paginated batches (typically 6 batches = ~354 items)
            for _ in range(12):
                try:
                    page.evaluate("window.scrollBy(0, 3000)")
                except Exception:
                    page.wait_for_timeout(1500)
                page.wait_for_timeout(1000)

            # Combine and deduplicate all ads across batches
            all_ads_map: Dict[int, Dict[str, Any]] = {}
            valid_from = "2026-10-02"
            valid_to = "2026-10-08"
            flyer_id = 8159694
            thumbnail_url = None

            for b in captured_ads_batches:
                if b.get("adsStartDate"):
                    valid_from = b.get("adsStartDate")
                if b.get("adsEndDate"):
                    valid_to = b.get("adsEndDate")
                if b.get("flyerRunId"):
                    flyer_id = int(b.get("flyerRunId"))
                if b.get("thumbnailImageUrl"):
                    thumbnail_url = b.get("thumbnailImageUrl")
                for a in b.get("ads", []):
                    if a.get("id"):
                        all_ads_map[a["id"]] = a

            ads_list = list(all_ads_map.values())

            # Extract Store ID from endpoint or default
            store_id = store_id_override
            if not store_id and ads_endpoint_url:
                m_store = re.search(r"/users/2/(\d+)/ads", ads_endpoint_url)
                if m_store:
                    store_id = m_store.group(1)
            if not store_id:
                store_id = _GIANT_STORE_ID  # Lewisburg default store ID

            # Extract clean date YYYY-MM-DD
            start_date_str = str(valid_from).split("T")[0] if valid_from else "2026-10-02"
            end_date_str = str(valid_to).split("T")[0] if valid_to else "2026-10-08"

            flyer_meta = FlyerMetadata(
                id=flyer_id,
                merchant=_GIANT_MERCHANT,
                merchant_id=2,
                name="Giant Weekly Ad (Grid View)",
                postal_code=zip_code,
                valid_from=f"{start_date_str}T00:00:00-04:00",
                valid_to=f"{end_date_str}T23:59:59-04:00",
                thumbnail_url=thumbnail_url,
            )

            logger.info(f"Found {len(ads_list)} circular items from Giant (Flyer ID: {flyer_id}, Store: {store_id})")

            # Build page map from Flipp circular if available
            flipp_page_map: Dict[str, Tuple[int, bool]] = {}
            try:
                from .fetcher import FlippAdFetcher
                flipp_fetcher = FlippAdFetcher()
                flipp_flyers = flipp_fetcher.get_flyers_for_zip(postal_code=zip_code, merchant_filter="Giant")
                if flipp_flyers:
                    for ff in flipp_flyers:
                        _, f_items = flipp_fetcher.get_flyer_pages_and_items(ff.id)
                        for fi in f_items:
                            if fi.name:
                                flipp_page_map[fi.name.lower().strip()] = (fi.page_number, fi.is_front_page)
                logger.info(f"Loaded {len(flipp_page_map)} page mappings from Flipp circular.")
            except Exception as e:
                logger.warning(f"Could not load Flipp page map: {e}")

            # In-page details API enrichment: resolve individual product SKUs, exact brands, sizes, and shelf prices
            details_cache: Dict[int, List[Dict[str, Any]]] = {}
            checkpoint_dir = os.path.dirname(self.user_data_dir)
            checkpoint_path = os.path.join(
                checkpoint_dir,
                f"giant_details_checkpoint_{flyer_id}_{start_date_str}_{end_date_str}.json",
            )
            if os.path.exists(checkpoint_path):
                try:
                    with open(checkpoint_path, "r", encoding="utf-8") as cf:
                        raw_ckpt = json.load(cf)
                    details_cache = {int(k): v for k, v in raw_ckpt.items()}
                    logger.info(f"[GiantGrid] Restored {len(details_cache)} items from checkpoint: {checkpoint_path}")
                    print(f"--- [GiantGrid] Restored {len(details_cache)} items from checkpoint ---")
                except Exception as e_ckpt:
                    logger.warning(f"[GiantGrid] Could not load checkpoint {checkpoint_path}: {e_ckpt}")

            def _save_checkpoint() -> None:
                self._save_checkpoint(checkpoint_dir, checkpoint_path, details_cache)

            targets = self._select_disambiguation_targets(ads_list, details_cache, disambiguate_all)

            if targets:
                logger.info(f"Disambiguating {len(targets)} circular items via UI tile clicks (with paced API fallback)...")
                print(f"\n--- [GiantGrid] Disambiguating {len(targets)} circular items via UI tile clicks ---")

                cid_to_aid = {str(cid): aid for aid, cid, _ in targets}
                captcha_hit = False

                def on_detail_response(resp):
                    nonlocal captcha_hit
                    if "/weekly/circular/users/2/" in resp.url and "/details" in resp.url:
                        m_cid = re.search(r"/ad/([^/]+)/details", resp.url)
                        if not m_cid:
                            return
                        resp_cid = m_cid.group(1)
                        resp_aid = cid_to_aid.get(resp_cid)
                        if resp_aid is None:
                            return
                        if resp.status == 200:
                            try:
                                data = resp.json()
                                details_cache[resp_aid] = data.get("products") or []
                            except Exception:
                                pass
                        elif resp.status == 403:
                            captcha_hit = True

                page.on("response", on_detail_response)

                def _is_temporarily_restricted() -> bool:
                    return self._is_temporarily_restricted(page)

                abort_details = False
                for t_idx, (aid, cid, ad_name) in enumerate(targets):
                    if aid in details_cache:
                        continue

                    for _attempt in range(2):
                        captcha_hit = False
                        clicked_ui = False

                        # 1. Prefer real UI tile click so DataDome receives genuine pointer/click telemetry
                        if ad_name:
                            try:
                                loc = page.get_by_text(ad_name, exact=False).first
                                if loc.count() > 0:
                                    loc.scroll_into_view_if_needed(timeout=2000)
                                    time.sleep(random.uniform(0.15, 0.35))
                                    loc.click(timeout=3000)
                                    clicked_ui = True
                                    # Wait briefly for the UI's own /details response
                                    wait_start = time.time()
                                    while time.time() - wait_start < 3.5:
                                        if aid in details_cache or captcha_hit:
                                            break
                                        page.wait_for_timeout(150)
                                    try:
                                        page.keyboard.press("Escape")
                                        page.wait_for_timeout(250)
                                    except Exception:
                                        pass
                            except Exception:
                                pass

                        # 2. Fallback to single in-page fetch if tile wasn't rendered/matched in DOM
                        if aid not in details_cache and not captcha_hit:
                            try:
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
                                    captcha_hit = True
                                elif fetch_res is not None:
                                    details_cache[aid] = fetch_res.get("products") or []
                            except Exception as e_eval:
                                _save_checkpoint()
                                logger.warning(f"[GiantGrid] Transient page.evaluate error at item {t_idx + 1}: {e_eval}")
                                time.sleep(random.uniform(1.5, 2.5))
                                continue

                        if captcha_hit or _is_temporarily_restricted():
                            _save_checkpoint()
                            if _is_temporarily_restricted():
                                logger.warning(f"[GiantGrid] DataDome 'Access temporarily restricted' at item {t_idx + 1}/{len(targets)}. Checkpoint saved ({len(details_cache)} items). Aborting details fetch cleanly to avoid extending cooldown.")
                                print(f"\n--- [GiantGrid] DataDome temporary restriction hit at item {t_idx + 1}/{len(targets)}. Checkpoint saved ({len(details_cache)} items). Stopping cleanly. ---", flush=True)
                                abort_details = True
                                break
                            logger.warning(f"[GiantGrid] DataDome 403 detected at item {t_idx + 1}/{len(targets)}. Checkpoint saved ({len(details_cache)} items). Cooling down 20s before reload...")
                            print(f"\n--- [GiantGrid] DataDome 403 detected at item {t_idx + 1}/{len(targets)}. Checkpoint saved ({len(details_cache)} items). Cooling down 20s... ---", flush=True)
                            time.sleep(20.0)
                            try:
                                page.reload(wait_until="domcontentloaded", timeout=30000)
                                page.wait_for_timeout(2500)
                                page.bring_to_front()
                            except Exception as e_reload:
                                logger.warning(f"[GiantGrid] Page reload warning: {e_reload}")
                            solved = self._wait_for_captcha(page, timeout_sec=300)
                            if not solved:
                                _save_checkpoint()
                                logger.warning(f"[GiantGrid] DataDome CAPTCHA not solved at item {t_idx + 1}/{len(targets)}. Checkpoint saved ({len(details_cache)} items). Aborting details fetch cleanly.")
                                print(f"\n--- [GiantGrid] DataDome CAPTCHA timed out at item {t_idx + 1}/{len(targets)}. Checkpoint saved ({len(details_cache)} items). Stopping cleanly. ---", flush=True)
                                abort_details = True
                                break
                            time.sleep(random.uniform(2.5, 4.0))
                            continue

                        break

                    if abort_details or _is_temporarily_restricted():
                        break

                    # Periodic checkpoint & human-like pacing between items
                    item_num = t_idx + 1
                    if item_num % 10 == 0:
                        _save_checkpoint()
                    pace_delay = random.uniform(1.6, 3.0) if clicked_ui else random.uniform(2.2, 4.0)
                    if item_num % 10 == 0:
                        pace_delay += random.uniform(2.5, 4.5)
                    time.sleep(pace_delay)

                    if item_num % 25 == 0 or item_num == len(targets):
                        print(f"  [GiantGrid] Details progress: {item_num}/{len(targets)} circular items processed...")

            # Persist details_cache for this flyer_id so re-runs / re-normalizations don't re-hit the API
            _save_checkpoint()

            normalized_deals: List[NormalizedDeal] = []

            for idx, item in enumerate(ads_list):
                ad_id = int(item.get("id") or (idx + 1))
                name = (item.get("name") or "").strip()
                desc = (item.get("description") or "").strip()
                sales_text = (item.get("salesText") or "").strip()
                direct_price = item.get("price")
                category_name = item.get("categories", [{}])[0].get("name") if item.get("categories") else None
                images = item.get("images", {})
                image_url = images.get("medium") or images.get("small")

                # Resolve true flyer page number via Flipp circular page map.
                # 1. Exact match on lowercased ad name.
                # 2. Flipp key is a meaningful substring of the grid name (key must be >12 chars to avoid
                #    short-key false positives like "Our Brand" matching unrelated items).
                # 3. Grid name is a meaningful substring of the Flipp key (same length guard).
                pg_info = flipp_page_map.get(name.lower())
                if not pg_info:
                    name_l = name.lower()
                    for fk, fv in flipp_page_map.items():
                        if len(fk) > 12 and fk in name_l:
                            pg_info = fv
                            break
                        if len(name_l) > 12 and name_l in fk:
                            pg_info = fv
                            break

                if pg_info:
                    page_num = pg_info[0]
                    is_front = pg_info[1]
                else:
                    # Extended online grid item not in print circular: resolve by category / keyword
                    combined_tag = f"{name} {desc} {category_name or ''}".lower()
                    inferred_dept = infer_department(combined_tag)
                    page_num = DEPT_PAGE_MAP.get(inferred_dept, 15) if inferred_dept else 15
                    is_front = False

                # Extract promotional information via centralized PromoExtractor
                try:
                    dp_val = float(direct_price) if direct_price is not None and direct_price != "" else None
                except (ValueError, TypeError):
                    dp_val = None
                promo_info = PromoExtractor.extract_promo(sales_text, [name, desc], price=dp_val)

                # Check if we have disambiguated products from details API
                products = details_cache.get(ad_id, [])
                clean_parent_name = clean_sales_notes(normalize_text(name)) or normalize_text(name)
                parent_cat = infer_category(clean_parent_name) or category_name

                if products:
                    for p_idx, prod in enumerate(products):
                        raw_pname = (prod.get("name") or name).strip()
                        prod_name = clean_sales_notes(normalize_text(raw_pname)) or normalize_text(raw_pname)
                        prod_brand = prod.get("brand")
                        reg_price = prod.get("regularPrice") or prod.get("price") or 0.0
                        size_str = prod.get("size", "")
                        
                        # Parse unit size via centralized UnitNormalizer
                        unit_size, unit_type = extract_unit_info(size_str) if size_str else (None, None)

                        # Calculate effective price via centralized PromoExtractor
                        effective_price = None
                        if promo_info:
                            effective_price = PromoExtractor.calculate_effective_price(promo_info, base_price=reg_price)
                        
                        if effective_price is None:
                            if direct_price is not None and direct_price != "":
                                effective_price = float(direct_price)
                            elif prod.get("price") and prod.get("price") != reg_price:
                                effective_price = float(prod.get("price"))
                            elif reg_price > 0 and promo_info and promo_info.promo_type == "bogo":
                                buy_qty = promo_info.buy_qty or 1
                                free_qty = promo_info.free_qty or 1
                                total_qty = promo_info.qualifying_qty or (buy_qty + free_qty)
                                effective_price = round((buy_qty * reg_price) / total_qty, 2)
                            elif reg_price > 0:
                                effective_price = float(reg_price)

                        is_per_lb = (
                            is_per_lb_advertised_price(sales_text)
                            and not (promo_info and promo_info.promo_type == "points")
                            and (unit_type == "lb" or unit_size is None)
                        )
                        if is_per_lb and effective_price is not None:
                            unit_size = 1.0
                            unit_type = "lb"
                            unit_price = round(effective_price, 4)
                        else:
                            unit_price = recalc_unit_price(effective_price, unit_size)

                        # Disambiguate canonical_name with package size when not already embedded (prevents 2L vs 12pk collisions)
                        if unit_size and unit_type and not is_per_lb:
                            existing_sz, _ = extract_unit_info(prod_name)
                            if existing_sz is None:
                                sz_num = int(unit_size) if unit_size == int(unit_size) else unit_size
                                prod_name = f"{prod_name} {sz_num} {unit_type}"

                        prod_img = prod.get("image", {}).get("large") or image_url
                        deal_id = int(f"{ad_id}{p_idx}")
                        p_type = promo_info.promo_type if promo_info else "standard"
                        p_detail = promo_info.promo_detail if promo_info else sales_text
                        q_qty = promo_info.qualifying_qty if promo_info else 1

                        cat = parent_cat or infer_category(prod_name) or prod.get("rootCatName")

                        normalized_deals.append(
                            NormalizedDeal(
                                raw_deal_id=deal_id,
                                flyer_id=flyer_id,
                                page_number=page_num,
                                is_front_page=is_front,
                                canonical_name=prod_name,
                                brand=prod_brand,
                                advertised_price=effective_price,
                                unit_size=unit_size,
                                unit_type=unit_type,
                                unit_price=unit_price,
                                raw_title=f"{prod_name} - {sales_text}",
                                image_url=prod_img,
                                promo_type=p_type,
                                is_trusted=True,
                                source_type="giant_grid_api",
                                category=cat,
                                promo_detail=p_detail,
                                qualifying_qty=q_qty,
                                base_price=reg_price if reg_price > 0 else None,
                                ad_title=clean_parent_name,
                            )
                        )
                    continue

                # Standard or priced bundle deals: Route through ProductNormalizer for disaggregation,
                # unit detection, coordinate expansion, and category inference.
                clean_item_name = normalize_text(name)
                adv_price = float(direct_price) if (direct_price is not None and direct_price != "") else None
                if promo_info:
                    eff_price = PromoExtractor.calculate_effective_price(promo_info, base_price=adv_price)
                    if eff_price is not None:
                        adv_price = eff_price
                if adv_price is None and sales_text:
                    m = re.search(r"\$(\d+(?:\.\d{2})?)", sales_text)
                    if m:
                        adv_price = float(m.group(1))

                if adv_price is not None and adv_price > 150.0:
                    adv_price = None

                flyer_item = FlyerItem(
                    id=ad_id,
                    flyer_id=flyer_id,
                    name=clean_item_name,
                    price=adv_price,
                    original_price=None,
                    pre_price_text=sales_text,
                    post_price_text=desc,
                    description=desc,
                    brand=item.get("brand"),
                    page_number=page_num,
                    is_front_page=is_front,
                    cutout_image_url=image_url,
                    clean_image_url=image_url,
                )

                norm_items = self.normalizer.disaggregate_and_normalize(flyer_item)
                for norm_item in norm_items:
                    norm_item.source_type = "giant_grid_api"
                    norm_item.is_trusted = True
                    norm_item.ad_title = clean_item_name
                    if not norm_item.category and category_name:
                        norm_item.category = category_name
                    normalized_deals.append(norm_item)

            context.close()
            return flyer_meta, normalized_deals
