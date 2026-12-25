"""
promo_patterns.py
Declarative promotion data model (PromoInfo) and compiled regex patterns
used by PromoExtractor.
"""

from dataclasses import dataclass
import re
from typing import Optional


@dataclass
class PromoInfo:
    promo_type: str  # Canonical PromoType value (see contracts.promo_types.PromoType)
    promo_detail: str  # e.g., 'BUY 2 GET 2 FREE', 'MUST BUY 4 @ $2.49', '2 FOR $5.00'
    buy_qty: Optional[int] = None
    free_qty: Optional[int] = None
    discount_pct: Optional[float] = None  # e.g., 50.0 for Buy 1 Get 1 50% off or 25% Off
    qualifying_qty: int = 1
    stated_unit_price: Optional[float] = None
    stated_total_price: Optional[float] = None
    coupon_price: Optional[float] = None
    coupon_discount: Optional[float] = None
    points_cost: Optional[int] = None  # e.g., 75, 100, 175
    points_saved_val: Optional[float] = None  # e.g., 1.89, 2.79, 5.00
    points_bonus: Optional[int] = None  # e.g., 300
    points_multiplier: Optional[float] = None  # e.g., 10.0 for 10x
    spend_threshold: Optional[float] = None  # e.g., 20.00
    est_reward_val: Optional[float] = None  # e.g., estimated dollar value of bonus points
    est_net_price: Optional[float] = None  # e.g., spend_threshold - est_reward_val


# 1. BOGO Patterns
# "BUY 2 GET 2 FREE", "BUY 1 GET 1 FREE", "BUY 2 GET 3 FREE", "BUY 5 GET 1 FREE"
BOGO_PATTERN = re.compile(
    r"\bBUY\s+(\d+|ONE|TWO|THREE|FOUR|FIVE|SIX)\s+GET\s+(\d+|ONE|TWO|THREE|FOUR|FIVE|SIX)\s+(?:OF\s+EQUAL\s+OR\s+LESSER\s+VALUE\s+)?(?:MUST\s+BUY\s+LIKE\s+BRAND\s+)?FREE\b",
    re.IGNORECASE,
)
# "BUY 1 GET 1 50% OFF", "BUY 1 GET 1 HALF OFF"
BOGO_DISCOUNT_PATTERN = re.compile(
    r"\bBUY\s+(\d+|ONE|TWO|THREE|FOUR)\s+GET\s+(\d+|ONE|TWO|THREE|FOUR)\s+(?:AT\s+)?(?:(\d+)%\s*OFF|HALF\s+OFF|50%\s*OFF)\b",
    re.IGNORECASE,
)
# Generic "BOGO FREE" or "BUY ONE GET ONE FREE"
GENERIC_BOGO_PATTERN = re.compile(
    r"\b(?:BOGO\s+FREE|BUY\s+ONE\s+GET\s+ONE\s+FREE)\b",
    re.IGNORECASE,
)

# 2. Must Buy / Minimum Quantity Patterns
# "MUST BUY 4 @ $2.49", "WHEN YOU BUY 4 $2.49 EA", "MUST BUY 3 OR MORE $1.99 EA"
MUST_BUY_PRICE_PATTERN = re.compile(
    r"\b(?:MUST\s+BUY|WHEN\s+YOU\s+BUY|BUY)\s+(\d+)(?:\s+OR\s+MORE)?\s*(?:@|at|for|only|pay|,|-|\s)*\s*(?:@|\$)\s*(\d+(?:\.\d{2})?)(?:\s*(?:EA|EACH))?\b",
    re.IGNORECASE,
)
# "MUST BUY 4", "WHEN YOU BUY 4" (without explicit unit price)
MUST_BUY_QTY_ONLY_PATTERN = re.compile(
    r"\b(?:MUST\s+BUY|WHEN\s+YOU\s+BUY)\s+(\d+)\b",
    re.IGNORECASE,
)
# "2 FOR $5", "3 FOR $10.00", "4 FOR $5", "2/ $5.00", "3/ $10", "10 for 10", "2 for 5"
X_FOR_Y_PATTERN = re.compile(
    r"\b(\d+)\s*(?:FOR\s+\$?|/\s*\$)\s*(\d+(?:\.\d{2})?)\b",
    re.IGNORECASE,
)
# Standalone bundle prefix: e.g. "10/", "2/", "4/", "10 for", "2 for"
BUNDLE_PREFIX_PATTERN = re.compile(
    r"^\s*(\d+)\s*(?:/|for)\s*$",
    re.IGNORECASE,
)

# 3. Digital Coupon / Clip & Save Patterns
# Note: Standard member loyalty pricing ("MEMBER PRICE", "WITH CARD") is standard circular pricing, NOT a digital coupon.
COUPON_FINAL_PRICE_PATTERN = re.compile(
    r"(?:\b(?:WITH\s+)?(?:DIGITAL\s+COUPON|FOR\s*U\s*(?:DIGITAL\s+)?COUPON|FOR\s*U\s+DIGITAL|JUST\s*FOR\s*U\s+DIGITAL|CLIP\s+OR\s+CLICK|CLIP\s+COUPON|E-?COUPON).*?\$(\d+(?:\.\d{2})?)\b(?!\s*OFF)|\$(\d+(?:\.\d{2})?)(?:\s*/\s*(?:lb|ea|count|oz|pkg))?\.?\s*(?:DIGITAL\s+COUPON|FOR\s*U\s*(?:DIGITAL\s+)?COUPON|FOR\s*U\s+DIGITAL|JUST\s*FOR\s*U\s+DIGITAL|CLIP\s+OR\s+CLICK|CLIP\s+COUPON|E-?COUPON)\b)",
    re.IGNORECASE,
)
# "SAVE $1.00 WITH DIGITAL COUPON", "$1.00 OFF WITH DIGITAL COUPON"
COUPON_DISCOUNT_PATTERN = re.compile(
    r"\b(?:SAVE\s+)?\$?(\d+(?:\.\d{2})?)\s*(?:OFF)?\s*(?:WITH\s+)?(?:DIGITAL\s+COUPON|FOR\s*U\s*(?:DIGITAL\s+)?COUPON|FOR\s*U\s+DIGITAL)\b",
    re.IGNORECASE,
)

# 4. Points Redemption Patterns (Buy with points / Free with points)
REDEEM_POINTS_PATTERN = re.compile(
    r"(?:(?:REDEEM|WITH)\s+(\d+)\s+(?:CHOICE\s+|FOR\s*U\s+)?POINTS|(\d+)[-\s]+POINT\s+FREEBIE)",
    re.IGNORECASE,
)
POINTS_SAVE_AMT_PATTERN = re.compile(
    r"SAVE\s+(?:UP\s+TO\s+|AT\s+LEAST\s+)?\$(\d+(?:\.\d{2})?)",
    re.IGNORECASE,
)

# 4b. Free with Purchase / Multi-Buy Freebie
FREE_WITH_BUY_PATTERN = re.compile(
    r"\bFREE\b.*?\b(?:WHEN\s+YOU\s+BUY|WITH\s+(?:PURCHASE\s+OF)?)\s+(\d+)\b",
    re.IGNORECASE,
)

# 5. Extra Points / Points Bonus Patterns
BONUS_POINTS_SPEND_PATTERN = re.compile(
    r"(\d+)\s+(?:CHOICE\s+|FOR\s*U\s+)?POINTS\s+WHEN\s+YOU\s+SPEND\s+\$(\d+(?:\.\d{2})?)",
    re.IGNORECASE,
)
BONUS_POINTS_BUY_PATTERN = re.compile(
    r"(\d+)\s+(?:CHOICE\s+|FOR\s*U\s+)?POINTS\s+WHEN\s+YOU\s+BUY\s+(\d+)",
    re.IGNORECASE,
)
EARN_POINTS_MULT_PATTERN = re.compile(
    r"(?:EARN\s+)?(\d+)X\s+(?:CHOICE\s+|FOR\s*U\s+)?POINTS(?:\s+(?:WITH|FOR)\s+FOR\s*U)?",
    re.IGNORECASE,
)

# 6. Spend & Save / Multi-Buy Threshold Patterns
SPEND_SAVE_PATTERN = re.compile(
    r"(?:SAVE\s+\$(\d+(?:\.\d{2})?)\s+(?:WHEN\s+YOU\s+SPEND|ON|OR)\s+\$(\d+(?:\.\d{2})?)|\$(\d+(?:\.\d{2})?)\s*OFF\s*(?:ON|OR|WHEN\s+YOU\s+SPEND|OF)?\s*\$(\d+(?:\.\d{2})?))",
    re.IGNORECASE,
)
BUY_SAVE_PATTERN = re.compile(
    r"SAVE\s+\$(\d+(?:\.\d{2})?)\s+WHEN\s+YOU\s+BUY\s+(\d+)",
    re.IGNORECASE,
)

# 7. Percentage Off Patterns
PCT_OFF_PATTERN = re.compile(
    r"\b(\d+)%\s*OFF\b",
    re.IGNORECASE,
)

# 8. Dollar Off / Off-Shelf Discount Patterns
DOLLAR_OFF_PATTERN = re.compile(
    r"\b(?:SAVE\s+(?:UP\s+TO\s+)?|.*?\$|\b)(\d+(?:\.\d{2})?)\s*OFF(?:\s*(?:\/|\bper\b)\s*(lb|pound|ea|each|pkg|oz))?\.?\b",
    re.IGNORECASE,
)
CENTS_OFF_PATTERN = re.compile(
    r"\b(\d+)\s*¢\s*OFF(?:\s*(?:\/|\bper\b)\s*(lb|pound|ea|each|pkg|oz))?\.?\b",
    re.IGNORECASE,
)

# 9. Meal Deal / Buy Main Item Get Sides Free Patterns
MEAL_DEAL_PATTERN = re.compile(
    r"(?:BUY\s+THIS\s+(.*?)\s+GET\s+(?:THESE|THIS)\s+FREE.*?(?:SAVE\s+(?:AT\s+LEAST\s+)?\$(\d+(?:\.\d{2})?))?.*?(?:MEAL\s+DEAL)?|MEAL\s+DEAL)",
    re.IGNORECASE,
)

WORD_TO_NUM = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
}
