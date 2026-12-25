"""
expander.py
Linguistic expansions for coordinated nouns, colors, variety lists, and multi-item deal strings.
"""

from typing import List, Tuple
import re
from .units import UNIT_PATTERN
from .vocabulary import (
    STORE_BRANDS,
    NATIONAL_BRANDS,
    COMMON_HEAD_NOUNS_PATTERN,
    KNOWN_HEAD_NOUN_WORDS,
    FOOD_KEYWORDS,
)

ALL_PREFIX_BRANDS = STORE_BRANDS + [b for b in NATIONAL_BRANDS if b not in STORE_BRANDS]

# Disaggregation delimiters (e.g. "Item A, Item B or Item C")
SPLIT_PATTERN = re.compile(r"\s+or\s+|\s*,\s*(?=[A-Z0-9])", re.IGNORECASE)

# Coordinated meat/poultry cut patterns where a shared prefix/suffix applies to both
COORD_PATTERN = re.compile(
    r"^(.*?)\b(Breasts|Thighs|Drumsticks|Wings|Tenders|Tenderloins|Pork Chops|Pork Loin Chops|Pork Spare Ribs|Whole Chickens)\s+or\s+(Breasts|Thighs|Drumsticks|Wings|Tenders|Tenderloins|Pork Chops|Pork Loin Chops|Pork Spare Ribs|Whole Chickens)\b(.*)$",
    re.IGNORECASE,
)

# Produce color/variety coordinated patterns: e.g. "Red or Green Grapes", "Yellow or Zucchini Squash"
COLOR_OR_NOUN_PATTERN = re.compile(
    r"^(.*?)\b(Red|Green|Yellow|Zucchini|Black|White|Seedless|Baking|Sweet|Russet)\s+or\s+(Red|Green|Yellow|Zucchini|Black|White|Seedless|Baking|Sweet|Russet)\s+(Grapes?|Squash|Potato(?:es)?|Apple(?:s)?|Pear(?:s)?|Onion(?:s)?|Pepper(?:s)?)\b(.*)$",
    re.IGNORECASE,
)

# Prefix coordination for packaged items: e.g. "Premier Protein Frozen Pancakes or Waffles"
PREFIX_COORD_PATTERN = re.compile(
    r"^(.*?\b(?:Frozen|Protein|Organic|Natural|Fresh))\s+(Pancakes|Waffles|Bars|Treats|Burgers|Pizzas)\s+or\s+(Pancakes|Waffles|Bars|Treats|Burgers|Pizzas)\b(.*)$",
    re.IGNORECASE,
)

# Coordinated adjective/cut styles for cheese, produce, or meat: e.g. "Shredded or Chunk Cheese"
ADJECTIVE_OR_NOUN_PATTERN = re.compile(
    r"^(.*?)\b(Shredded|Chunk|Sliced|Block|String|Grated|Crumbled|Whole|Diced|Crushed|Salted|Unsalted)\s+or\s+(Shredded|Chunk|Sliced|Block|String|Grated|Crumbled|Whole|Diced|Crushed|Salted|Unsalted)\s+(Cheese|Cheddar|Mozzarella|Swiss|Provolone|Baby\s+Bella\s+Mushrooms|Mushrooms|Tomato(?:es)?|Butter|Potato(?:es)?)\b(.*)$",
    re.IGNORECASE,
)


def expand_chunk(chunk: str) -> List[str]:
    """Expand a single chunk, handling coordinated patterns like 'Breasts or Thighs' or simple 'or' splits."""
    chunk = re.sub(r"^(?:or|and)\s+", "", chunk.strip(), flags=re.IGNORECASE).strip(" ,.-")
    if not chunk:
        return []

    # 1. Check color/variety noun: "O Organics Red or Green Grapes" or "Yellow or Zucchini Squash"
    color_match = COLOR_OR_NOUN_PATTERN.match(chunk)
    if color_match:
        pre = color_match.group(1).strip()
        o1 = color_match.group(2).strip()
        o2 = color_match.group(3).strip()
        noun = color_match.group(4).strip()
        post = color_match.group(5).strip()
        item1 = f"{pre} {o1} {noun}".strip()
        item2 = f"{pre} {o2} {noun}".strip()
        results = [item1, item2]
        if post:
            for sub in expand_chunk(post):
                results.append(sub)
        return results

    # 2. Check adjective/cut noun: "Our Brand Shredded or Chunk Cheese"
    adj_match = ADJECTIVE_OR_NOUN_PATTERN.match(chunk)
    if adj_match:
        pre = adj_match.group(1).strip()
        p_str = f"{pre} " if pre else ""
        o1 = adj_match.group(2).strip()
        o2 = adj_match.group(3).strip()
        noun = adj_match.group(4).strip()
        post = adj_match.group(5).strip()
        item1 = f"{p_str}{o1} {noun}".strip()
        item2 = f"{p_str}{o2} {noun}".strip()
        results = [item1, item2]
        if post:
            for sub in expand_chunk(post):
                results.append(sub)
        return results

    # 2. Check prefix coordination: "Premier Protein Frozen Pancakes or Waffles"
    pref_match = PREFIX_COORD_PATTERN.match(chunk)
    if pref_match:
        prefix = pref_match.group(1).strip()
        opt1 = pref_match.group(2).strip()
        opt2 = pref_match.group(3).strip()
        suffix = pref_match.group(4).strip()
        return [f"{prefix} {opt1} {suffix}".strip(), f"{prefix} {opt2} {suffix}".strip()]

    # 3. Check meat cut coordination
    coord_match = COORD_PATTERN.match(chunk)
    if coord_match:
        prefix = coord_match.group(1).strip()
        opt1 = coord_match.group(2).strip()
        opt2 = coord_match.group(3).strip()
        suffix = coord_match.group(4).strip()

        prefix_splits = [s.strip() for s in SPLIT_PATTERN.split(prefix) if len(s.strip()) > 3]
        if len(prefix_splits) > 1:
            common_prefix = prefix_splits[-1]
            prior_items = prefix_splits[:-1]
        else:
            common_prefix = prefix
            prior_items = []

        item1 = f"{common_prefix} {opt1} {suffix}".strip()
        item2 = f"{common_prefix} {opt2} {suffix}".strip()
        return prior_items + [item1, item2]

    # 4. Standard split if no coordination matched.
    # Guard: Keep single combo container phrases together (e.g. "Fruit or Vegetable Tray", "Meat and Cheese Platter")
    if re.search(r"\s+or\s+", chunk, re.IGNORECASE):
        parts = re.split(r"\s+or\s+", chunk, flags=re.IGNORECASE)
        last_words = parts[-1].strip().split()
        last_w = last_words[-1].lower() if last_words else ""
        if last_w in ("tray", "trays", "platter", "platters", "bowl", "bowls", "basket", "baskets"):
            first_words = [w.lower().strip(" ,.-") for w in parts[0].split() if w]
            first_has_head = any(w in KNOWN_HEAD_NOUN_WORDS or (w.endswith("s") and w[:-1] in KNOWN_HEAD_NOUN_WORDS) for w in first_words)
            if not first_has_head:
                return [chunk]

    splits = [s.strip() for s in SPLIT_PATTERN.split(chunk) if len(s.strip()) >= 3]
    if len(splits) > 1:
        splits = distribute_head_noun_splits(splits)
        all_expanded = []
        for s in splits:
            all_expanded.extend(expand_chunk(s))
        return all_expanded

    return [chunk]


def distribute_head_noun_splits(splits: List[str]) -> List[str]:
    """
    If the final split in a coordinate list ends with a head noun/suffix
    while preceding splits are bare brands or adjectives lacking a head noun,
    distribute the head noun/suffix to the preceding splits.
    e.g. ['CLIF', 'LUNA Bars'] -> ['CLIF Bars', 'LUNA Bars']
    e.g. ['Bud', 'Miller', 'Coors Beer'] -> ['Bud Beer', 'Miller Beer', 'Coors Beer']
    e.g. ['CLIF', 'LUNA', 'Builders Bars 1.69-2.40 oz'] -> ['CLIF Bars 1.69-2.40 oz', 'LUNA Bars 1.69-2.40 oz', 'Builders Bars 1.69-2.40 oz']
    """
    if len(splits) < 2:
        return splits

    last = splits[-1].strip()
    words = last.split()
    if not words:
        return splits

    # Identify trailing head noun + optional size
    head_idx = None
    for idx, w in enumerate(words):
        w_clean = w.lower().strip(" ,.-")
        if w_clean in KNOWN_HEAD_NOUN_WORDS or (w_clean.endswith("s") and w_clean[:-1] in KNOWN_HEAD_NOUN_WORDS):
            head_idx = idx
            break

    if head_idx is None:
        return splits

    suffix = " ".join(words[head_idx:])

    res = []
    for s in splits[:-1]:
        s_words = [w.lower().strip(" ,.-") for w in s.split()]
        has_head = any(w in KNOWN_HEAD_NOUN_WORDS or (w.endswith("s") and w[:-1] in KNOWN_HEAD_NOUN_WORDS) for w in s_words)
        if not has_head:
            res.append(f"{s} {suffix}".strip())
        else:
            res.append(s)
    res.append(last)
    return res


_CONTAINER_UNIT_WORDS = frozenset({
    "gallon", "gal", "half-gallon", "quart", "qt", "pint", "pt",
    "liter", "ltr", "oz", "lb", "lbs", "ct", "pk", "pack", "count",
})
_SIZE_SUFFIX_RE = r"(?:\s+((?:(?:\d+(?:\.\d+)?|\.\d+)(?:\s*-\s*(?:\d+(?:\.\d+)?|\.\d+))?)\s*(?:oz|ounce|lb|pound|ct|count|pk|pack|qt|pt|gal)\.?))?"
_PROD_NOUNS = "Apples|Potatoes|Grapes|Pears|Citrus|Squash|Tomatoes|Onions|Peppers"
_PROD_NOUN_SUFFIXES = ("apples", "potatoes", "grapes", "pears", "citrus", "squash", "tomatoes", "onions", "peppers")


def _has_head_noun_or_container(token: str) -> bool:
    """Return True if a modifier token already contains a known head noun or container unit word."""
    words = [w.lower().strip(" ,.-") for w in token.split()]
    if any(w in KNOWN_HEAD_NOUN_WORDS or (w.endswith("s") and w[:-1] in KNOWN_HEAD_NOUN_WORDS) for w in words):
        return True
    return bool(words and words[-1] in _CONTAINER_UNIT_WORDS)


def _is_valid_shared_head_noun_match(prefix: str, variants: Tuple[str, ...]) -> bool:
    """Guard shared-head-noun expansion against absorbing units, head nouns, or container words."""
    if any(UNIT_PATTERN.search(v) for v in variants):
        return False
    if prefix:
        if UNIT_PATTERN.search(prefix):
            return False
        p_words = [w.lower().strip(" ,.-") for w in prefix.split()]
        if any(w in KNOWN_HEAD_NOUN_WORDS or (w.endswith("s") and w[:-1] in KNOWN_HEAD_NOUN_WORDS) for w in p_words):
            return False
    return not any(_has_head_noun_or_container(v) for v in variants)


def _expand_simple_boundaries(text: str) -> str:
    """Stage 1: Normalize packaging alternatives and insert missing punctuation boundaries."""
    text = re.sub(r"\b(?:Cans|Bottles)\s+or\s+(?:Bottles|Cans)\b", "Cans/Bottles", text, flags=re.IGNORECASE)
    text = re.sub(
        r"\b(Colored\s+Bell\s+Peppers?|Bell\s+Peppers?)\s+Red,\s*Yellow,\s*(?:and\s+|or\s+)?Orange\b",
        r"\1",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"\b((?:Salad|Chopped)\s+Kits?)\s+(Signature\s+SELECT|Our\s+Brand|Dole)\b",
        r"\1, \2",
        text,
        flags=re.IGNORECASE,
    )
    return text


def _expand_poultry_cuts_stage(text: str) -> str:
    """Stage 2: Expand coordinated poultry cuts ('<Prefix> Chicken Breasts, Thin Sliced or Tenders')."""
    def _expand(m):
        prefix, c2, c3 = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
        base = re.sub(
            r"\b(?:Boneless\s+Skinless|Boneless|Bone-In)?\s*(?:Chicken\s+Breasts?|Whole\s+Chickens?|Breasts?)\b",
            "",
            prefix,
            flags=re.IGNORECASE,
        ).strip()
        b_str = f"{base} " if base else ""
        if "thin" in c2.lower():
            p_prefix = prefix.replace("Chicken Breasts", "").replace("Breasts", "").strip()
            item2 = " ".join(f"{p_prefix} Thin Sliced Chicken Breasts".split())
        else:
            item2 = f"{b_str}Chicken {c2}".strip()
        item3 = f"{b_str}Chicken {c3}".strip()
        return f"{prefix} or {item2} or {item3}"

    return re.sub(
        r"\b([A-Za-z0-9'\s]+?\b(?:Fresh\s+)?(?:Chicken\s+)?(?:Breasts?|Whole\s+Chickens?)),\s*(Thin\s+Sliced(?:\s+Breasts?)?|Thighs|Drumsticks|Wings|Tenders|Cutlets)\s+or\s+(Thighs|Drumsticks|Wings|Tenders|Cutlets)\b",
        _expand,
        text,
        flags=re.IGNORECASE,
    )


_BEEF_CUT_PATTERNS = (
    r"Chuck\s+Shoulder\s+Roast(?:\s+Bone-in)?",
    r"Shoulder\s+Roast(?:\s+Bone-in)?",
    r"Beef\s+Short\s+Ribs?(?:\s+Bone-in)?",
    r"Short\s+Ribs?(?:\s+Bone-in)?",
    r"Bottom\s+Round(?:\s+Roast)?",
    r"Top\s+Round(?:\s+Roast)?",
    r"Eye\s+of\s+Round(?:\s+Roast)?",
    r"Sirloin\s+Tip(?:\s+Roast)?",
    r"Chuck(?:\s+Roast)?",
    r"Rump(?:\s+Roast)?",
    r"Tri-Tip(?:\s+Roast)?",
    r"Ribeye(?:\s+Steak)?",
    r"Strip\s+Steak",
    r"T-Bone(?:\s+Steak)?",
)
_BEEF_CUTS_OR = "|".join(_BEEF_CUT_PATTERNS)
_BEEF_PREFIX_RE = re.compile(
    rf"\b(USDA\s+Choice(?:\s+Beef)?|USDA\s+Prime(?:\s+Beef)?|USDA\s+Select(?:\s+Beef)?|Certified\s+Angus\s+Beef|Chairman's\s+Reserve(?:\s+Beef)?)\s+"
    rf"((?:(?:{_BEEF_CUTS_OR})(?:,\s*|\s+or\s+))+)"
    rf"({_BEEF_CUTS_OR})\b",
    re.IGNORECASE,
)
_BEEF_CUT_NORMALIZERS = (
    (re.compile(r"^(?:Beef\s+)?Short\s+Ribs?(?:\s+Bone-?in)?$", re.IGNORECASE), lambda _m: "Short Ribs"),
    (re.compile(r"^(?:Bottom|Top|Eye\s+of)\s+Round$", re.IGNORECASE), lambda m: f"{m.group(0)} Roast"),
    (re.compile(r"^Chuck$", re.IGNORECASE), lambda _m: "Chuck Roast"),
    (re.compile(r"^Rump$", re.IGNORECASE), lambda _m: "Rump Roast"),
    (re.compile(r"^Sirloin\s+Tip$", re.IGNORECASE), lambda _m: "Sirloin Tip Roast"),
)


def _expand_beef_cuts_stage(text: str) -> str:
    """Stage 3: Expand coordinated USDA beef cut & roast listings."""
    def _normalize_cut(cut: str) -> str:
        for pat, repl in _BEEF_CUT_NORMALIZERS:
            m_cut = pat.search(cut)
            if m_cut:
                return repl(m_cut)
        return re.sub(r"\bBone-in\b", "Bone-In", cut, flags=re.IGNORECASE)

    def _expand(m):
        prefix = m.group(1).strip()
        if not re.search(r"\bbeef\b", prefix, re.IGNORECASE):
            prefix = f"{prefix} Beef"
        middle = re.sub(r"\s+or\s*$", "", m.group(2).strip(), flags=re.IGNORECASE).strip()
        parts = [p.strip() for p in re.split(r",\s*|\s+or\s+", middle) if p.strip()]
        if m.group(3).strip():
            parts.append(m.group(3).strip())
        return " or ".join(f"{prefix} {_normalize_cut(c)}" for c in parts)

    return _BEEF_PREFIX_RE.sub(_expand, text)


def _expand_salad_kits_stage(text: str) -> str:
    """Stage 4: Separate Greenhouse Grown boundaries and expand salad blend/kit/bowl lists."""
    text = re.sub(
        r"\b(Greenhouse\s+Grown)\s+(Dole|Bolthouse|NatureSweet|Fresh\s+Express|Taylor\s+Farms|Our\s+Brand|Earthbound\s+Farm)\b",
        r"\1, \2",
        text,
        flags=re.IGNORECASE,
    )
    salad_brand = r"(?:(?!or\b|and\b|Salad\b|Blend\b|Kit\b|Bowl\b)[A-Za-z0-9'&]+(?:\s+(?!or\b|and\b|Salad\b|Blend\b|Kit\b|Bowl\b)[A-Za-z0-9'&]+)*)"
    salad_compound = r"(?:Salad\s+(?:Blends?|Kits?|Bowls?)(?:\s+or\s+(?:Salad\s+)?(?:Blends?|Kits?|Bowls?))?|(?:Salad\s+)?(?:Blends?|Kits?|Bowls?)\s+or\s+(?:Salad\s+)?(?:Blends?|Kits?|Bowls?)|Salad\s+(?:Blends?|Kits?|Bowls?))"

    def _protect_or(s: str) -> str:
        return re.sub(r"\s+or\s+", "__OR__", s, flags=re.IGNORECASE)

    text = re.sub(
        rf"\b({salad_brand}),\s*({salad_brand})\s+or\s+({salad_brand})\s+({salad_compound})\b",
        lambda m: f"{m.group(1).strip()} {_protect_or(m.group(4).strip())} or {m.group(2).strip()} {_protect_or(m.group(4).strip())} or {m.group(3).strip()} {_protect_or(m.group(4).strip())}",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        rf"\b({salad_brand})\s+or\s+({salad_brand})\s+({salad_compound})\b",
        lambda m: f"{m.group(1).strip()} {_protect_or(m.group(3).strip())} or {m.group(2).strip()} {_protect_or(m.group(3).strip())}",
        text,
        flags=re.IGNORECASE,
    )
    return text


def _expand_shared_head_nouns_stage(text: str) -> str:
    """Stage 5: Right-distribute shared head nouns over coordinated modifiers (trios then pairs)."""
    def _expand_coord_prep(m):
        prefix = m.group(1).strip()
        p_str = f"{prefix} " if prefix else ""
        return f"{p_str}{m.group(2).strip()} {m.group(4).strip()} or {p_str}{m.group(3).strip()} {m.group(4).strip()}"

    text = re.sub(
        r"\b((?:(?!or\b|and\b)[A-Za-z0-9'\-]+\s+)??)([A-Za-z]+)\s+or\s+([A-Za-z]+)\s+((?:Baby\s+Bella\s+|White\s+|Portabella\s+|Button\s+)?(?:parfaits?|mushrooms?|crusts?|tortillas?))\b",
        _expand_coord_prep,
        text,
        flags=re.IGNORECASE,
    )

    var_tok = r"(?:(?!or\b|and\b)[A-Za-z0-9'\-]+(?:\s+(?!or\b|and\b)[A-Za-z0-9'\-]+)?)"

    def _expand_trio(m):
        prefix = m.group(1).strip()
        v1, v2, v3, noun = m.group(2).strip(), m.group(3).strip(), m.group(4).strip(), m.group(5).strip()
        s_str = f" {m.group(6).strip()}" if m.group(6) else ""
        if not _is_valid_shared_head_noun_match(prefix, (v1, v2, v3)):
            return m.group(0)
        p_brand = prefix
        for b in ALL_PREFIX_BRANDS:
            full_lead = f"{prefix} {v1}".strip()
            if full_lead.lower().startswith(b.lower()) and not v2.lower().startswith(b.lower()):
                p_brand, v1 = b, full_lead[len(b):].strip()
                break
            if v1.lower().startswith(b.lower() + " "):
                p_brand, v1 = b, v1[len(b):].strip()
                break
        p_str = f"{p_brand} " if p_brand else ""
        return f"{p_str}{v1} {noun}{s_str} or {p_str}{v2} {noun}{s_str} or {p_str}{v3} {noun}{s_str}"

    text = re.sub(
        rf"\b((?:(?!or\b|and\b)[A-Za-z0-9'\-]+\s+)??)({var_tok}),\s*({var_tok})\s+or\s+({var_tok})\s+({COMMON_HEAD_NOUNS_PATTERN}){_SIZE_SUFFIX_RE}\b",
        _expand_trio,
        text,
        flags=re.IGNORECASE,
    )

    def _expand_pair(m):
        prefix = m.group(1).strip()
        v1, v2, noun = m.group(2).strip(), m.group(3).strip(), m.group(4).strip()
        s_str = f" {m.group(5).strip()}" if m.group(5) else ""
        if not _is_valid_shared_head_noun_match(prefix, (v1, v2)):
            return m.group(0)
        p_brand = prefix
        for b in ALL_PREFIX_BRANDS:
            full_lead = f"{prefix} {v1}".strip()
            if full_lead.lower().startswith(b.lower()) and not v2.lower().startswith(b.lower()):
                p_brand, v1 = b, full_lead[len(b):].strip()
                break
            if (prefix.lower().startswith(b.lower()) or v1.lower().startswith(b.lower())) and not v2.lower().startswith(b.lower()):
                p_brand = b
                if v1.lower().startswith(b.lower()):
                    rem_w = v1[len(b):].strip().split()
                    v1 = " ".join(rem_w)
                    if len(rem_w) > 1:
                        v2 = f"{' '.join(rem_w[:-1])} {v2}".strip()
                break
        if not p_brand and len(v1.split()) > len(v2.split()):
            v1_w = v1.split()
            lead_len = len(v1_w) - len(v2.split())
            p_brand, v1 = " ".join(v1_w[:lead_len]), " ".join(v1_w[lead_len:])
        p_str = f"{p_brand} " if p_brand else ""
        return f"{p_str}{v1} {noun}{s_str} or {p_str}{v2} {noun}{s_str}"

    return re.sub(
        rf"\b((?:(?!or\b|and\b)[A-Za-z0-9'\-]+\s+)??)({var_tok})\s+or\s+({var_tok})\s+({COMMON_HEAD_NOUNS_PATTERN}){_SIZE_SUFFIX_RE}\b",
        _expand_pair,
        text,
        flags=re.IGNORECASE,
    )


def _expand_units_and_brands_stage(text: str) -> str:
    """Stage 6: Expand shared unit alternatives, produce prefixes, brand trios, cheese pairs, and brand-size pairs."""
    text = re.sub(
        r"\b([A-Za-z0-9'\s]+?\b)\s+((?:\d+(?:\.\d+)?|\.\d+)\s*(?:lb|oz|ct|count|pk|pack|qt|pt|gal)\.?)\s+or\s+((?:\d+(?:\.\d+)?|\.\d+)\s*(?:lb|oz|ct|count|pk|pack|qt|pt|gal)\.?)\b",
        r"\1 \2 or \1 \3",
        text,
        flags=re.IGNORECASE,
    )

    var_tok = r"(?:(?!or\b|and\b|" + _PROD_NOUNS + r")[A-Za-z0-9']+(?:\s+(?!or\b|and\b|" + _PROD_NOUNS + r")[A-Za-z0-9']+)?)"
    text = re.sub(
        rf"\b((?:[A-Za-z0-9']+\s+)*(?:Apples|Potatoes|Grapes|Pears|Citrus|Squash))\s+({var_tok}(?:,\s*{var_tok})+)\s+or\s+({var_tok})\b",
        lambda m: " or ".join(
            f"{m.group(1).strip()} {p.strip()}"
            for p in [x.strip() for x in m.group(2).split(",") if x.strip()] + [m.group(3).strip()]
        ),
        text,
        flags=re.IGNORECASE,
    )

    brands_pat = "|".join(re.escape(b) for b in ALL_PREFIX_BRANDS)
    brand_prefix_pat = rf"(?:(?:{brands_pat})\s+)?(?:{brands_pat})"
    size_pat = r"(?:(?:\d+(?:\.\d+)?|\.\d+)(?:\s*-\s*(?:\d+(?:\.\d+)?|\.\d+))?\s*(?:oz|ounce|ct|count|lb|lbs|pound|pk|pack|gal|gallon|qt|quart|pt|pint|ltr|liter|ml)\b\.?)"
    item_tok = r"[A-Za-z0-9'\-]+(?:\s+[A-Za-z0-9'\-]+){0,2}"

    def _expand_brand_trio(m):
        lead, i1, i2, i3 = m.group(1).strip(), m.group(2).strip(), m.group(3).strip(), m.group(4).strip()
        s_str = f" {m.group(5).strip()}" if m.group(5) else ""
        if any(lead.lower().endswith(p) for p in _PROD_NOUN_SUFFIXES):
            return m.group(0)
        if UNIT_PATTERN.search(i1) or UNIT_PATTERN.search(i2):
            return m.group(0)
        return f"{lead} {i1}{s_str} or {lead} {i2}{s_str} or {lead} {i3}{s_str}"

    text = re.sub(
        rf"\b({brand_prefix_pat})\s+({item_tok}),\s*({item_tok})\s+or\s+({item_tok})(?:\s+({size_pat}))?(?=\s+or\s+|\s*,\s*|$)",
        _expand_brand_trio,
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"\b((?:[A-Za-z0-9'\s]+\s+)?)(Chunk|Shredded|Sliced|String|Block)\s+Cheese\s+(Chunk|Shredded|Sliced|String|Block)\s+Cheese\s+((?:(?:\d+(?:\.\d+)?|\.\d+)(?:\s*-\s*(?:\d+(?:\.\d+)?|\.\d+))?)\s*(?:oz|ounce|lb|pound|ct|count|pk|pack))\b",
        r"\1\2 Cheese \4 or \1\3 Cheese \4",
        text,
        flags=re.IGNORECASE,
    )

    def _expand_brand_size(m):
        b1, b2, size = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
        if not any(b.lower() in (br.lower() for br in ALL_PREFIX_BRANDS) for b in (b1, b2)):
            return m.group(0)
        if any(w.lower() in FOOD_KEYWORDS for w in b1.split() + b2.split()):
            return m.group(0)
        if len(b1.split()) > 2 or len(b2.split()) > 2:
            return m.group(0)
        if not UNIT_PATTERN.search(b1) and len(b1) > 2 and len(b2) > 2:
            return f"{b1} {size}, {b2} {size}"
        return m.group(0)

    return re.sub(
        r"\b([A-Za-z0-9'\s]+?)(?:\s+or\s+|\s*,\s*)([A-Za-z0-9'\s]+?)\s+((?:(?:\d+(?:\.\d+)?|\.\d+)(?:\s*-\s*(?:\d+(?:\.\d+)?|\.\d+))?)\s*(?:oz|ounce|lb|pound|ct|count|pk|pack|ltr|liter|quart|qt|pint|pt|gal|gallon|ml)\b[^\,]*?)(?=\s+or\s+[A-Z]|,\s*[A-Z]|$)",
        _expand_brand_size,
        text,
        flags=re.IGNORECASE,
    )


# Explicit, ordered pure text-rewrite pipeline (each stage is str -> str, zero hidden state).
PRE_EXPANSION_STAGES = (
    _expand_simple_boundaries,
    _expand_poultry_cuts_stage,
    _expand_beef_cuts_stage,
    _expand_salad_kits_stage,
    _expand_shared_head_nouns_stage,
    _expand_units_and_brands_stage,
)


def pre_expand_deal_string(name: str) -> str:
    """Pre-process and expand compound lists through the ordered pure PRE_EXPANSION_STAGES."""
    cleaned_name = name
    for stage in PRE_EXPANSION_STAGES:
        cleaned_name = stage(cleaned_name)
    return cleaned_name
