"""
stores.py
Single canonical declarative registry for store presets, banner detection, metro areas,
and loyalty configs backed by deals_tracker/config/stores.json.
"""

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

BannerFamily = Literal["giant", "albertsons", "kroger", "generic"]
FetcherType = Literal["flipp", "giant_grid"]

_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "stores.json"


@dataclass(frozen=True)
class MetroAreaConfig:
    """Regional metro/ad-zone configuration for primary price-history scoping."""

    slug: str
    label: str
    timezone: str
    zip_prefixes: Tuple[str, ...]


@dataclass(frozen=True)
class LoyaltyProfile:
    """Canonical loyalty program valuation and keyword matching metadata."""

    key: str
    program: str
    point_name: str
    point_value: float
    reward_label: str
    text_keywords: Tuple[str, ...]
    banner_matcher: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "program": self.program,
            "point_name": self.point_name,
            "point_value": self.point_value,
            "reward_label": self.reward_label,
            "text_keywords": self.text_keywords,
            "banner_matcher": self.banner_matcher,
        }


@dataclass(frozen=True)
class AppProfile:
    """Optional mobile app automation metadata for a store banner family."""

    platform: str
    package_key: str
    storefront_keywords: Tuple[str, ...] = ()
    weekly_ad_labels: Tuple[str, ...] = ("Weekly Ad", "Weekly Ads")


@dataclass(frozen=True)
class NormalizerProfile:
    """Optional banner-specific normalizer overrides."""

    store_brands: Tuple[str, ...] = ()
    basket_coupon_triggers: Tuple[str, ...] = ("digital coupon", "store coupon")
    dept_page_map: Dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class ExportConfig:
    """Web/JSON export publication flags for a store."""

    enabled: bool = True
    default: bool = False


@dataclass(frozen=True)
class StoreConfig:
    """Strongly typed store configuration parsed from stores.json."""

    slug: str
    aliases: Tuple[str, ...]
    merchant: str
    banner_family: BannerFamily
    display_name: str
    zip: str
    metro_area: str
    locale: str = "en-us"
    timezone: str = "America/Chicago"
    store_id: Optional[str] = None
    store_code: Optional[str] = None
    ad_zone_id: Optional[str] = None
    fetcher_type: FetcherType = "flipp"
    fetcher_fallback: Optional[str] = None
    loyalty_profile: str = "tomthumb"
    enabled: bool = True
    export: ExportConfig = field(default_factory=ExportConfig)
    app_profile: Optional[AppProfile] = None
    normalizer_profile: Optional[NormalizerProfile] = None

    def to_preset_dict(self) -> Dict[str, str]:
        """Return backward-compatible flat string dict for existing callers."""
        out: Dict[str, str] = {
            "slug": self.slug,
            "zip": self.zip,
            "merchant": self.merchant,
            "name": self.display_name,
            "metro_area": self.metro_area,
            "banner_family": self.banner_family,
            "fetcher_type": self.fetcher_type,
        }
        if self.store_id:
            out["store_id"] = self.store_id
        if self.store_code:
            out["store_code"] = self.store_code
        if self.ad_zone_id:
            out["ad_zone_id"] = self.ad_zone_id
        return out


# Normalized substrings (spaces/hyphens/underscores stripped) for Albertsons Companies banners.
ALBERTSONS_BANNER_KEYWORDS: Tuple[str, ...] = (
    "tomthumb",
    "safeway",
    "albertsons",
    "vons",
    "jewelosco",
    "acme",
    "shaw",
)

KROGER_BANNER_KEYWORDS: Tuple[str, ...] = (
    "kroger",
    "ralphs",
    "fredmeyer",
    "kingsoopers",
    "frys",
    "smiths",
    "dillons",
    "qfc",
    "harristeeter",
)


def _normalize_banner(merchant: Optional[str]) -> str:
    if not merchant:
        return ""
    return merchant.lower().replace(" ", "").replace("-", "").replace("_", "")


def is_albertsons_banner(merchant: Optional[str]) -> bool:
    """Return True if the merchant belongs to Albertsons Companies (Tom Thumb, Safeway, etc.)."""
    m_norm = _normalize_banner(merchant)
    return bool(m_norm) and any(k in m_norm for k in ALBERTSONS_BANNER_KEYWORDS)


def is_giant_banner(merchant: Optional[str]) -> bool:
    """Return True if the merchant belongs to Giant Food Stores."""
    return "giant" in _normalize_banner(merchant)


def is_kroger_banner(merchant: Optional[str]) -> bool:
    """Return True if the merchant belongs to the Kroger family."""
    m_norm = _normalize_banner(merchant)
    return bool(m_norm) and any(k in m_norm for k in KROGER_BANNER_KEYWORDS)


_BANNER_MATCHERS = {
    "giant": is_giant_banner,
    "albertsons": is_albertsons_banner,
    "kroger": is_kroger_banner,
}


def _parse_store_config(
    raw: Dict[str, Any],
    metro_areas: Dict[str, MetroAreaConfig],
    loyalty_profiles: Dict[str, LoyaltyProfile],
) -> StoreConfig:
    slug = str(raw["slug"]).strip()
    metro = str(raw["metro_area"]).strip()
    loyalty_key = str(raw["loyalty_profile"]).strip()
    if metro not in metro_areas:
        raise ValueError(f"Store {slug!r} references unknown metro_area {metro!r}")
    if loyalty_key not in loyalty_profiles:
        raise ValueError(f"Store {slug!r} references unknown loyalty_profile {loyalty_key!r}")

    app_raw = raw.get("app_profile")
    app_profile = (
        AppProfile(
            platform=str(app_raw["platform"]),
            package_key=str(app_raw["package_key"]),
            storefront_keywords=tuple(str(x) for x in app_raw.get("storefront_keywords", ())),
            weekly_ad_labels=tuple(str(x) for x in app_raw.get("weekly_ad_labels", ("Weekly Ad", "Weekly Ads"))),
        )
        if isinstance(app_raw, dict)
        else None
    )

    norm_raw = raw.get("normalizer_profile")
    normalizer_profile = (
        NormalizerProfile(
            store_brands=tuple(str(x) for x in norm_raw.get("store_brands", ())),
            basket_coupon_triggers=tuple(str(x) for x in norm_raw.get("basket_coupon_triggers", ())),
            dept_page_map={str(k): int(v) for k, v in (norm_raw.get("dept_page_map") or {}).items()},
        )
        if isinstance(norm_raw, dict)
        else None
    )

    export_raw = raw.get("export") or {}
    export_cfg = ExportConfig(
        enabled=bool(export_raw.get("enabled", True)),
        default=bool(export_raw.get("default", False)),
    )

    return StoreConfig(
        slug=slug,
        aliases=tuple(str(a).lower().strip() for a in raw.get("aliases", ())),
        merchant=str(raw["merchant"]).strip(),
        banner_family=raw["banner_family"],
        display_name=str(raw["display_name"]).strip(),
        zip=str(raw["zip"]).strip(),
        metro_area=metro,
        locale=str(raw.get("locale", "en-us")),
        timezone=str(raw.get("timezone", metro_areas[metro].timezone)),
        store_id=raw.get("store_id"),
        store_code=raw.get("store_code"),
        ad_zone_id=raw.get("ad_zone_id"),
        fetcher_type=raw["fetcher_type"],
        fetcher_fallback=raw.get("fetcher_fallback"),
        loyalty_profile=loyalty_key,
        enabled=bool(raw.get("enabled", True)),
        export=export_cfg,
        app_profile=app_profile,
        normalizer_profile=normalizer_profile,
    )


def _load_catalog(config_path: Path = _CONFIG_PATH):
    data = json.loads(config_path.read_text(encoding="utf-8"))
    metro_areas: Dict[str, MetroAreaConfig] = {
        slug: MetroAreaConfig(
            slug=slug,
            label=str(cfg["label"]),
            timezone=str(cfg.get("timezone", "America/Chicago")),
            zip_prefixes=tuple(str(p) for p in cfg.get("zip_prefixes", ())),
        )
        for slug, cfg in data["metro_areas"].items()
    }
    loyalty_profiles: Dict[str, LoyaltyProfile] = {
        key: LoyaltyProfile(
            key=key,
            program=str(cfg["program"]),
            point_name=str(cfg["point_name"]),
            point_value=float(cfg["point_value"]),
            reward_label=str(cfg["reward_label"]),
            text_keywords=tuple(str(k).lower() for k in cfg.get("text_keywords", ())),
            banner_matcher=str(cfg["banner_matcher"]),
        )
        for key, cfg in data["loyalty_profiles"].items()
    }

    configs_by_slug: Dict[str, StoreConfig] = {}
    alias_index: Dict[str, StoreConfig] = {}
    for raw_store in data["stores"]:
        cfg = _parse_store_config(raw_store, metro_areas, loyalty_profiles)
        if cfg.slug in configs_by_slug:
            raise ValueError(f"Duplicate store slug in stores.json: {cfg.slug!r}")
        configs_by_slug[cfg.slug] = cfg
        keys = (cfg.slug, *cfg.aliases)
        for k in keys:
            norm_k = k.lower().strip().replace("-", "_").replace(" ", "_")
            if norm_k in alias_index and alias_index[norm_k].slug != cfg.slug:
                raise ValueError(
                    f"Duplicate alias {norm_k!r} for {cfg.slug!r} and {alias_index[norm_k].slug!r}"
                )
            alias_index[norm_k] = cfg

    default_slug = str(data["default_store"])
    default_export_slug = str(data["default_export_store"])
    if default_slug not in alias_index:
        raise ValueError(f"default_store {default_slug!r} not found in stores.json")
    if default_export_slug not in alias_index:
        raise ValueError(f"default_export_store {default_export_slug!r} not found in stores.json")

    return metro_areas, loyalty_profiles, configs_by_slug, alias_index, default_slug, default_export_slug


METRO_AREAS, LOYALTY_PROFILES, _STORE_CONFIGS_BY_SLUG, _STORE_ALIAS_INDEX, _DEFAULT_STORE_SLUG, _DEFAULT_EXPORT_SLUG = _load_catalog()

STORE_PRESETS: Dict[str, Dict[str, str]] = {
    key: cfg.to_preset_dict() for key, cfg in _STORE_ALIAS_INDEX.items()
}

STORE_LOYALTY_CONFIGS: Dict[str, Dict[str, Any]] = {
    key: prof.to_dict() for key, prof in LOYALTY_PROFILES.items()
}

DEFAULT_STORE = "tomthumb" if "tomthumb" in _STORE_ALIAS_INDEX else _DEFAULT_STORE_SLUG
DEFAULT_EXPORT_STORE = "giant" if "giant" in _STORE_ALIAS_INDEX else _DEFAULT_EXPORT_SLUG


def get_default_merchant() -> str:
    """Return the canonical merchant display name for DEFAULT_STORE."""
    return _STORE_ALIAS_INDEX[DEFAULT_STORE].merchant


def get_store_config(store_key: Optional[str]) -> Optional[StoreConfig]:
    """Resolve a store slug, alias, or merchant name to its typed StoreConfig."""
    if not store_key:
        return None
    normalized = store_key.lower().strip().replace("-", "_").replace(" ", "_")
    if normalized in _STORE_ALIAS_INDEX:
        return _STORE_ALIAS_INDEX[normalized]
    target_norm = _normalize_banner(store_key)
    for cfg in _STORE_CONFIGS_BY_SLUG.values():
        if _normalize_banner(cfg.merchant) == target_norm:
            return cfg
    return None


def get_all_store_configs(enabled_only: bool = True) -> List[StoreConfig]:
    """Return all configured StoreConfig entries (optionally filtered to enabled=True)."""
    configs = list(_STORE_CONFIGS_BY_SLUG.values())
    if enabled_only:
        return [c for c in configs if c.enabled]
    return configs


def get_export_store_configs() -> List[StoreConfig]:
    """Return all enabled stores configured for web/JSON export."""
    return [c for c in _STORE_CONFIGS_BY_SLUG.values() if c.enabled and c.export.enabled]


def resolve_metro_area(postal_code: Optional[str] = None, merchant: Optional[str] = None) -> Optional[str]:
    """Resolve canonical metro_area slug from postal_code prefix or known store config."""
    z = (postal_code or "").strip()
    if z:
        for slug, area in METRO_AREAS.items():
            if any(z.startswith(prefix) for prefix in area.zip_prefixes):
                return slug
    if merchant:
        cfg = get_store_config(merchant)
        if cfg:
            return cfg.metro_area
    return None


def resolve_store(store_key: Optional[str]) -> Optional[Dict[str, str]]:
    """Resolve a store preset alias to its zip and merchant configuration dict."""
    cfg = get_store_config(store_key)
    return cfg.to_preset_dict() if cfg else None


def get_loyalty_config(merchant: Optional[str] = None, text: str = "") -> Dict[str, Any]:
    """Resolve store loyalty configuration declaratively by ad text keywords or merchant banner."""
    text_lower = text.lower() if text else ""
    if text_lower:
        for cfg in STORE_LOYALTY_CONFIGS.values():
            if any(kw in text_lower for kw in cfg["text_keywords"]):
                return cfg
    for cfg in STORE_LOYALTY_CONFIGS.values():
        matcher = _BANNER_MATCHERS.get(cfg["banner_matcher"])
        if matcher and matcher(merchant):
            return cfg
    default_key = _STORE_ALIAS_INDEX[DEFAULT_STORE].loyalty_profile
    return STORE_LOYALTY_CONFIGS[default_key]
