"""
linter.py
Data quality, anomaly detection, and schema linting for circular deals and canonical products.
Detects compound chimeras (multi-brand collisions, fused commodities, un-split unit periods).
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple
import re

from .normalizer.vocabulary import (
    BRAND_ALIASES,
    COBRANDED_PARENT_PAIRS,
    STORE_BRANDS,
    NATIONAL_BRANDS,
)
from .database import DealsDatabase
from .normalizer.units import is_per_lb_advertised_price


@dataclass
class LintIssue:
    issue_type: str  # "multi_brand_chimera", "unit_bleed", "category_mismatch", "multi_commodity_conflict"
    severity: str    # "error", "warning"
    message: str
    product_id: Optional[int] = None
    canonical_name: Optional[str] = None
    brand: Optional[str] = None
    category: Optional[str] = None
    deal_id: Optional[int] = None
    flyer_id: Optional[int] = None


# Known valid brand pairs derived from vocabulary.COBRANDED_PARENT_PAIRS + BRAND_ALIASES
# so spelling aliases never have to be maintained in two places.
COMPATIBLE_BRAND_PAIRS: Set[Tuple[str, str]] = {
    pair
    for a, b in COBRANDED_PARENT_PAIRS
    for pair in ((a, b), (b, a))
}
# Include alias pairs and parent-brand-to-sub-brand alias equivalences (e.g. "frito lay" + "lays").
for _alias, _canon in BRAND_ALIASES.items():
    _al, _cl = _alias.lower(), _canon.lower()
    COMPATIBLE_BRAND_PAIRS.add((_al, _cl))
    COMPATIBLE_BRAND_PAIRS.add((_cl, _al))
COMPATIBLE_BRAND_PAIRS.update({("frito lay", "lays"), ("lays", "frito lay")})

# Unit bleed pattern: unit abbreviation period followed by a capitalized token
UNIT_BLEED_PATTERN = re.compile(
    r"\b((?:\d+(?:\.\d+)?|\.\d+)(?:\s*-\s*(?:\d+(?:\.\d+)?|\.\d+))?\s*(?i:oz|ounce|ct|count|lb|lbs|pound|pk|pack|gal|gallon|qt|quart|pt|pint|ltr|liter|ml))\.\s+(?!(?i:package|pkg|bag|bags|box|boxes|container|containers|can|cans|bottle|bottles|jar|jars|tub|tubs|cup|cups|pouch|pouches|tin|tins|roll|rolls|bar|bars|minis?|per)\b)[A-Z]"
)

# Brand false-positive exclusions when scanning product titles for multi-brand chimeras
BRAND_FALSE_POSITIVE_PATTERNS: Dict[str, re.Pattern] = {
    "giant": re.compile(r"\bgiant\s+size\b"),
    "club": re.compile(r"\bclub\s+soda\b"),
}

# Mutually exclusive departmental commodity pairings that should not coexist in a single item
DISJOINT_COMMODITY_PAIRS: List[Tuple[str, str]] = [
    ("pizza", "waffle"),
    ("pizza", "waffles"),
    ("pizza", "pancake"),
    ("pizza", "pancakes"),
    ("rice", "sauce"),
    ("gravy", "sauce"),
    ("milk", "butter"),
]


class DealLinter:
    """Audits canonical products and deal records for structural and semantic anomalies."""

    def __init__(self):
        all_brands = STORE_BRANDS + [b for b in NATIONAL_BRANDS if b not in STORE_BRANDS]
        # Sort brands by descending length so longer brands match before substrings
        self.all_brands = sorted(all_brands, key=len, reverse=True)

    def check_multi_brand_chimera(self, canonical_name: str, brand: Optional[str] = None) -> Optional[LintIssue]:
        """Detect if multiple distinct brands are conflated into a single product title."""
        if not canonical_name:
            return None

        lower_name = canonical_name.lower()
        found_brands: List[str] = []

        for b in self.all_brands:
            b_lower = b.lower()
            fp_pat = BRAND_FALSE_POSITIVE_PATTERNS.get(b_lower)
            if fp_pat and fp_pat.search(lower_name):
                continue
            # Require whole-word or boundary match
            if re.search(r"\b" + re.escape(b_lower) + r"\b", lower_name):
                # Avoid substring duplicates (e.g. "Bud" vs "Budweiser", "Josh" vs "Josh Cellars")
                if not any(b_lower in fb or fb in b_lower for fb in found_brands):
                    found_brands.append(b_lower)

        if len(found_brands) >= 2:
            # Check if all distinct found brands are pairwise compatible (e.g. "Kellogg's Eggo")
            incompatible_pairs = []
            for i, b1 in enumerate(found_brands):
                for b2 in found_brands[i + 1:]:
                    if (b1, b2) not in COMPATIBLE_BRAND_PAIRS and (b2, b1) not in COMPATIBLE_BRAND_PAIRS:
                        incompatible_pairs.append((b1, b2))

            if incompatible_pairs:
                return LintIssue(
                    issue_type="multi_brand_chimera",
                    severity="error",
                    message=f"Multiple distinct brands detected in title: {', '.join(found_brands)}",
                    canonical_name=canonical_name,
                    brand=brand,
                )

        return None

    def check_unit_bleed(self, canonical_name: str, brand: Optional[str] = None) -> Optional[LintIssue]:
        """Detect un-split unit abbreviation periods followed by capitalized words."""
        if not canonical_name:
            return None

        m = UNIT_BLEED_PATTERN.search(canonical_name)
        if m:
            return LintIssue(
                issue_type="unit_bleed",
                severity="error",
                message=f"Un-split unit abbreviation period detected: '{m.group(0)}'",
                canonical_name=canonical_name,
                brand=brand,
            )

        return None

    def check_commodity_conflicts(self, canonical_name: str, brand: Optional[str] = None) -> Optional[LintIssue]:
        """Detect disjoint departmental commodities fused together in title."""
        if not canonical_name:
            return None

        lower_name = canonical_name.lower()
        # Common non-conflicting compound ingredient phrases
        c_clean = re.sub(r"\bpeanut\s+butter\b", "", lower_name)
        c_clean = re.sub(r"\bmilk\s+chocolate\b", "", c_clean)
        c_clean = re.sub(r"\brice\s+(?:&|and)\s+pasta\s+blend\b", "", c_clean)

        for c1, c2 in DISJOINT_COMMODITY_PAIRS:
            if re.search(r"\b" + re.escape(c1) + r"\b", c_clean) and re.search(r"\b" + re.escape(c2) + r"\b", c_clean):
                return LintIssue(
                    issue_type="multi_commodity_conflict",
                    severity="error",
                    message=f"Conflicting commodity pairing detected: '{c1}' and '{c2}'",
                    canonical_name=canonical_name,
                    brand=brand,
                )

        return None

    def check_category_mismatch(self, canonical_name: str, brand: Optional[str], category: Optional[str]) -> Optional[LintIssue]:
        """Detect obvious category contradictions against brand or product nouns."""
        if not canonical_name or not category:
            return None

        lower_name = canonical_name.lower()
        lower_cat = category.lower()
        lower_brand = (brand or "").lower()

        # Declarative disjoint brand/category rules
        for brand_tokens, forbidden_cat in (
            (("kellogg", "eggo"), "pizza"),
        ):
            if any(tok in lower_brand for tok in brand_tokens) and lower_cat == forbidden_cat:
                return LintIssue(
                    issue_type="category_mismatch",
                    severity="error",
                    message=f"Brand '{brand}' contradicts assigned category '{category}'",
                    canonical_name=canonical_name,
                    brand=brand,
                    category=category,
                )

        # Butter category on pure Milk deal
        if lower_cat == "butter" and "milk" in lower_name and "butter" not in lower_name:
            return LintIssue(
                issue_type="category_mismatch",
                severity="error",
                message=f"Assigned category 'Butter' but item name has 'Milk' without butter",
                canonical_name=canonical_name,
                brand=brand,
                category=category,
            )

        return None

    def check_unrealistic_unit_price(
        self,
        canonical_name: str,
        category: Optional[str] = None,
        advertised_price: Optional[float] = None,
        unit_price: Optional[float] = None,
        unit_size: Optional[float] = None,
        unit_type: Optional[str] = None,
        raw_title: Optional[str] = None,
    ) -> Optional[LintIssue]:
        """Detect absurd unit prices caused by dividing per-pound rates by package weights."""
        if not unit_price or not advertised_price or not unit_type:
            return None

        if (
            raw_title
            and unit_type == "lb"
            and unit_size
            and unit_size > 1.0
            and unit_price < advertised_price * 0.9
            and is_per_lb_advertised_price(raw_title)
        ):
            return LintIssue(
                issue_type="unrealistic_unit_price",
                severity="error",
                message=(
                    f"Per-pound advertised price ${advertised_price:.2f}/lb for '{canonical_name}' "
                    f"was divided by package weight ({unit_size} lb -> ${unit_price:.4f}/lb)."
                ),
                canonical_name=canonical_name,
                category=category,
            )

        lower_cat = (category or "").lower()
        lower_name = (canonical_name or "").lower()
        is_meat_poultry = (
            any(c in lower_cat for c in ("meat", "poultry", "turkey", "chicken", "beef", "pork", "seafood", "fish", "deli"))
            or any(w in lower_name for w in ("turkey", "chicken", "beef", "pork", "steak", "roast", "salmon", "catfish"))
        )

        if is_meat_poultry and unit_type == "lb":
            if unit_price < 0.20 and advertised_price >= 0.50 and (unit_size and unit_size > 1.0):
                return LintIssue(
                    issue_type="unrealistic_unit_price",
                    severity="error",
                    message=(
                        f"Unrealistically low unit price ${unit_price:.4f}/lb for '{canonical_name}' "
                        f"(advertised ${advertised_price:.2f}, unit size {unit_size} lb). "
                        "Likely per-pound advertised price divided by total package weight."
                    ),
                    canonical_name=canonical_name,
                    category=category,
                )

        return None

    def check_unrealistic_advertised_price(
        self,
        canonical_name: str,
        advertised_price: Optional[float] = None,
    ) -> Optional[LintIssue]:
        """Detect absurd advertised prices like SKU/UPC concatenated into price."""
        if advertised_price is not None and advertised_price > 200.0:
            return LintIssue(
                issue_type="unrealistic_advertised_price",
                severity="error",
                message=f"Unrealistically high advertised price ${advertised_price:.2f} for '{canonical_name}'",
                canonical_name=canonical_name,
            )
        return None

    def lint_product(
        self,
        canonical_name: str,
        brand: Optional[str] = None,
        category: Optional[str] = None,
        product_id: Optional[int] = None,
    ) -> List[LintIssue]:
        """Run all lint checks on a product entry."""
        issues: List[LintIssue] = []

        c_issue = self.check_multi_brand_chimera(canonical_name, brand)
        if c_issue:
            c_issue.product_id = product_id
            c_issue.category = category
            issues.append(c_issue)

        u_issue = self.check_unit_bleed(canonical_name, brand)
        if u_issue:
            u_issue.product_id = product_id
            u_issue.category = category
            issues.append(u_issue)

        comm_issue = self.check_commodity_conflicts(canonical_name, brand)
        if comm_issue:
            comm_issue.product_id = product_id
            comm_issue.category = category
            issues.append(comm_issue)

        cat_issue = self.check_category_mismatch(canonical_name, brand, category)
        if cat_issue:
            cat_issue.product_id = product_id
            issues.append(cat_issue)

        return issues

    def lint_database(self, db: DealsDatabase) -> List[LintIssue]:
        """Audit all products and deals in the database for anomalies."""
        all_issues: List[LintIssue] = []
        rows = db.get_products_with_deals_for_lint()

        seen_products = set()
        for pid, name, brand, cat, u_size, u_type, deal_id, flyer_id, adv_price, u_price, raw_title in rows:
            if pid not in seen_products:
                seen_products.add(pid)
                issues = self.lint_product(
                    canonical_name=name,
                    brand=brand,
                    category=cat,
                    product_id=pid,
                )
                all_issues.extend(issues)

            if adv_price is not None:
                adv_issue = self.check_unrealistic_advertised_price(
                    canonical_name=name,
                    advertised_price=adv_price,
                )
                if adv_issue:
                    adv_issue.product_id = pid
                    adv_issue.deal_id = deal_id
                    adv_issue.flyer_id = flyer_id
                    all_issues.append(adv_issue)

            if adv_price is not None and u_price is not None:
                price_issue = self.check_unrealistic_unit_price(
                    canonical_name=name,
                    category=cat,
                    advertised_price=adv_price,
                    unit_price=u_price,
                    unit_size=u_size,
                    unit_type=u_type,
                    raw_title=raw_title,
                )
                if price_issue:
                    price_issue.product_id = pid
                    price_issue.deal_id = deal_id
                    price_issue.flyer_id = flyer_id
                    all_issues.append(price_issue)

        return all_issues

    def audit_and_queue_deals(
        self,
        db: DealsDatabase,
        flyer_id: Optional[int] = None,
    ) -> List[LintIssue]:
        """
        Audit deals (for a specific flyer or across active circulars) and automatically
        place any detected anomalies into the deal_review_queue while quarantining them.
        """
        flagged_issues: List[LintIssue] = []
        rows = db.get_deals_for_audit(flyer_id=flyer_id)

        for pid, name, brand, cat, u_size, u_type, deal_id, f_id, adv_price, u_price, raw_title in rows:
            # 1. Unrealistic unit price
            if adv_price is not None and u_price is not None:
                price_issue = self.check_unrealistic_unit_price(
                    canonical_name=name,
                    category=cat,
                    advertised_price=adv_price,
                    unit_price=u_price,
                    unit_size=u_size,
                    unit_type=u_type,
                    raw_title=raw_title,
                )
                if price_issue:
                    price_issue.product_id = pid
                    price_issue.deal_id = deal_id
                    price_issue.flyer_id = f_id
                    flagged_issues.append(price_issue)
                    db.queue_deal(
                        deal_id=deal_id,
                        flyer_id=f_id,
                        product_id=pid,
                        issue_type=price_issue.issue_type,
                        severity=price_issue.severity,
                        reason=price_issue.message,
                        suggested_action="Verify if advertised price was a per-lb rate erroneously divided by bird or total package weight.",
                        quarantine=True,
                    )
                    continue

            # 2. Unrealistic advertised price (e.g. > $200)
            if adv_price is not None:
                adv_issue = self.check_unrealistic_advertised_price(
                    canonical_name=name,
                    advertised_price=adv_price,
                )
                if adv_issue:
                    adv_issue.product_id = pid
                    adv_issue.deal_id = deal_id
                    adv_issue.flyer_id = f_id
                    flagged_issues.append(adv_issue)
                    db.queue_deal(
                        deal_id=deal_id,
                        flyer_id=f_id,
                        product_id=pid,
                        issue_type=adv_issue.issue_type,
                        severity=adv_issue.severity,
                        reason=adv_issue.message,
                        suggested_action="Check for concatenated UPC/SKU numbers or multi-buy promo parsing error.",
                        quarantine=True,
                    )
                    continue

        return flagged_issues
