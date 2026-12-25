"""
categories.py
Commodity category taxonomy patterns and classification heuristics.
"""

from dataclasses import dataclass
from typing import Optional, List, Tuple, Dict, Any, Pattern
import re

from .vocabulary import BEER_SELTZER_BRANDS, WINE_BRANDS

# Explicit precedence tiers for commodity classification (lower runs first).
# Add new rules to the appropriate tier with exclude_pattern rather than
# appending fragile negative lookaheads or relying on arbitrary list position.
TIER_EXPLICIT = 10
TIER_COMPOUND = 20
TIER_BASE = 30
TIER_FALLBACK = 40


@dataclass(frozen=True)
class CategoryRule:
    """Declarative commodity classification rule with explicit priority tier."""

    pattern: Pattern[str]
    category: str
    priority: int = TIER_BASE
    exclude_pattern: Optional[Pattern[str]] = None

    def matches(self, text: str) -> bool:
        if not self.pattern.search(text):
            return False
        if self.exclude_pattern is not None and self.exclude_pattern.search(text):
            return False
        return True


_WINE_CATEGORY_TERMS = (
    r"wines?", r"chardonnay", r"cabernet(?:\s+sauvignon)?", r"pinot\s+(?:noir|grigio)",
    r"merlot", r"sauvignon\s+blanc", r"moscato", r"rosé", r"rose\s+wine", r"prosecco",
    r"champagne", r"sparkling\s+wine", r"zinfandel", r"malbec", r"shiraz", r"syrah",
    r"riesling", r"red\s+blend", r"white\s+blend",
)

_BEER_CATEGORY_TERMS = (
    r"beer", r"ale", r"lager", r"ipa", r"stout", r"pilsner", r"hard\s+seltzer",
    r"cider", r"malt\s+beverage", r"hard\s+tea",
)

WINE_BRAND_PATTERN = re.compile(
    r"\b(?:" + "|".join(re.escape(b) for b in sorted(WINE_BRANDS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)

BEER_SELTZER_BRAND_PATTERN = re.compile(
    r"\b(?:" + "|".join(re.escape(b) for b in sorted(BEER_SELTZER_BRANDS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)

CATEGORY_RULES: Tuple[CategoryRule, ...] = (
    # --- Dairy / Cheese (TIER_EXPLICIT beats catch-all TIER_BASE Cheese) ---
    CategoryRule(re.compile(r"\bcream\s+cheese\b", re.IGNORECASE), "Cream Cheese", priority=TIER_EXPLICIT),
    CategoryRule(re.compile(r"\bshredded\s+cheese\b", re.IGNORECASE), "Shredded Cheese", priority=TIER_EXPLICIT),
    CategoryRule(re.compile(r"\bsliced\s+cheese\b", re.IGNORECASE), "Sliced Cheese", priority=TIER_EXPLICIT),
    CategoryRule(re.compile(r"\b(?:chunk|block)\s+cheese\b", re.IGNORECASE), "Chunk Cheese", priority=TIER_EXPLICIT),
    CategoryRule(re.compile(r"\bstring\s+cheese\b", re.IGNORECASE), "String Cheese", priority=TIER_EXPLICIT),
    CategoryRule(re.compile(r"\bcheese\b", re.IGNORECASE), "Cheese", priority=TIER_BASE),
    CategoryRule(re.compile(r"\b(?:egg\s+)?noodles?\b", re.IGNORECASE), "Pasta", priority=TIER_EXPLICIT),
    CategoryRule(re.compile(r"\begg\s*rolls?\b", re.IGNORECASE), "Deli", priority=TIER_EXPLICIT),
    CategoryRule(re.compile(r"\beggs?\b", re.IGNORECASE), "Eggs", priority=TIER_BASE),
    CategoryRule(re.compile(r"\b(?:ice\s+cream|frozen\s+dairy\s+dessert|gelato|sorbet)\b", re.IGNORECASE), "Ice Cream", priority=TIER_BASE),
    CategoryRule(
        re.compile(r"\bbutter\b", re.IGNORECASE),
        "Butter",
        priority=TIER_BASE,
        exclude_pattern=re.compile(r"\b(?:peanut|apple|cookie|cocoa|body)\s+butter\b", re.IGNORECASE),
    ),
    CategoryRule(re.compile(r"\bmilk\b", re.IGNORECASE), "Milk", priority=TIER_BASE),
    CategoryRule(re.compile(r"\byogurt\b", re.IGNORECASE), "Yogurt", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bsour\s+cream\b", re.IGNORECASE), "Sour Cream", priority=TIER_BASE),
    # --- Meats & Poultry ---
    CategoryRule(re.compile(r"\b(?:deli\s+(?:sliced|premium|homestyle)?|lunchmeat|dietz\s*(?:&|and)?\s*watson)\b", re.IGNORECASE), "Deli", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bbacon\b", re.IGNORECASE), "Bacon", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bsausage\b", re.IGNORECASE), "Sausage", priority=TIER_BASE),
    CategoryRule(
        re.compile(r"\bhot\s*dogs?\b", re.IGNORECASE),
        "Hot Dogs",
        priority=TIER_BASE,
        exclude_pattern=re.compile(r"\bhot\s*dogs?\s+buns?\b", re.IGNORECASE),
    ),
    CategoryRule(
        re.compile(r"\bturkey\b", re.IGNORECASE),
        "Turkey",
        priority=TIER_BASE,
        exclude_pattern=re.compile(r"\bturkey\s+hill\b", re.IGNORECASE),
    ),
    CategoryRule(re.compile(r"\b(?:beef|filet\s+mignon)\b.*\btenderloins?\b|\btenderloins?\b.*\b(?:beef|filet\s+mignon)\b|\bfilet\s+mignon\b|\bbeef\s+tenderloin\b", re.IGNORECASE), "Beef", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bpork\b.*\btenderloins?\b|\bpork\s+tenderloin\b", re.IGNORECASE), "Pork Chops", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bboneless\b.*\b(?:chicken\s+)?breasts?\b|\b(?:chicken\s+)?breasts?\b.*\bboneless\b", re.IGNORECASE), "Boneless Chicken Breasts", priority=TIER_BASE),
    CategoryRule(re.compile(r"\b(?:split|bone-?in)\b.*\b(?:chicken\s+)?breasts?\b|\b(?:chicken\s+)?breasts?\b.*\b(?:split|bone-?in)\b", re.IGNORECASE), "Bone-In Chicken Breasts", priority=TIER_BASE),
    CategoryRule(re.compile(r"\b(?:chicken\s+)?breasts?\b", re.IGNORECASE), "Boneless Chicken Breasts", priority=TIER_BASE),
    CategoryRule(re.compile(r"\b(?:chicken\s+)?(?:tenders?|tenderloins?)\b", re.IGNORECASE), "Chicken Tenders", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bboneless\b.*\b(?:chicken\s+)?thighs?\b|\b(?:chicken\s+)?thighs?\b.*\bboneless\b", re.IGNORECASE), "Boneless Chicken Thighs", priority=TIER_BASE),
    CategoryRule(re.compile(r"\b(?:bone-?in\b.*)?(?:chicken\s+)?thighs?\b|\bthighs?\b", re.IGNORECASE), "Bone-In Chicken Thighs", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bchicken\s+wings?\b", re.IGNORECASE), "Chicken Wings", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bchicken\s+drumsticks?\b", re.IGNORECASE), "Chicken Drumsticks", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bwhole\s+chickens?\b", re.IGNORECASE), "Whole Chicken", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bchicken\b", re.IGNORECASE), "Chicken", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bground\s+beef\b", re.IGNORECASE), "Ground Beef", priority=TIER_BASE),
    CategoryRule(re.compile(r"\b(?:pork\s+)?(?:loin\s+)?chops?\b|\bpork\b.*\bchops?\b", re.IGNORECASE), "Pork Chops", priority=TIER_BASE),
    CategoryRule(re.compile(r"\b(?:beef\s+)?short\s*ribs?\b|\bbeef\b.*\bribs?\b|\bribs?\b.*\bbeef\b", re.IGNORECASE), "Beef", priority=TIER_BASE),
    CategoryRule(re.compile(r"\b(?:pork\s+)?(?:spare\s*ribs?|baby\s*back\s*ribs?|country\s*style\s*ribs?|st\.?\s*louis\s*(?:style\s*)?ribs?)\b|\bpork\b.*\bribs?\b", re.IGNORECASE), "Ribs", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bribs?\b", re.IGNORECASE), "Ribs", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bsteaks?\b", re.IGNORECASE), "Steak", priority=TIER_BASE),
    CategoryRule(re.compile(r"\b(?:bottom|top|eye\s+of)\s+round\b|\bchuck(?:\s+shoulder)?\s+roast\b|\bshoulder\s+roast\b|\brump\s+roast\b|\bpork\s+butt\b|\bpork\s+loin\b|\bhalf\s+pork\s+loin\b|\broasts?\b", re.IGNORECASE), "Roast", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bbeef\b", re.IGNORECASE), "Beef", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bsalmon\b", re.IGNORECASE), "Salmon", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bshrimp\b", re.IGNORECASE), "Shrimp", priority=TIER_BASE),
    # --- Produce ---
    CategoryRule(re.compile(r"\bpotato(?:es)?\b", re.IGNORECASE), "Potatoes", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bapples?\b", re.IGNORECASE), "Apples", priority=TIER_BASE),
    CategoryRule(
        re.compile(r"\bbananas?\b", re.IGNORECASE),
        "Bananas",
        priority=TIER_BASE,
        exclude_pattern=re.compile(
            r"\bbananas?\s+(?:bread|loaf|muffins?|cake|split|chips?|extract|pudding|baby\s+food|puree|pureed|teething|wafers?|softcorn|snack|bars?|twinkies?|yogurt|milk|shake|smoothie|cream\s+pie|peppers?)\b",
            re.IGNORECASE,
        ),
    ),
    CategoryRule(re.compile(r"\bpears?\b", re.IGNORECASE), "Pears", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bgrapes?\b", re.IGNORECASE), "Grapes", priority=TIER_BASE),
    CategoryRule(re.compile(r"\b(?:soda|coca-cola|pepsi|dr pepper)\b", re.IGNORECASE), "Soda", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bpeanuts\b", re.IGNORECASE), "Nuts & Seeds", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bavocados?\b", re.IGNORECASE), "Avocados", priority=TIER_BASE),
    CategoryRule(re.compile(r"\btomato(?:es)?\b", re.IGNORECASE), "Tomatoes", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bstrawberr(?:y|ies)\b", re.IGNORECASE), "Strawberries", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bblueberr(?:y|ies)\b", re.IGNORECASE), "Blueberries", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bsquash\b", re.IGNORECASE), "Squash", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bonions?\b", re.IGNORECASE), "Onions", priority=TIER_BASE),
    CategoryRule(
        re.compile(r"\bpeppers?\b", re.IGNORECASE),
        "Peppers",
        priority=TIER_BASE,
        exclude_pattern=re.compile(r"\bdr\s+peppers?\b", re.IGNORECASE),
    ),
    CategoryRule(re.compile(r"\bsalad\s+(?:blend|kit|bowl|greens)s?\b|\bsalads?\b|\bgreenhouse\s+grown\b", re.IGNORECASE), "Salad", priority=TIER_BASE),
    CategoryRule(re.compile(r"\b(?:salad\s+)?dressings?\b", re.IGNORECASE), "Salad Dressing", priority=TIER_BASE),
    # --- Pantry & Bakery ---
    CategoryRule(re.compile(r"\b(?:bread|buns?|rolls?)\b", re.IGNORECASE), "Bread", priority=TIER_BASE),
    CategoryRule(re.compile(r"\btortillas?\b", re.IGNORECASE), "Tortillas", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bpasta\s+sauce\b", re.IGNORECASE), "Pasta Sauce", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bpasta\b", re.IGNORECASE), "Pasta", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bcoffee\b", re.IGNORECASE), "Coffee", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bchips\b", re.IGNORECASE), "Chips", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bcrackers?\b|\bcheez-?it\b|\bgoldfish\b|\btriscuit\b|\bwheat\s+thins?\b|\britz\b", re.IGNORECASE), "Crackers", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bpopcorn\b", re.IGNORECASE), "Popcorn", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bsalsa\b", re.IGNORECASE), "Salsa", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bpizzas?\b", re.IGNORECASE), "Pizza", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bsoups?\b", re.IGNORECASE), "Soup", priority=TIER_BASE),
    CategoryRule(re.compile(r"\bbroth\b", re.IGNORECASE), "Broth", priority=TIER_BASE),
    CategoryRule(re.compile(r"\b(?:water|drinking water|spring water)\b", re.IGNORECASE), "Water", priority=TIER_BASE),
    CategoryRule(re.compile(r"\b(?:gatorade|propel|powerade|sports drink)\b", re.IGNORECASE), "Sports Drinks", priority=TIER_BASE),
    # --- Candy & Gum ---
    CategoryRule(
        re.compile(r"\b(?:chewing\s+|bubble\s+|sugar\s*free\s+)?gum\b|\b(?:trident|dentyne|hubba\s*bubba|dubble\s*bubble|juicy\s*fruit|doublemint)\b|\b(?:extra|orbit|eclipse|mentos|ice\s*breakers)\s+gum\b", re.IGNORECASE),
        "Gum",
        priority=TIER_BASE,
        exclude_pattern=re.compile(r"\bgum\s*(?:care|drop|bearing|tree|arabic|plant|assortment)\b", re.IGNORECASE),
    ),
    # --- Adult Beverages / Wine & Beer (derived from canonical WINE_BRANDS / BEER_SELTZER_BRANDS sets) ---
    CategoryRule(
        re.compile(
            r"\b(?:"
            + "|".join(_WINE_CATEGORY_TERMS)
            + "|"
            + "|".join(re.escape(b) for b in sorted(WINE_BRANDS, key=len, reverse=True))
            + r")\b",
            re.IGNORECASE,
        ),
        "Wine",
        priority=TIER_FALLBACK,
    ),
    CategoryRule(
        re.compile(
            r"\b(?:"
            + "|".join(_BEER_CATEGORY_TERMS)
            + "|"
            + "|".join(re.escape(b) for b in sorted(BEER_SELTZER_BRANDS, key=len, reverse=True))
            + r")\b",
            re.IGNORECASE,
        ),
        "Beer",
        priority=TIER_FALLBACK,
    ),
)

COMMODITY_PATTERNS: List[Tuple[re.Pattern, str]] = [
    (rule.pattern, rule.category)
    for rule in sorted(CATEGORY_RULES, key=lambda r: r.priority)
]


DEPARTMENT_KEYWORDS: Dict[str, str] = {
    "wine": "Wine & Spirits",
    "beer": "Wine & Spirits",
    "liquor": "Wine & Spirits",
    "alcohol": "Wine & Spirits",
    "bakery": "Bakery",
    "bread": "Bakery",
    "donut": "Bakery",
    "produce": "Produce",
    "fruit": "Produce",
    "vegetable": "Produce",
    "dairy": "Dairy",
    "milk": "Dairy",
    "cheese": "Dairy",
    "yogurt": "Dairy",
    "meat": "Meat & Seafood",
    "seafood": "Meat & Seafood",
    "beef": "Meat & Seafood",
    "chicken": "Meat & Seafood",
    "pork": "Meat & Seafood",
    "deli": "Deli",
    "prepared": "Deli",
    "soup": "Deli",
    "frozen": "Frozen",
    "cereal": "Cereal & Breakfast",
    "breakfast": "Cereal & Breakfast",
    "beverage": "Beverages",
    "drink": "Beverages",
    "soda": "Beverages",
    "juice": "Beverages",
    "coffee": "Beverages",
    "snack": "Snacks & Candy",
    "chips": "Snacks & Candy",
    "chip": "Snacks & Candy",
    "candy": "Snacks & Candy",
    "gum": "Snacks & Candy",
    "canned": "Canned Goods",
    "pantry": "Pantry",
    "pasta": "Pantry",
    "sauce": "Pantry",
    "condiment": "Pantry",
    "personal care": "Personal Care",
    "beauty": "Personal Care",
    "health": "Health",
    "household": "Household",
    "clean": "Household",
    "baby": "Baby",
    "pet": "Pet Care",
    "general": "General Merchandise",
    "kitchen": "General Merchandise",
    "outdoor": "General Merchandise",
    "skewer": "General Merchandise",
}


def infer_department(text: str) -> Optional[str]:
    """Identify broad department from text keywords."""
    if not text:
        return None
    text_lower = text.lower()
    for kw, dept in DEPARTMENT_KEYWORDS.items():
        if re.search(r"\b" + re.escape(kw) + r"\b", text_lower):
            return dept
    return None


def infer_category(text: str) -> Optional[str]:
    """Classify a product into a generic commodity category regardless of brand."""
    if not text:
        return None
    for rule in sorted(CATEGORY_RULES, key=lambda r: r.priority):
        if rule.matches(text):
            return rule.category
    return None


ALCOHOL_KEYWORDS = re.compile(
    r"\b(?:wine|chardonnay|cabernet(?:\s+sauvignon)?|pinot\s+(?:noir|grigio)|merlot|sauvignon\s+blanc|"
    r"moscato|prosecco|champagne|sparkling\s+wine|zinfandel|malbec|shiraz|syrah|riesling|"
    r"red\s+blend|white\s+blend|rosé|rose\s+wine|cupcake\s+wine|cupcake\s+vineyards|beer|lager|ipa|pilsner|stout|hard\s+seltzer|cider|"
    r"malt\s+beverage|hard\s+tea|vodka|whiskey|whisky|bourbon|rum|tequila|gin|cognac|liqueur)\b",
    re.IGNORECASE,
)

ALCOHOL_EXCLUSIONS = re.compile(
    r"\b(?:vinegar|ginger\s+ale|bouquet|sauce|glaze|marinade|non-alcoholic|dealcoholized|cake|cupcake(?!\s+(?:wine|vineyards))|donut|bakery|bread|floral)\b",
    re.IGNORECASE,
)


def is_alcohol_deal(deal: Any) -> bool:
    """Check if a deal observation, deal evaluation, or dictionary represents an alcoholic beverage."""
    cat = (
        getattr(deal, "category", None)
        or (deal.get("category") if isinstance(deal, dict) else "")
        or ""
    ).lower()
    if cat in ("wine", "beer", "wine & spirits", "liquor", "spirits"):
        return True

    cname = (
        getattr(deal, "canonical_name", None)
        or (deal.get("canonical_name") if isinstance(deal, dict) else "")
        or getattr(deal, "name", None)
        or (deal.get("name") if isinstance(deal, dict) else "")
        or getattr(deal, "title", None)
        or (deal.get("title") if isinstance(deal, dict) else "")
        or ""
    ).lower()
    brand = (
        getattr(deal, "brand", None)
        or (deal.get("brand") if isinstance(deal, dict) else "")
        or ""
    ).lower()

    full_text = f"{brand} {cname}".strip()
    if not full_text:
        return False

    if ALCOHOL_EXCLUSIONS.search(full_text):
        return False

    if brand in WINE_BRANDS or brand in BEER_SELTZER_BRANDS:
        return True

    if WINE_BRAND_PATTERN.search(full_text) or BEER_SELTZER_BRAND_PATTERN.search(full_text):
        return True

    if ALCOHOL_KEYWORDS.search(full_text):
        return True

    return False
