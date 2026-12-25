"""
cleaner.py
Text cleaning, punctuation normalization, sales noise removal, and store brand registries.
"""

from typing import Iterable, List, Set, Tuple
import re

from .vocabulary import FRESH_MEAT_STORE_BRANDS

CLEAN_SYMBOLS = re.compile(r"[®™©]")
UNICODE_DASHES = re.compile(r"[\u2010\u2011\u2012\u2013\u2014]")


GENERIC_PLACEHOLDER_NAMES: Set[str] = {
    "assorted products",
    "assorted product",
    "assorted varieties",
    "select varieties",
    "selected varieties",
    "mix or match",
    "exclusive",
    "exclusive digital coupon",
    "exclusive digital coupon for u",
    "digital coupon",
    "store coupon",
    "pocket",
    "wrap",
    "egg bites",
    "lunch sandwich",
    "breakfast sandwich",
    "gas rewards",
    "we deliver!",
    "we deliver",
    "baby club savings",
    "baby club",
    "free flu shot",
    "free flu shot + up to $20 off groceries",
    "unlimited same-day delivery",
    "unlimited same-day delivery for $39/year.*",
    "same-day delivery",
    "pick up or delivery",
    "delivery",
    "pick up",
}

# Structural matcher for unbranded umbrella circular labels (e.g. "Assorted Items",
# "Participating Products", "Selected Varieties") without matching specific items
# like "Assorted Holiday Bouquets" or "Assorted Mini Danish 10 ct".
GENERIC_UMBRELLA_PATTERN = re.compile(
    r"^(?:assorted|select(?:ed)?|various|misc(?:ellaneous)?|participating|featured|mix\s+(?:or|and|&)\s+match)"
    r"(?:\s+(?:items?|products?|varieties|brands?|sizes?|flavors?|styles?|kinds?|goods|deals?|offers?|selections?))*$",
    re.IGNORECASE,
)


def is_generic_placeholder(name: str) -> bool:
    """Return True if ``name`` is a non-product promo or unbranded umbrella placeholder."""
    cleaned = (name or "").strip().lower()
    if not cleaned:
        return False
    if cleaned in GENERIC_PLACEHOLDER_NAMES:
        return True
    return bool(GENERIC_UMBRELLA_PATTERN.match(cleaned))

# Packaging, portioning, and promotional sales patterns to clean from canonical names
PACKAGING_SALES_PATTERNS: List[re.Pattern] = [
    re.compile(r",?\s*Sold in (?:a|the)?\s*\d+(?:\.\d+)?\s*(?:lb|oz|ct|bag|package|pkg|box|container)\.?\s*(?:bag|package|pkg|box|container)?(?:\s+for\s+\$\d+(?:\.\d+)?)?(?:\s*(?:each|ea)\b)?(?:\s*Limit\s*\d+)?\.?", re.IGNORECASE),
    re.compile(r",?\s*Sold in (?:a|the) bag", re.IGNORECASE),
    re.compile(r",?\s*Sold by the (?:ea|lb|each|pound)", re.IGNORECASE),
    re.compile(r",?\s*(?:-\s*)?Weight(?:ed)?\s+Between\s+\d+(?:\s*-\s*\d+)?(?:\+|\b)\s*(?:lb|lbs|pound|pounds)?\.?", re.IGNORECASE),
    re.compile(r"\bLimit\s+\d+\b", re.IGNORECASE),
    re.compile(r",?\s*(?:or\s+)?Seasoned(?:\s+\$?\d+(?:\.\d+)?)?(?:\s*(?:lb|each))?\.?", re.IGNORECASE),
    re.compile(r",?\s*(?:Select|Selected)\s+Varieties\b", re.IGNORECASE),
    re.compile(r",?\s*Grade\s+AA?\b", re.IGNORECASE),
    re.compile(r",?\s*-\s*Each(?:\.{2,}.*|\s*\(.*?\))?", re.IGNORECASE),
    re.compile(r"\s*\((?:traditionally\s+comes|approx|locally\s+grown)[^\)]*\)", re.IGNORECASE),
    re.compile(r"\.{2,}.*$", re.IGNORECASE),
    re.compile(r",?\s*(?:-\s*)?\bBUY\s+\d+\s*(?:[•\-\u00a0\s]|GET)\s*(?:GET\s+)?\d+\s+(?:OF\s+EQUAL\s+OR\s+LESSER\s+VALUE\s+)?FREE!?(?:\s+(?:of\s+)?equal(?:\s+or\s+lesser\s+value)?.*)?", re.IGNORECASE),
    re.compile(r",?\s*(?:-\s*)?\bBUY\s+(?:ONE|TWO)\s+GET\s+(?:ONE|TWO)\s+FREE!?(?:\s+(?:of\s+)?equal(?:\s+or\s+lesser\s+value)?.*)?", re.IGNORECASE),
    re.compile(r",?\s*(?:-\s*)?\bBOGO\s+FREE!?(?:\s+(?:of\s+)?equal(?:\s+or\s+lesser\s+value)?.*)?", re.IGNORECASE),
    re.compile(r",?\s*\bBUY\s+\d+\s+GET\s+\d+\s+(?:\d+%\s*OFF|HALF\s+OFF|50%\s*OFF)\b", re.IGNORECASE),
    re.compile(r",?\s*\b(?:MUST\s+BUY|WHEN\s+YOU\s+BUY)\s+\d+(?:\s+OR\s+MORE)?(?:\s*@\s*\$?\d+(?:\.\d{2})?)?(?:\s*(?:EA|EACH))?\b", re.IGNORECASE),
    re.compile(r",?\s*\b(?:WITH\s+)?(?:DIGITAL\s+COUPON|FOR\s*U\s*COUPON|FOR\s*U|JUST\s*FOR\s*U|MEMBER\s+PRICE|WITH\s+CARD)(?:\s*\$?\d+(?:\.\d{2})?)?\b", re.IGNORECASE),
    re.compile(r",?\s*\b(?:SAVE|\$)\s*\d+(?:\.\d{2})?\s+(?:OFF\s+)?(?:WITH\s+)?(?:DIGITAL\s+COUPON|FOR\s*U)\b", re.IGNORECASE),
    re.compile(r",?\s*-\s*\$\d+(?:\.\d{2})?(?:\s*off)?(?:\s*/\s*(?:lb|ea|count|oz|pkg))?\.?\s*(?:DIGITAL\s+COUPON|FOR\s*U|WITH\s+CARD|MEMBER\s+PRICE)?.*$", re.IGNORECASE),
    re.compile(r",?\s*-\s*(?:BONUS\s+BUY\s+SAVINGS\s+)?(?:\d+(?:\.\d{2})?\s*Off|\d+%\s*Off)(?:\s*/\s*(?:lb|ea|count|oz|pkg))?\.?.*$", re.IGNORECASE),
    re.compile(r",?\s*-\s*\d+\s*(?:/|for)\s*\$?\d+(?:\.\d{2})?.*$", re.IGNORECASE),
    re.compile(r",?\s*(?:-\s*)?\$?\d+(?:\.\d{2})?\s*/\s*(?:lb|ea|count|oz|pkg)\.?\s*(?:DIGITAL\s+COUPON|FOR\s*U|WITH\s+CARD|MEMBER\s+PRICE)\b", re.IGNORECASE),
    re.compile(r",?\s*-\s*buy this\b.*?get (?:this|these) FREE\*?.*$", re.IGNORECASE),
    re.compile(r",?\s*-\s*SAVE\s+\$?\d+.*$", re.IGNORECASE),
    re.compile(r",?\s*(?:-\s*)?(?:\$\d+(?:\.\d{2})?\s*(?:/(?:ea|lb|count|oz|pkg)\.?)?\s*)?\bevery\s*day\b.*$", re.IGNORECASE),
    re.compile(r"(?<!\d)\s+-\s+\d+(?:\.\d+)?\s*(?:ct|count|pk|pack)$", re.IGNORECASE),
    re.compile(r",?\s*(?:-\s*)?(?:\d+[-\s]+POINT\s+FREEBIE|FREE\s+(?:.*?\s+)?when\s+you\s+redeem\s+\d+\s+(?:CHOICE\s+)?points?)(?:,?\s*Save\s+(?:at\s+least|up\s+to)?\s*\$?\d+(?:\.\d{2})?)?.*$", re.IGNORECASE),
    re.compile(r",?\s*(?:-\s*)?Save\s+(?:at\s+least|up\s+to)?\s*\$?\d+(?:\.\d{2})?\s*(?:with\s+this\s+week['’]?s\s+meal\s+deal)?.*$", re.IGNORECASE),
]

DISCARD_CHUNK_PATTERN = re.compile(
    r"^(Sold in|Sold by|Limit \d+|Seasoned \$|\$\d+|for \$|each Limit|Select Varieties|Selected Varieties|\d+[-\s]+POINT\s+FREEBIE|Save at least|Save up to)",
    re.IGNORECASE,
)

UNIT_STANDARDIZATION_PATTERNS: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"\b((?:\d+(?:\.\d+)?|\.\d+)(?:\s*-\s*(?:\d+(?:\.\d+)?|\.\d+))?)\s*(?:ct\.?|counts?)\b", re.IGNORECASE), r"\1 ct"),
    (re.compile(r"\b((?:\d+(?:\.\d+)?|\.\d+)(?:\s*-\s*(?:\d+(?:\.\d+)?|\.\d+))?)\s*(?:oz\.?|ounces?)\b", re.IGNORECASE), r"\1 oz"),
    (re.compile(r"\b((?:\d+(?:\.\d+)?|\.\d+)(?:\s*-\s*(?:\d+(?:\.\d+)?|\.\d+))?)\s*(?:lbs?\.?|pounds?)\b", re.IGNORECASE), r"\1 lb"),
    (re.compile(r"\b((?:\d+(?:\.\d+)?|\.\d+)(?:\s*-\s*(?:\d+(?:\.\d+)?|\.\d+))?)\s*(?:gal\.?|gallons?)\b", re.IGNORECASE), r"\1 gal"),
    (re.compile(r"\b((?:\d+(?:\.\d+)?|\.\d+)(?:\s*-\s*(?:\d+(?:\.\d+)?|\.\d+))?)\s*(?:ltr\.?|liters?)\b", re.IGNORECASE), r"\1 ltr"),
    (re.compile(r"\b((?:\d+(?:\.\d+)?|\.\d+)(?:\s*-\s*(?:\d+(?:\.\d+)?|\.\d+))?)\s*(?:qt\.?|quarts?)\b", re.IGNORECASE), r"\1 qt"),
    (re.compile(r"\b((?:\d+(?:\.\d+)?|\.\d+)(?:\s*-\s*(?:\d+(?:\.\d+)?|\.\d+))?)\s*(?:pt\.?|pints?)\b", re.IGNORECASE), r"\1 pt"),
]


# Standard unit measurement standardization
CONTAINER_AFTER_UNIT = re.compile(
    r"\b((?:\d+(?:\.\d+)?|\.\d+)\s*(?:lb|lbs|pound|pounds|oz|fl\s*oz|ct|count|gal|gallon|qt|quart|pt|pint))\s+(?:bags?|pkg|packages?|containers?|boxes?)\b",
    re.IGNORECASE,
)


def build_store_brand_prefix_re(
    extra_brands: Iterable[str] = (),
    *,
    require_whitespace: bool = True,
) -> re.Pattern:
    """Build a compiled prefix regex from canonical FRESH_MEAT_STORE_BRANDS."""
    brands = sorted(set(FRESH_MEAT_STORE_BRANDS) | set(extra_brands), key=len, reverse=True)
    ws = r"\s+" if require_whitespace else r"\s*"
    return re.compile(
        r"^(?:" + "|".join(re.escape(b) for b in brands) + r")" + ws + r"(?:Fresh\s+)?",
        re.IGNORECASE,
    )


def standardize_unit_tokens(text: str) -> str:
    """Standardize unit representations in product text (e.g. '60 Count' -> '60 ct', '16 Ounce' -> '16 oz')."""
    cleaned = text
    for pat, repl in UNIT_STANDARDIZATION_PATTERNS:
        cleaned = pat.sub(repl, cleaned)
    cleaned = CONTAINER_AFTER_UNIT.sub(r"\1", cleaned)
    return cleaned


def normalize_text(text: str) -> str:
    """Strip special symbols, normalize unicode dashes, and extra whitespace."""
    cleaned = UNICODE_DASHES.sub("-", text)
    cleaned = cleaned.replace("\u00a0", " ")
    cleaned = CLEAN_SYMBOLS.sub("", cleaned)
    return " ".join(cleaned.split()).strip()


def clean_sales_notes(text: str, preserve_bulk_pkg: bool = False) -> str:
    """Strip packaging notes, quantity limits, and variant price clauses."""
    cleaned = text
    for pat in PACKAGING_SALES_PATTERNS:
        if preserve_bulk_pkg and "Sold in" in pat.pattern and "for" in pat.pattern:
            continue
        cleaned = pat.sub("", cleaned)
    cleaned = standardize_unit_tokens(cleaned)
    return " ".join(cleaned.split()).strip(" ,.-")


_SEARCH_PROMO_LEAD_RE = re.compile(
    r"^\s*(?:order\s+your|save\s+on|shop\s+our|try\s+our|enjoy\s+our|get\s+your)\b\s*",
    re.IGNORECASE,
)
_SEARCH_STOPWORDS = frozenset({
    "select", "varieties", "flavor", "flavors", "variety", "assorted", "fresh", "made",
})


def clean_search_term(name: str) -> str:
    """Generate a clean, high-precision product search query from a product/deal title."""
    clean = _SEARCH_PROMO_LEAD_RE.sub("", name or "")
    clean = re.sub(
        r"\b\d+(\.\d+)?\s*(oz|lb|ct|pk|count|fl\s*oz|ounce|pound|liter|l|ml|gal)\b.*",
        "",
        clean,
        flags=re.IGNORECASE,
    )
    clean = re.sub(r"[,\(\)\-\:\®\™\.\*\'\"&]", " ", clean)
    clean = re.sub(r"\b(or|and|of|for|with|in)\b", " ", clean, flags=re.IGNORECASE)
    words = [w for w in clean.split() if w.lower() not in _SEARCH_STOPWORDS]
    return " ".join(words[:2]).strip()
