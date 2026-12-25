"""Browser session, DataDome detection, checkpoint IO, and disambiguation selection for GiantGridFetcher."""

import json
import logging
import os
import re
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

from contracts.promo_types import PromoType
from .promo_extractor import PromoExtractor

logger = logging.getLogger(__name__)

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


def detect_captcha(page) -> Optional[str]:
    """Return a human-readable reason if a DataDome challenge is visible, else None."""
    try:
        current_url = page.url.lower()
        if "captcha-delivery" in current_url or "datadome.co" in current_url:
            return f"url={page.url}"

        title = page.title().lower()
        if "datadome" in title or "robot or human" in title or "security check" in title:
            return f"title={page.title()!r}"

        el = page.query_selector("iframe[src*='captcha-delivery'], iframe[src*='datadome']")
        if el and el.is_visible():
            box = el.bounding_box()
            if box and box["width"] > 50 and box["height"] > 50:
                return f"iframe={el.get_attribute('src')} ({int(box['width'])}x{int(box['height'])})"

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


def wait_for_captcha(page, *, headless: bool, user_data_dir: str, timeout_sec: int = 300) -> bool:
    """Check if DataDome CAPTCHA is visually present; if so, wait for user to solve it."""
    reason = detect_captcha(page)
    if not reason:
        return True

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

    if headless and sys.platform.startswith("win"):
        try:
            import subprocess
            ps_script = (
                f'$action = New-ScheduledTaskAction -Execute "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe" '
                f'-Argument \'--user-data-dir="{user_data_dir}" {page.url}\'; '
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
        if not detect_captcha(page):
            print("--- [GiantGrid] CAPTCHA resolved! Continuing sync... ---\n")
            time.sleep(1.5)
            return True

    logger.warning("Timed out waiting for DataDome CAPTCHA to be solved.")
    return False


def pin_store_cookies(context, target_store_code: Optional[str]) -> None:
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


def save_checkpoint(checkpoint_dir: str, checkpoint_path: str, details_cache: Dict[int, Any]) -> None:
    """Persist captured ad detail products to the local JSON checkpoint."""
    if not details_cache:
        return
    try:
        os.makedirs(checkpoint_dir, exist_ok=True)
        with open(checkpoint_path, "w", encoding="utf-8") as cf:
            json.dump({str(k): v for k, v in details_cache.items()}, cf)
    except Exception as e_save:
        logger.warning(f"[GiantGrid] Could not save checkpoint: {e_save}")


def is_temporarily_restricted(page) -> bool:
    """Return True if the page shows a temporary bot/rate restriction banner."""
    try:
        return bool(page.evaluate("""() => {
            const txt = (document.body ? document.body.innerText : '').toLowerCase();
            return txt.includes('access temporarily restricted') || txt.includes('temporarily restricted');
        }"""))
    except Exception:
        return False


def select_disambiguation_targets(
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
            or (p_inf and p_inf.promo_type == PromoType.MUST_BUY.value)
        )
        if (
            (dp is None or dp == "")
            or (p_inf and p_inf.promo_type in (PromoType.BOGO.value, PromoType.PERCENT_OFF.value, PromoType.DOLLAR_OFF.value))
            or is_multi
        ):
            targets.append((aid, cid, nm))
    return targets
