"""
categories.py
Commodity category taxonomy patterns and classification heuristics.
"""

from typing import Optional, List, Tuple, Dict, Any
import re

COMMODITY_PATTERNS: List[Tuple[re.Pattern, str]] = [
    # Dairy / Cheese
    (re.compile(r"\bcream\s+cheese\b", re.IGNORECASE), "Cream Cheese"),
    (re.compile(r"\bshredded\s+cheese\b", re.IGNORECASE), "Shredded Cheese"),
    (re.compile(r"\bsliced\s+cheese\b", re.IGNORECASE), "Sliced Cheese"),
    (re.compile(r"\b(?:chunk|block)\s+cheese\b", re.IGNORECASE), "Chunk Cheese"),
    (re.compile(r"\bstring\s+cheese\b", re.IGNORECASE), "String Cheese"),
    (re.compile(r"\bcheese\b", re.IGNORECASE), "Cheese"),
    (re.compile(r"\b(?:egg\s+)?noodles?\b", re.IGNORECASE), "Pasta"),
    (re.compile(r"\begg\s*rolls?\b", re.IGNORECASE), "Deli"),
    (re.compile(r"\beggs?\b", re.IGNORECASE), "Eggs"),
    (re.compile(r"\b(?:ice\s+cream|frozen\s+dairy\s+dessert|gelato|sorbet)\b", re.IGNORECASE), "Ice Cream"),
    (re.compile(r"(?<!peanut\s)(?<!apple\s)(?<!cookie\s)(?<!cocoa\s)(?<!body\s)\bbutter\b", re.IGNORECASE), "Butter"),
    (re.compile(r"\bmilk\b", re.IGNORECASE), "Milk"),
    (re.compile(r"\byogurt\b", re.IGNORECASE), "Yogurt"),
    (re.compile(r"\bsour\s+cream\b", re.IGNORECASE), "Sour Cream"),
    # Meats & Poultry
    (re.compile(r"\b(?:deli\s+(?:sliced|premium|homestyle)?|lunchmeat|dietz\s*(?:&|and)?\s*watson)\b", re.IGNORECASE), "Deli"),
    (re.compile(r"\bbacon\b", re.IGNORECASE), "Bacon"),
    (re.compile(r"\bsausage\b", re.IGNORECASE), "Sausage"),
    (re.compile(r"\bhot\s*dogs?\b(?!\s*buns?\b)", re.IGNORECASE), "Hot Dogs"),
    (re.compile(r"\bturkey\b(?!\s+hill\b)", re.IGNORECASE), "Turkey"),
    (re.compile(r"\b(?:beef|filet\s+mignon)\b.*\btenderloins?\b|\btenderloins?\b.*\b(?:beef|filet\s+mignon)\b|\bfilet\s+mignon\b|\bbeef\s+tenderloin\b", re.IGNORECASE), "Beef"),
    (re.compile(r"\bpork\b.*\btenderloins?\b|\bpork\s+tenderloin\b", re.IGNORECASE), "Pork Chops"),
    (re.compile(r"\bboneless\b.*\b(?:chicken\s+)?breasts?\b|\b(?:chicken\s+)?breasts?\b.*\bboneless\b", re.IGNORECASE), "Boneless Chicken Breasts"),
    (re.compile(r"\b(?:split|bone-?in)\b.*\b(?:chicken\s+)?breasts?\b|\b(?:chicken\s+)?breasts?\b.*\b(?:split|bone-?in)\b", re.IGNORECASE), "Bone-In Chicken Breasts"),
    (re.compile(r"\b(?:chicken\s+)?breasts?\b", re.IGNORECASE), "Boneless Chicken Breasts"),
    (re.compile(r"\b(?:chicken\s+)?(?:tenders?|tenderloins?)\b", re.IGNORECASE), "Chicken Tenders"),
    (re.compile(r"\bboneless\b.*\b(?:chicken\s+)?thighs?\b|\b(?:chicken\s+)?thighs?\b.*\bboneless\b", re.IGNORECASE), "Boneless Chicken Thighs"),
    (re.compile(r"\b(?:bone-?in\b.*)?(?:chicken\s+)?thighs?\b|\bthighs?\b", re.IGNORECASE), "Bone-In Chicken Thighs"),
    (re.compile(r"\bchicken\s+wings?\b", re.IGNORECASE), "Chicken Wings"),
    (re.compile(r"\bchicken\s+drumsticks?\b", re.IGNORECASE), "Chicken Drumsticks"),
    (re.compile(r"\bwhole\s+chickens?\b", re.IGNORECASE), "Whole Chicken"),
    (re.compile(r"\bchicken\b", re.IGNORECASE), "Chicken"),
    (re.compile(r"\bground\s+beef\b", re.IGNORECASE), "Ground Beef"),
    (re.compile(r"\b(?:pork\s+)?(?:loin\s+)?chops?\b|\bpork\b.*\bchops?\b", re.IGNORECASE), "Pork Chops"),
    (re.compile(r"\b(?:beef\s+)?short\s*ribs?\b|\bbeef\b.*\bribs?\b|\bribs?\b.*\bbeef\b", re.IGNORECASE), "Beef"),
    (re.compile(r"\b(?:pork\s+)?(?:spare\s*ribs?|baby\s*back\s*ribs?|country\s*style\s*ribs?|st\.?\s*louis\s*(?:style\s*)?ribs?)\b|\bpork\b.*\bribs?\b", re.IGNORECASE), "Ribs"),
    (re.compile(r"\bribs?\b", re.IGNORECASE), "Ribs"),
    (re.compile(r"\bsteaks?\b", re.IGNORECASE), "Steak"),
    (re.compile(r"\b(?:bottom|top|eye\s+of)\s+round\b|\bchuck(?:\s+shoulder)?\s+roast\b|\bshoulder\s+roast\b|\brump\s+roast\b|\bpork\s+butt\b|\bpork\s+loin\b|\bhalf\s+pork\s+loin\b|\broasts?\b", re.IGNORECASE), "Roast"),
    (re.compile(r"\bbeef\b", re.IGNORECASE), "Beef"),
    (re.compile(r"\bsalmon\b", re.IGNORECASE), "Salmon"),
    (re.compile(r"\bshrimp\b", re.IGNORECASE), "Shrimp"),
    # Produce
    (re.compile(r"\bpotato(?:es)?\b", re.IGNORECASE), "Potatoes"),
    (re.compile(r"\bapples?\b", re.IGNORECASE), "Apples"),
    (re.compile(r"\bbananas?\b(?!\s+(?:bread|loaf|muffins?|cake|split|chips?|extract|pudding|baby\s+food|puree|pureed|teething|wafers?|softcorn|snack|bars?|twinkies?|yogurt|milk|shake|smoothie|cream\s+pie|peppers?))\b", re.IGNORECASE), "Bananas"),
    (re.compile(r"\bpears?\b", re.IGNORECASE), "Pears"),
    (re.compile(r"\bgrapes?\b", re.IGNORECASE), "Grapes"),
    (re.compile(r"\b(?:soda|coca-cola|pepsi|dr pepper)\b", re.IGNORECASE), "Soda"),
    (re.compile(r"\bpeanuts\b", re.IGNORECASE), "Nuts & Seeds"),
    (re.compile(r"\bavocados?\b", re.IGNORECASE), "Avocados"),
    (re.compile(r"\btomato(?:es)?\b", re.IGNORECASE), "Tomatoes"),
    (re.compile(r"\bstrawberr(?:y|ies)\b", re.IGNORECASE), "Strawberries"),
    (re.compile(r"\bblueberr(?:y|ies)\b", re.IGNORECASE), "Blueberries"),
    (re.compile(r"\bsquash\b", re.IGNORECASE), "Squash"),
    (re.compile(r"\bonions?\b", re.IGNORECASE), "Onions"),
    (re.compile(r"(?<!dr\s)\bpeppers?\b", re.IGNORECASE), "Peppers"),
    (re.compile(r"\bsalad\s+(?:blend|kit|bowl|greens)s?\b|\bsalads?\b|\bgreenhouse\s+grown\b", re.IGNORECASE), "Salad"),
    (re.compile(r"\b(?:salad\s+)?dressings?\b", re.IGNORECASE), "Salad Dressing"),
    # Pantry & Bakery
    (re.compile(r"\b(?:bread|buns?|rolls?)\b", re.IGNORECASE), "Bread"),
    (re.compile(r"\btortillas?\b", re.IGNORECASE), "Tortillas"),
    (re.compile(r"\bpasta\s+sauce\b", re.IGNORECASE), "Pasta Sauce"),
    (re.compile(r"\bpasta\b", re.IGNORECASE), "Pasta"),
    (re.compile(r"\bcoffee\b", re.IGNORECASE), "Coffee"),
    (re.compile(r"\bchips\b", re.IGNORECASE), "Chips"),
    (re.compile(r"\bcrackers?\b|\bcheez-?it\b|\bgoldfish\b|\btriscuit\b|\bwheat\s+thins?\b|\britz\b", re.IGNORECASE), "Crackers"),
    (re.compile(r"\bpopcorn\b", re.IGNORECASE), "Popcorn"),
    (re.compile(r"\bsalsa\b", re.IGNORECASE), "Salsa"),
    (re.compile(r"\bpizzas?\b", re.IGNORECASE), "Pizza"),
    (re.compile(r"\bsoups?\b", re.IGNORECASE), "Soup"),
    (re.compile(r"\bbroth\b", re.IGNORECASE), "Broth"),
    (re.compile(r"\b(?:water|drinking water|spring water)\b", re.IGNORECASE), "Water"),
    (re.compile(r"\b(?:gatorade|propel|powerade|sports drink)\b", re.IGNORECASE), "Sports Drinks"),
    # Candy & Gum
    (re.compile(r"\b(?:chewing\s+|bubble\s+|sugar\s*free\s+)?gum\b(?!\s*(?:care|drop|bearing|tree|arabic|plant|assortment))\b|\b(?:trident|dentyne|hubba\s*bubba|dubble\s*bubble|juicy\s*fruit|doublemint)\b|\b(?:extra|orbit|eclipse|mentos|ice\s*breakers)\s+gum\b", re.IGNORECASE), "Gum"),
    # Adult Beverages / Wine & Beer
    (re.compile(r"\b(?:wine|chardonnay|cabernet(?:\s+sauvignon)?|pinot\s+(?:noir|grigio)|merlot|sauvignon\s+blanc|moscato|rosé|rose\s+wine|prosecco|champagne|sparkling\s+wine|zinfandel|malbec|shiraz|syrah|riesling|red\s+blend|white\s+blend|bogle|menage\s+a\s+trois|m[eé]nage\s+[aà]\s+trois|chloe|nobilo|meiomi|la\s+crema|barefoot|woodbridge|sutter\s+home|yellow\s+tail|cupcake\s+wine|cupcake\s+vineyards|stella\s+rosa|14\s+hands|headsnapper|firefly\s+ridge|josh\s+cellars|lamarca|kim\s+crawford|freixenet|mionetto|unshackled|ghost\s+pines|freakshow|erath|decoy|conundrum|apothic|daou|caymus|kendall-jackson|robert\s+mondavi)\b", re.IGNORECASE), "Wine"),
    (re.compile(r"\b(?:beer|ale|lager|ipa|stout|pilsner|hard\s+seltzer|cider|budweiser|bud\s+light|bud\s+miller|bud\s+coors|miller\s+lite|coors\s+light|michelob(?:\s+ultra)?|shiner|corona|modelo|dos\s+equis|pacifico|heineken|yuengling|white\s+claw|truly|twisted\s+tea|angry\s+orchard|topo\s+chico\s+hard|malt\s+beverage|hard\s+tea)\b", re.IGNORECASE), "Beer"),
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
    """Classify a product into a generic commodity category irregardless of brand."""
    if not text:
        return None
    for pat, cat in COMMODITY_PATTERNS:
        if pat.search(text):
            return cat
    return None


WINE_BRANDS = {
    "lamarca", "kim crawford", "freixenet", "mionetto", "josh cellars", "josh",
    "headsnapper", "unshackled", "ghost pines", "freakshow", "erath", "decoy",
    "conundrum", "kendall-jackson", "chateau ste michelle", "chateau ste. michelle",
    "robert mondavi", "barefoot", "woodbridge", "sutter home", "yellow tail",
    "stella rosa", "14 hands", "andre", "firefly ridge", "menage a trois",
    "ménage à trois", "chloe", "nobilo", "meiomi", "la crema", "bogle", "apothic",
    "daou", "caymus",
}

BEER_SELTZER_BRANDS = {
    "bud", "budweiser", "bud light", "miller", "miller lite", "coors", "coors light",
    "michelob", "michelob ultra", "shiner", "corona", "modelo", "dos equis", "pacifico",
    "heineken", "yuengling", "samuel adams", "sam adams", "blue moon", "stella artois",
    "white claw", "truly", "twisted tea", "angry orchard", "topo chico hard",
}

ALCOHOL_KEYWORDS = re.compile(
    r"\b(?:wine|chardonnay|cabernet(?:\s+sauvignon)?|pinot\s+(?:noir|grigio)|merlot|sauvignon\s+blanc|"
    r"moscato|prosecco|champagne|sparkling\s+wine|zinfandel|malbec|shiraz|syrah|riesling|"
    r"red\s+blend|white\s+blend|rosé|rose\s+wine|cupcake\s+wine|cupcake\s+vineyards|beer|lager|ipa|pilsner|stout|hard\s+seltzer|cider|"
    r"malt\s+beverage|hard\s+tea|vodka|whiskey|whisky|bourbon|rum|tequila|gin|cognac|liqueur)\b",
    re.IGNORECASE,
)

ALCOHOL_EXCLUSIONS = re.compile(
    r"\b(?:vinegar|ginger\s+ale|bouquet|sauce|glaze|marinade|non-alcoholic|dealcoholized|cake|cupcake|donut|bakery|bread|floral)\b",
    re.IGNORECASE,
)

WINE_BRAND_PATTERN = re.compile(
    r"\b(?:" + "|".join(re.escape(b) for b in sorted(WINE_BRANDS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)

BEER_SELTZER_BRAND_PATTERN = re.compile(
    r"\b(?:" + "|".join(re.escape(b) for b in sorted(BEER_SELTZER_BRANDS, key=len, reverse=True)) + r")\b",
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
