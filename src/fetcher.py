"""
Flipp API circular fetcher and coordinate parser.
"""

from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any, Set
import urllib.request
import urllib.error
import json
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"


@dataclass
class FlyerMetadata:
    id: int
    merchant: str
    merchant_id: int
    name: str
    postal_code: str
    valid_from: str
    valid_to: str
    available_from: Optional[str] = None
    available_to: Optional[str] = None
    width: float = 0.0
    height: float = 0.0
    thumbnail_url: Optional[str] = None


@dataclass
class FlyerPage:
    id: int
    page_number: int
    name: str
    left: float
    right: float
    top: float
    bottom: float


@dataclass
class FlyerItem:
    id: int
    flyer_id: int
    name: str
    price: Optional[float]
    original_price: Optional[float]
    pre_price_text: Optional[str]
    post_price_text: Optional[str]
    description: Optional[str]
    brand: Optional[str]
    page_number: int
    is_front_page: bool
    cutout_image_url: Optional[str]
    clean_image_url: Optional[str]
    left: float = 0.0
    right: float = 0.0
    top: float = 0.0
    bottom: float = 0.0
    raw_payload: Dict[str, Any] = field(default_factory=dict)


class FlippAdFetcher:
    """Client for querying Flipp's public flyer and item API endpoints."""

    BASE_URL = "https://backflipp.wishabi.com/flipp"

    def __init__(self, timeout: int = 30, user_agent: str = USER_AGENT):
        self.timeout = timeout
        self.user_agent = user_agent

    def _get_json(self, endpoint_url: str, retries: int = 3, backoff_sec: float = 2.0, log_warnings: bool = True) -> Dict[str, Any]:
        last_err = None
        for attempt in range(retries):
            req = urllib.request.Request(
                endpoint_url,
                headers={"User-Agent": self.user_agent, "Accept": "application/json"},
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    raw_bytes = resp.read()
                    return json.loads(raw_bytes.decode("utf-8"))
            except urllib.error.HTTPError as e:
                last_err = e
                if log_warnings:
                    logger.warning(f"HTTP error {e.code} querying {endpoint_url} (attempt {attempt + 1}/{retries}): {e.reason}")
                else:
                    logger.debug(f"HTTP error {e.code} querying {endpoint_url} (attempt {attempt + 1}/{retries}): {e.reason}")
                if attempt < retries - 1 and e.code in (500, 502, 503, 504, 429):
                    import time
                    time.sleep(backoff_sec * (attempt + 1))
                    continue
                raise
            except Exception as e:
                last_err = e
                if log_warnings:
                    logger.warning(f"Error querying {endpoint_url} (attempt {attempt + 1}/{retries}): {e}")
                else:
                    logger.debug(f"Error querying {endpoint_url} (attempt {attempt + 1}/{retries}): {e}")
                if attempt < retries - 1:
                    import time
                    time.sleep(backoff_sec * (attempt + 1))
                    continue
                raise
        if last_err:
            raise last_err

    def get_flyers_for_zip(
        self, postal_code: str, merchant_filter: Optional[str] = None, locale: str = "en-us"
    ) -> List[FlyerMetadata]:
        """Fetch all active circulars for a postal code, optionally filtering by merchant."""
        url = f"{self.BASE_URL}/flyers?postal_code={postal_code}&locale={locale}"
        data = self._get_json(url)
        raw_flyers = data.get("flyers", [])

        results: List[FlyerMetadata] = []
        for f in raw_flyers:
            merchant_name = f.get("merchant", "")
            if merchant_filter and merchant_filter.lower() not in merchant_name.lower():
                continue

            results.append(
                FlyerMetadata(
                    id=f["id"],
                    merchant=merchant_name,
                    merchant_id=f.get("merchant_id", 0),
                    name=f.get("name", "Weekly Ad"),
                    postal_code=str(f.get("postal_code", postal_code)),
                    valid_from=f.get("valid_from", ""),
                    valid_to=f.get("valid_to", ""),
                    available_from=f.get("available_from"),
                    available_to=f.get("available_to"),
                    width=float(f.get("width", 0.0)),
                    height=float(f.get("height", 0.0)),
                    thumbnail_url=f.get("thumbnail_url"),
                )
            )
        return results

    @classmethod
    def _detect_front_page_numbers(cls, pages: List[FlyerPage], page_items_map: Dict[int, list]) -> Set[int]:
        """
        Detect the front page numbers of the weekly circular, supporting both standard
        single-cover ads and hybrid supermarket circulars with a 2-page grocery insert wrap.
        When a high-value grocery insert cover (Page 1) precedes the primary weekly cover (Page 3),
        both {1, 3} are returned so that doorbuster insert deals are included by default.
        """
        if not pages:
            return {1}

        thematic_keywords = {
            # Halloween & seasonal confectionery / novelty / gifts
            "halloween", "trick or treat", "trick-or-treat", "candy bag", "snack size bag",
            "candy bar", "marshmallow pumpkin", "fall truffle", "costume", "novelty",
            "cupcake", "halloween cakes", "rose bouquet", "party", "holiday decor", "ornament",
            # Holiday Catering / Thanksgiving / Pre-order dinners & feasts
            "holiday dinner", "prime rib dinner", "turkey dinner", "ham dinner",
            "spiral ham dinner", "cajun turkey dinner", "homestyle turkey dinner",
            "party tray", "party platter", "deli tray", "deli platter", "dinner order",
            "feast", "holiday table", "catering dinner", "prepared dinner",
            # Holiday Baking / Seasonal confectionery pantry
            "baking morsels", "morsels", "cake mix", "brownie mix", "cookie mix",
            "flour", "baking sugar", "pecans", "walnuts", "pie crust", "frosting",
            "pudding", "marshmallow", "stuffing", "gravy mix",
            # Household / Laundry / Paper / Personal Care brand inserts (e.g. P&G, Kimberly-Clark)
            "detergent", "laundry detergent", "fabric softener", "fabric rinse",
            "scent beads", "unstopable", "downy", "gain flings", "bath tissue",
            "paper towel", "paper towels", "facial tissue", "napkins", "trash bags",
            "paper plates", "powerwash", "dish soap", "dishwasher", "cascade",
            "cleaning spray", "bleach", "disinfecting", "toothpaste", "mouthwash",
            "toothbrush", "diaper", "diapers", "training pants", "tampons", "body wash",
            "shampoo", "conditioner", "deodorant",
            # Cookware / non-food housewares
            "cookware", "pan", "spatula", "mixing bowl", "chef knife", "measuring cups", "cutting board", "baking mat",
        }
        fresh_anchor_keywords = {
            "chicken", "beef", "steak", "roast", "pork", "chop", "ribs", "shrimp",
            "salmon", "ground beef", "bacon", "turkey", "sirloin", "brisket",
            "fillet", "catfish", "lobster", "t-bone", "apple", "apples", "berries",
            "strawberry", "strawberries", "grape", "grapes", "avocado", "avocados",
            "broccoli", "lettuce", "banana", "bananas", "citrus", "orange", "oranges",
            "salad kit", "fresh express", "potato", "potatoes", "tomato", "tomatoes",
            "onion", "onions", "pepper", "peppers", "cucumber", "cucumbers",
            "milk", "eggs", "egg", "butter", "cheese", "yogurt", "cream cheese",
        }
        non_fresh_excludes = {
            "dinner", "fried", "cater", "tray", "platter", "prepared", "soup", "parfait"
        }

        def _page_has_valid_weekly_items(p_items: list) -> bool:
            has_weekly = False
            has_dates = False
            for it in p_items:
                v_from = it.get("valid_from")
                v_to = it.get("valid_to")
                if v_from and v_to:
                    try:
                        d_from = datetime.fromisoformat(str(v_from)[:10])
                        d_to = datetime.fromisoformat(str(v_to)[:10])
                        has_dates = True
                        if (d_to - d_from).days <= 21:
                            has_weekly = True
                            break
                    except Exception:
                        pass
            return has_weekly or not has_dates

        def _page_priced_ratio(p_items: list) -> float:
            if not p_items:
                return 0.0
            priced = 0
            for it in p_items:
                for k in ("price", "current_price"):
                    v = it.get(k)
                    if v is not None and str(v).strip() != "":
                        try:
                            float(v)
                            priced += 1
                            break
                        except (ValueError, TypeError):
                            pass
            return priced / len(p_items)

        def _count_fresh_anchors(p_items: list, allow_flash: bool = True) -> int:
            count = 0
            for it in p_items:
                name_lower = (it.get("name") or "").lower()
                if any(kw in name_lower for kw in fresh_anchor_keywords) and not any(ex in name_lower for ex in non_fresh_excludes):
                    if not allow_flash:
                        v_from = it.get("valid_from")
                        v_to = it.get("valid_to")
                        if v_from and v_to:
                            try:
                                d_from = datetime.fromisoformat(str(v_from)[:10])
                                d_to = datetime.fromisoformat(str(v_to)[:10])
                                if (d_to - d_from).days <= 3:
                                    continue
                            except Exception:
                                pass
                    count += 1
            return count

        def _count_thematic(p_items: list) -> int:
            count = 0
            for it in p_items:
                name_lower = (it.get("name") or "").lower()
                if any(kw in name_lower for kw in thematic_keywords):
                    count += 1
            return count

        # 1. Detect primary weekly cover
        weekly_cover = 1
        for page in pages:
            p_items = page_items_map.get(page.page_number, [])
            if not p_items:
                continue

            # Multi-month duration check (e.g. Savings Lock)
            if not _page_has_valid_weekly_items(p_items):
                continue

            # Unpriced vendor promotional splash page check
            if len(p_items) >= 4 and _page_priced_ratio(p_items) <= 0.25:
                continue

            # Holiday / thematic / household insert check lacking core fresh anchors
            thematic_count = _count_thematic(p_items)
            fresh_count_no_flash = _count_fresh_anchors(p_items, allow_flash=False)
            if len(p_items) >= 4 and (
                fresh_count_no_flash == 0
                or (thematic_count >= 3 and fresh_count_no_flash < 3)
                or ((thematic_count / len(p_items)) >= 0.25 and fresh_count_no_flash < 3)
                or (fresh_count_no_flash < 2 and (thematic_count / len(p_items)) >= 0.20)
            ):
                continue

            # Multi-page insert wrap structural check (Pages 1 & 2 preceding Page 3)
            if page.page_number in (1, 2) and len(pages) >= 4:
                items_p1 = page_items_map.get(1, [])
                items_p2 = page_items_map.get(2, [])
                items_p3 = page_items_map.get(3, [])
                items_p4 = page_items_map.get(4, [])

                if items_p1 and items_p2 and items_p3 and items_p4:
                    p3_fresh = _count_fresh_anchors(items_p3, allow_flash=False)
                    if p3_fresh >= 3 and len(items_p4) > len(items_p3) and len(items_p4) >= 20:
                        continue
                    if len(items_p3) >= 1.35 * len(items_p1) and len(items_p3) >= 1.35 * len(items_p2) and len(items_p4) > len(items_p3) and p3_fresh >= 3:
                        continue

            weekly_cover = page.page_number
            break

        # 2. If weekly cover is Page 3 (or > 1), check if Page 1 qualifies as a Grocery Insert Cover
        if weekly_cover > 1:
            p1_items = page_items_map.get(1, [])
            if p1_items and _page_has_valid_weekly_items(p1_items) and _page_priced_ratio(p1_items) > 0.50:
                p1_fresh = _count_fresh_anchors(p1_items, allow_flash=True)
                p1_thematic = _count_thematic(p1_items)
                if p1_fresh >= 2 and (p1_thematic / len(p1_items)) < 0.25:
                    return {1, weekly_cover}

        return {weekly_cover}

    @classmethod
    def _detect_front_page_number(cls, pages: List[FlyerPage], page_items_map: Dict[int, list]) -> int:
        """
        Detect the primary front page / cover number of the weekly circular.
        For backwards compatibility, returns the primary weekly cover page number.
        """
        fps = cls._detect_front_page_numbers(pages, page_items_map)
        return max(fps) if fps else 1

    def hydrate_item_details(self, items: List[FlyerItem], max_workers: int = 12) -> None:
        """
        Fetch individual item endpoints (/items/{id}) to hydrate missing descriptions,
        pre/post price text, brands, and promo narratives from Flipp.
        """
        from concurrent.futures import ThreadPoolExecutor, as_completed

        target_items = [it for it in items if it.id and not it.description]
        if not target_items:
            return

        def _fetch_single(it: FlyerItem):
            try:
                url = f"{self.BASE_URL}/items/{it.id}"
                data = self._get_json(url, log_warnings=False)
                raw_item = data.get("item", {}) if isinstance(data, dict) else {}
                if not raw_item:
                    return
                if not it.description and raw_item.get("description"):
                    it.description = raw_item.get("description")
                if not it.pre_price_text and raw_item.get("pre_price_text"):
                    it.pre_price_text = raw_item.get("pre_price_text")
                if not it.pre_price_text and raw_item.get("sale_story"):
                    it.pre_price_text = raw_item.get("sale_story")
                if not it.post_price_text:
                    it.post_price_text = raw_item.get("post_price_text") or raw_item.get("price_text")
                if not it.brand and raw_item.get("brand"):
                    it.brand = raw_item.get("brand")
                if not it.clean_image_url and raw_item.get("clean_image_url"):
                    it.clean_image_url = raw_item.get("clean_image_url")
            except Exception as e:
                logger.debug(f"Could not hydrate Flipp item {it.id}: {e}")

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [executor.submit(_fetch_single, it) for it in target_items]
            for f in as_completed(futures):
                pass

    def get_flyer_pages_and_items(
        self,
        flyer_id: int,
        front_page_only: bool = False,
        front_page_number: Optional[Any] = None,
        hydrate_details: bool = True,
    ) -> tuple[List[FlyerPage], List[FlyerItem]]:
        """Fetch the full flyer payload and resolve items to flyer pages using coordinate math."""
        url = f"{self.BASE_URL}/flyers/{flyer_id}"
        data = self._get_json(url)

        # 1. Parse pages
        pages: List[FlyerPage] = []
        for p in data.get("pages", []):
            pages.append(
                FlyerPage(
                    id=p.get("id", 0),
                    page_number=int(p.get("page", 1)),
                    name=p.get("name", f"Page {p.get('page', 1)}"),
                    left=float(p.get("left", 0.0)),
                    right=float(p.get("right", 0.0)),
                    top=float(p.get("top", 0.0)),
                    bottom=float(p.get("bottom", 0.0)),
                )
            )

        # Sort pages by page number
        pages.sort(key=lambda x: x.page_number)

        # 2. Parse items and assign page based on coordinate overlap
        raw_items = data.get("items", [])
        page_items_map: Dict[int, list] = {}
        assigned_raw: List[tuple] = []

        for it in raw_items:
            it_left = float(it.get("left", 0.0))
            it_right = float(it.get("right", 0.0))
            it_center_x = (it_left + it_right) / 2.0 if (it_left and it_right) else it_left

            # Find matching page
            item_page_num = 1
            for page in pages:
                if page.left <= it_center_x <= page.right:
                    item_page_num = page.page_number
                    break

            page_items_map.setdefault(item_page_num, []).append(it)
            assigned_raw.append((it, item_page_num, it_left, it_right))

        # Detect front page numbers (handles multi-month Savings Lock inserts preceding weekly cover,
        # and retains both Page 1 grocery insert cover and Page 3 weekly cover when both exist).
        if front_page_number is not None:
            if isinstance(front_page_number, (set, list, tuple)):
                target_front_pages = set(front_page_number)
            else:
                target_front_pages = {int(front_page_number)}
        else:
            target_front_pages = self._detect_front_page_numbers(pages, page_items_map)

        items: List[FlyerItem] = []
        for it, item_page_num, it_left, it_right in assigned_raw:
            is_front_page = (item_page_num in target_front_pages)
            if front_page_only and not is_front_page:
                continue

            price_val = it.get("price")
            if price_val is None:
                price_val = it.get("current_price")
            try:
                price_float = float(price_val) if price_val is not None else None
            except (ValueError, TypeError):
                price_float = None

            orig_price_val = it.get("original_price")
            try:
                orig_float = float(orig_price_val) if orig_price_val is not None else None
            except (ValueError, TypeError):
                orig_float = None

            items.append(
                FlyerItem(
                    id=it.get("id", 0),
                    flyer_id=flyer_id,
                    name=it.get("name", "").strip(),
                    price=price_float,
                    original_price=orig_float,
                    pre_price_text=it.get("pre_price_text"),
                    post_price_text=it.get("post_price_text") or it.get("price_text"),
                    description=it.get("description"),
                    brand=it.get("brand"),
                    page_number=item_page_num,
                    is_front_page=is_front_page,
                    cutout_image_url=it.get("cutout_image_url"),
                    clean_image_url=it.get("clean_image_url"),
                    left=it_left,
                    right=it_right,
                    top=float(it.get("top", 0.0)),
                    bottom=float(it.get("bottom", 0.0)),
                    raw_payload=it,
                )
            )

        if hydrate_details and items:
            self.hydrate_item_details(items)

        return pages, items
