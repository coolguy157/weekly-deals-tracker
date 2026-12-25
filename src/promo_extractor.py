"""
promo_extractor.py
Rule-based promotional mechanics extractor for unpriced and compound grocery deals.
Parses BOGOs, 'Must Buy' quantity thresholds, 'X for $Y' bundles, and digital coupon discounts.
"""

from typing import Optional, List, Dict, Any, Tuple
import re

from contracts.promo_types import PromoType
from . import promo_patterns as _patterns
from .promo_patterns import PromoInfo
from .stores import STORE_LOYALTY_CONFIGS as _STORE_LOYALTY_CONFIGS
from .stores import get_loyalty_config as _get_loyalty_config

__all__ = ["PromoExtractor"]


class PromoExtractor:
    """Extracts structured promotional information from ad text, descriptions, and pre/post price notes."""

    # Default estimated point value (canonical source: deals_tracker.src.stores)
    DEFAULT_POINT_VALUE = _STORE_LOYALTY_CONFIGS["giant"]["point_value"]

    # Monorepo and banner loyalty program presets (canonical source: deals_tracker.src.stores)
    STORE_LOYALTY_CONFIGS = _STORE_LOYALTY_CONFIGS

    @classmethod
    def get_loyalty_config(cls, merchant: Optional[str] = None, text: str = "") -> Dict[str, Any]:
        """Resolve store loyalty configuration by merchant banner or ad text."""
        return _get_loyalty_config(merchant=merchant, text=text)

    @classmethod
    def _word_or_digit_to_int(cls, val: str) -> int:
        clean = val.strip().lower()
        if clean in _patterns.WORD_TO_NUM:
            return _patterns.WORD_TO_NUM[clean]
        try:
            return int(clean)
        except ValueError:
            return 1

    @classmethod
    def extract_promo(
        cls,
        text: Optional[str],
        additional_texts: Optional[List[Optional[str]]] = None,
        point_value: Optional[float] = None,
        merchant: Optional[str] = None,
        price: Optional[float] = None,
    ) -> Optional[PromoInfo]:
        """
        Examine text and auxiliary fields (pre-price, post-price, description) for promo patterns.
        Returns PromoInfo or None if standard/no promo detected.
        """
        all_candidates = []
        if text:
            if price is not None and price > 0:
                m_pref = _patterns.BUNDLE_PREFIX_PATTERN.match(text)
                if m_pref:
                    all_candidates.append(f"{m_pref.group(1)} for ${price:.2f}")
                else:
                    all_candidates.append(text)
            else:
                all_candidates.append(text)

        if additional_texts:
            for t in additional_texts:
                if t:
                    if price is not None and price > 0:
                        m_pref = _patterns.BUNDLE_PREFIX_PATTERN.match(t)
                        if m_pref:
                            all_candidates.append(f"{m_pref.group(1)} for ${price:.2f}")
                        else:
                            all_candidates.append(t)
                    else:
                        all_candidates.append(t)

        combined_text = " ".join(all_candidates).strip()
        if not combined_text:
            return None

        # Normalize bullets, middle dots, special dashes, etc. to spaces
        cleaned_text = re.sub(r"[•・·\-\*]+", " ", combined_text)
        cleaned_text = re.sub(r"\s+", " ", cleaned_text).strip()

        # Try specialized extractors in prioritized sequence
        promo = cls._extract_meal_deal(cleaned_text)
        if promo:
            return promo

        promo = cls._extract_bogo(cleaned_text)
        if promo:
            return promo

        promo = cls._extract_points(cleaned_text, point_value=point_value, merchant=merchant)
        if promo:
            return promo

        promo = cls._extract_spend_save(cleaned_text)
        if promo:
            return promo

        promo = cls._extract_must_buy(cleaned_text)
        if promo:
            return promo

        promo = cls._extract_coupon(cleaned_text)
        if promo:
            return promo

        promo = cls._extract_discount_off(cleaned_text)
        if promo:
            return promo

        return None

    @classmethod
    def _extract_meal_deal(cls, text: str) -> Optional[PromoInfo]:
        """Match meal deal / buy main item get sides free patterns."""
        if "meal deal" in text.lower() or ("buy this" in text.lower() and "get these free" in text.lower()):
            m_main = re.search(r"BUY\s+THIS\s+(.*?)\s+GET\s+THESE\s+FREE", text, re.IGNORECASE)
            main_item = m_main.group(1).strip() if m_main else ""
            m_save = re.search(r"SAVE\s+(?:UP\s+TO\s+|AT\s+LEAST\s+)?\$(\d+(?:\.\d{2})?)", text, re.IGNORECASE)
            save_amt = float(m_save.group(1)) if m_save else None

            if main_item:
                main_item = re.sub(r"(?i)\b(?:Butcher Shop|U\.?S\.?D\.?A\.?|Choice|Fresh|Vacuum Sealed)\b.*", "", main_item).strip()
            detail = "Weekly Meal Deal"
            if main_item and save_amt:
                detail = f"Weekly Meal Deal: Buy {main_item} (Save ${save_amt:.2f})"
            elif main_item:
                detail = f"Weekly Meal Deal: Buy {main_item}"
            elif save_amt:
                detail = f"Weekly Meal Deal (Save ${save_amt:.2f})"
            return PromoInfo(
                promo_type=PromoType.MEAL_DEAL.value,
                promo_detail=detail,
                qualifying_qty=1,
                coupon_discount=save_amt,
            )

        m_fwb = _patterns.FREE_WITH_BUY_PATTERN.search(text)
        if m_fwb:
            buy_q = int(m_fwb.group(1))
            detail = f"FREE When you buy {buy_q} participating products"
            return PromoInfo(
                promo_type=PromoType.MEAL_DEAL.value,
                promo_detail=detail,
                buy_qty=buy_q,
                free_qty=1,
                stated_unit_price=0.0,
                qualifying_qty=buy_q,
            )
        return None

    @classmethod
    def _extract_bogo(cls, text: str) -> Optional[PromoInfo]:
        """Match BOGO / Buy X Get Y Free or Discounted patterns."""
        m_bogo = _patterns.BOGO_PATTERN.search(text)
        if m_bogo:
            buy_qty = cls._word_or_digit_to_int(m_bogo.group(1))
            free_qty = cls._word_or_digit_to_int(m_bogo.group(2))
            total_qty = buy_qty + free_qty
            detail = f"BUY {buy_qty} GET {free_qty} FREE"
            return PromoInfo(
                promo_type=PromoType.BOGO.value,
                promo_detail=detail,
                buy_qty=buy_qty,
                free_qty=free_qty,
                qualifying_qty=total_qty,
            )

        m_bogo_disc = _patterns.BOGO_DISCOUNT_PATTERN.search(text)
        if m_bogo_disc:
            buy_qty = cls._word_or_digit_to_int(m_bogo_disc.group(1))
            free_qty = cls._word_or_digit_to_int(m_bogo_disc.group(2))
            pct = float(m_bogo_disc.group(3)) if m_bogo_disc.group(3) else 50.0
            total_qty = buy_qty + free_qty
            detail = f"BUY {buy_qty} GET {free_qty} {int(pct)}% OFF"
            return PromoInfo(
                promo_type=PromoType.BOGO.value,
                promo_detail=detail,
                buy_qty=buy_qty,
                free_qty=free_qty,
                discount_pct=pct,
                qualifying_qty=total_qty,
            )

        if _patterns.GENERIC_BOGO_PATTERN.search(text):
            return PromoInfo(
                promo_type=PromoType.BOGO.value,
                promo_detail="BUY 1 GET 1 FREE",
                buy_qty=1,
                free_qty=1,
                qualifying_qty=2,
            )
        return None

    @classmethod
    def _extract_points(
        cls,
        text: str,
        point_value: Optional[float] = None,
        merchant: Optional[str] = None,
    ) -> Optional[PromoInfo]:
        """Match loyalty points redemption or bonus points patterns."""
        loyalty = cls.get_loyalty_config(merchant=merchant, text=text)
        pts_label = loyalty["point_name"]
        rew_label = loyalty["reward_label"]
        effective_pt_val = point_value if point_value is not None else loyalty["point_value"]

        m_red = _patterns.REDEEM_POINTS_PATTERN.search(text)
        if m_red:
            pts_val = int(m_red.group(1) or m_red.group(2))
            m_sv = _patterns.POINTS_SAVE_AMT_PATTERN.search(text)
            saved = float(m_sv.group(1)) if m_sv else None

            # Special detection for Giant Holiday Turkey / Choice points voucher
            if pts_val == 400 and re.search(r"\b(?:turkey|tofurky)\b", text, re.IGNORECASE):
                # Giant annual holiday turkey promotion: Free Giant whole frozen turkey (up to 20 lbs)
                # Benchmark 20 lb whole frozen turkey @ ~$1.30/lb = $26.00 value (~6.5¢/pt)
                saved = 26.00
                detail = f"FREE with 400 {pts_label} (Save up to $26.00 • Redeem Nov 6–26)"
            else:
                detail = f"FREE with {pts_val} {pts_label}" + (f" (Save ${saved:.2f})" if saved else "")

            return PromoInfo(
                promo_type=PromoType.POINTS_REDEMPTION.value,
                promo_detail=detail,
                points_cost=pts_val,
                points_saved_val=saved,
                stated_unit_price=0.0,
                qualifying_qty=1,
            )

        m_bsp = _patterns.BONUS_POINTS_SPEND_PATTERN.search(text)
        if m_bsp:
            pts = int(m_bsp.group(1))
            spend = float(m_bsp.group(2))
            reward_val = round(pts * effective_pt_val, 2)
            net_spend = round(max(0.0, spend - reward_val), 2)
            detail = f"{pts} {pts_label.upper()} When you spend ${spend:.2f} (~${reward_val:.2f} reward value, Est. Net ${net_spend:.2f})"
            return PromoInfo(
                promo_type=PromoType.POINTS_BONUS.value,
                promo_detail=detail,
                points_bonus=pts,
                spend_threshold=spend,
                est_reward_val=reward_val,
                est_net_price=net_spend,
                qualifying_qty=1,
            )

        m_em = _patterns.EARN_POINTS_MULT_PATTERN.search(text)
        if m_em:
            mult = float(m_em.group(1))
            pct_back = round(mult * effective_pt_val * 100, 1)
            detail = f"EARN {int(mult)}X {pts_label.upper()} (~{pct_back}% back in {rew_label})"
            return PromoInfo(
                promo_type=PromoType.POINTS_BONUS.value,
                promo_detail=detail,
                points_multiplier=mult,
                qualifying_qty=1,
            )

        m_bq = _patterns.BONUS_POINTS_BUY_PATTERN.search(text)
        if m_bq:
            pts = int(m_bq.group(1))
            buy_q = int(m_bq.group(2))
            reward_val = round(pts * effective_pt_val, 2)
            detail = f"EARN {pts} {pts_label.upper()} When you buy {buy_q} (~${reward_val:.2f} reward value)"
            return PromoInfo(
                promo_type=PromoType.POINTS_BONUS.value,
                promo_detail=detail,
                points_bonus=pts,
                qualifying_qty=buy_q,
                est_reward_val=reward_val,
            )
        return None

    @classmethod
    def _extract_spend_save(cls, text: str) -> Optional[PromoInfo]:
        """Match Spend & Save threshold patterns."""
        m_ss = _patterns.SPEND_SAVE_PATTERN.search(text)
        if m_ss:
            save_amt = float(m_ss.group(1) or m_ss.group(3))
            spend_amt = float(m_ss.group(2) or m_ss.group(4))
            if save_amt >= spend_amt:
                net_spend = None
                detail = f"SAVE ${save_amt:.2f} When you spend ${spend_amt:.2f}"
            else:
                net_spend = round(spend_amt - save_amt, 2)
                detail = f"SAVE ${save_amt:.2f} When you spend ${spend_amt:.2f} (Net Spend: ${net_spend:.2f})"
            return PromoInfo(
                promo_type=PromoType.SPEND_SAVE.value,
                promo_detail=detail,
                spend_threshold=spend_amt,
                coupon_discount=save_amt,
                est_net_price=net_spend,
                qualifying_qty=1,
            )

        m_bs = _patterns.BUY_SAVE_PATTERN.search(text)
        if m_bs:
            save_amt = float(m_bs.group(1))
            buy_qty = int(m_bs.group(2))
            detail = f"SAVE ${save_amt:.2f} When you buy {buy_qty}"
            return PromoInfo(
                promo_type=PromoType.MUST_BUY.value,
                promo_detail=detail,
                coupon_discount=save_amt,
                qualifying_qty=buy_qty,
            )
        return None

    @classmethod
    def _extract_must_buy(cls, text: str) -> Optional[PromoInfo]:
        """Match Must Buy quantity and bundle (X for $Y) patterns."""
        # Strip trailing fallback pricing ("Other quantities $2.00/ea.") so it isn't mistaken for the promo price
        clean_mb_text = re.sub(r"\bother\s+quantit(?:y|ies)\b.*$", "", text, flags=re.IGNORECASE).strip()

        m_x_for_y = _patterns.X_FOR_Y_PATTERN.search(clean_mb_text)
        if m_x_for_y:
            qty = int(m_x_for_y.group(1))
            total_price = float(m_x_for_y.group(2))
            if total_price <= 150.0:
                unit_price = round(total_price / qty, 2) if qty > 0 else total_price
                detail = f"{qty} FOR ${total_price:.2f}"
                return PromoInfo(
                    promo_type=PromoType.MUST_BUY.value,
                    promo_detail=detail,
                    qualifying_qty=qty,
                    stated_unit_price=unit_price,
                    stated_total_price=total_price,
                )

        m_mb_price = _patterns.MUST_BUY_PRICE_PATTERN.search(clean_mb_text)
        if m_mb_price:
            qty = int(m_mb_price.group(1))
            unit_price = float(m_mb_price.group(2))
            detail = f"MUST BUY {qty} @ ${unit_price:.2f}"
            return PromoInfo(
                promo_type=PromoType.MUST_BUY.value,
                promo_detail=detail,
                qualifying_qty=qty,
                stated_unit_price=unit_price,
            )

        m_mb_qty = _patterns.MUST_BUY_QTY_ONLY_PATTERN.search(text)
        if m_mb_qty:
            qty = int(m_mb_qty.group(1))
            return PromoInfo(
                promo_type=PromoType.MUST_BUY.value,
                promo_detail=f"MUST BUY {qty}",
                qualifying_qty=qty,
            )
        return None

    @classmethod
    def _extract_coupon(cls, text: str) -> Optional[PromoInfo]:
        """Match Digital Coupon or Member Card discount patterns."""
        # Strip bulk package rate notes so package cost isn't mistaken for coupon final price
        clean_coupon_text = re.sub(r"\bSold in [^,]+for\s+\$\d+(?:\.\d+)?", "", text, flags=re.IGNORECASE)
        m_coup_price = _patterns.COUPON_FINAL_PRICE_PATTERN.search(clean_coupon_text)
        if m_coup_price:
            price_str = m_coup_price.group(1) or m_coup_price.group(2)
            price = float(price_str)
            return PromoInfo(
                promo_type=PromoType.DIGITAL_COUPON.value,
                promo_detail=f"DIGITAL COUPON ${price:.2f}",
                coupon_price=price,
                qualifying_qty=1,
            )

        m_coup_disc = _patterns.COUPON_DISCOUNT_PATTERN.search(clean_coupon_text)
        if m_coup_disc:
            disc = float(m_coup_disc.group(1))
            return PromoInfo(
                promo_type=PromoType.DIGITAL_COUPON.value,
                promo_detail=f"SAVE ${disc:.2f} WITH DIGITAL COUPON",
                coupon_discount=disc,
                qualifying_qty=1,
            )
        return None

    @classmethod
    def _extract_discount_off(cls, text: str) -> Optional[PromoInfo]:
        """Match percentage off and dollar/cents off patterns."""
        # Percentage off (exclude if part of a BOGO discount pattern)
        m_bogo_disc = _patterns.BOGO_DISCOUNT_PATTERN.search(text)
        m_pct = _patterns.PCT_OFF_PATTERN.search(text)
        if m_pct and not m_bogo_disc:
            pct_val = float(m_pct.group(1))
            return PromoInfo(
                promo_type=PromoType.PERCENT_OFF.value,
                promo_detail=f"{int(pct_val)}% OFF",
                discount_pct=pct_val,
                qualifying_qty=1,
            )

        m_do = _patterns.DOLLAR_OFF_PATTERN.search(text)
        if m_do:
            off_val = float(m_do.group(1))
            unit_grp = m_do.group(2)
            unit_suffix = ""
            if unit_grp:
                u_norm = "per lb" if unit_grp.lower() in ("lb", "pound") else ("each" if unit_grp.lower() in ("ea", "each") else f"per {unit_grp.lower()}")
                unit_suffix = f" {u_norm}"
            elif re.search(r"\b(?:/\s*lb|per\s*lb)\b", text, re.IGNORECASE):
                unit_suffix = " per lb"
            elif re.search(r"\b(?:/\s*ea|per\s*ea)\b", text, re.IGNORECASE):
                unit_suffix = " each"
            return PromoInfo(
                promo_type=PromoType.DOLLAR_OFF.value,
                promo_detail=f"${off_val:.2f} OFF{unit_suffix}",
                coupon_discount=off_val,
                qualifying_qty=1,
            )

        m_co = _patterns.CENTS_OFF_PATTERN.search(text)
        if m_co:
            cents_val = float(m_co.group(1)) / 100.0
            unit_grp = m_co.group(2)
            unit_suffix = ""
            if unit_grp:
                u_norm = "per lb" if unit_grp.lower() in ("lb", "pound") else ("each" if unit_grp.lower() in ("ea", "each") else f"per {unit_grp.lower()}")
                unit_suffix = f" {u_norm}"
            elif re.search(r"\b(?:/\s*lb|per\s*lb)\b", text, re.IGNORECASE):
                unit_suffix = " per lb"
            elif re.search(r"\b(?:/\s*ea|per\s*ea)\b", text, re.IGNORECASE):
                unit_suffix = " each"
            return PromoInfo(
                promo_type=PromoType.DOLLAR_OFF.value,
                promo_detail=f"{int(m_co.group(1))}¢ OFF{unit_suffix}",
                coupon_discount=cents_val,
                qualifying_qty=1,
            )
        return None

    @classmethod
    @staticmethod
    def _eff_price_bogo(promo: PromoInfo, base_price: Optional[float], _point_value: float) -> Optional[float]:
        if base_price is None or base_price <= 0:
            return None
        buy = promo.buy_qty or 1
        free = promo.free_qty or 1
        discount_multiplier = 1.0 - (promo.discount_pct / 100.0) if promo.discount_pct is not None else 0.0
        total_cost = (base_price * buy) + (base_price * free * discount_multiplier)
        return round((total_cost / (buy + free)) + 1e-9, 2)

    @staticmethod
    def _eff_price_must_buy(promo: PromoInfo, _base_price: Optional[float], _point_value: float) -> Optional[float]:
        if promo.stated_unit_price is not None:
            return promo.stated_unit_price
        if promo.stated_total_price is not None and promo.qualifying_qty > 0:
            return round((promo.stated_total_price / promo.qualifying_qty) + 1e-9, 2)
        return None

    @staticmethod
    def _eff_price_digital_coupon(promo: PromoInfo, base_price: Optional[float], _point_value: float) -> Optional[float]:
        if promo.coupon_price is not None:
            return promo.coupon_price
        if promo.coupon_discount is not None and base_price is not None:
            return max(0.0, round(base_price - promo.coupon_discount + 1e-9, 2))
        return None

    @staticmethod
    def _eff_price_points_bonus(promo: PromoInfo, base_price: Optional[float], point_value: float) -> Optional[float]:
        if promo.est_net_price is not None:
            return promo.est_net_price
        if promo.points_bonus and base_price is not None:
            return max(0.0, round(base_price - (promo.points_bonus * point_value) + 1e-9, 2))
        return None

    @staticmethod
    def _eff_price_percent_off(promo: PromoInfo, base_price: Optional[float], _point_value: float) -> Optional[float]:
        if base_price is not None and promo.discount_pct is not None:
            return max(0.0, round(base_price * (1.0 - (promo.discount_pct / 100.0)) + 1e-9, 2))
        return None

    @staticmethod
    def _eff_price_dollar_off(promo: PromoInfo, base_price: Optional[float], _point_value: float) -> Optional[float]:
        # Guard against scraper artifacts where the discount amount itself was captured as base_price
        if base_price is not None and promo.coupon_discount is not None and base_price > promo.coupon_discount:
            return round(base_price - promo.coupon_discount + 1e-9, 2)
        return None

    @staticmethod
    def _eff_price_spend_save(promo: PromoInfo, base_price: Optional[float], _point_value: float) -> Optional[float]:
        if base_price is None or not (promo.spend_threshold and promo.coupon_discount):
            return None
        if 0 < promo.coupon_discount < promo.spend_threshold:
            return max(0.0, round(base_price * (1.0 - (promo.coupon_discount / promo.spend_threshold)) + 1e-9, 2))
        return base_price

    @classmethod
    def calculate_effective_price(
        cls,
        promo: PromoInfo,
        base_price: Optional[float] = None,
        point_value: float = DEFAULT_POINT_VALUE,
    ) -> Optional[float]:
        """Compute net effective price per single unit based on promotional mechanics."""
        calculators = {
            PromoType.BOGO.value: cls._eff_price_bogo,
            PromoType.MUST_BUY.value: cls._eff_price_must_buy,
            PromoType.DIGITAL_COUPON.value: cls._eff_price_digital_coupon,
            PromoType.POINTS_REDEMPTION.value: lambda _p, _b, _pv: 0.0,
            PromoType.POINTS_BONUS.value: cls._eff_price_points_bonus,
            PromoType.PERCENT_OFF.value: cls._eff_price_percent_off,
            PromoType.DOLLAR_OFF.value: cls._eff_price_dollar_off,
            PromoType.MEAL_DEAL.value: lambda p, _b, _pv: p.stated_unit_price if p.stated_unit_price is not None else 0.0,
            PromoType.SPEND_SAVE.value: cls._eff_price_spend_save,
        }
        calc = calculators.get(promo.promo_type)
        return calc(promo, base_price, point_value) if calc is not None else None

    @classmethod
    def calculate_dynamic_point_value(
        cls,
        items: List[Any],
        default_value: Optional[float] = None,
        min_points_threshold: int = 50,
        exclude_points: Tuple[int, ...] = (5, 10),
        merchant: Optional[str] = None,
    ) -> float:
        """
        Dynamically calculates the baseline point value ($/point) from standard grocery redemption promotions.
        Explicitly excludes promotional doorbusters/freebies (e.g. 5-point freebies) to avoid skewing standard reward valuation.
        """
        if default_value is None:
            default_value = cls.get_loyalty_config(merchant)["point_value"]

        redemption_values = []
        for item in items:
            p_info = None
            if isinstance(item, PromoInfo):
                p_info = item
            elif isinstance(item, dict):
                p_text = f"{item.get('raw_title') or ''} {item.get('promo_detail') or ''}"
                p_info = cls.extract_promo(p_text, [item.get("canonical_name")], merchant=merchant)

            if p_info and p_info.promo_type == PromoType.POINTS_REDEMPTION.value and p_info.points_cost and p_info.points_saved_val:
                # Specifically ignore 5-point freebies and small loss-leader doorbusters
                if p_info.points_cost not in exclude_points and p_info.points_cost >= min_points_threshold:
                    redemption_values.append(p_info.points_saved_val / p_info.points_cost)

        if redemption_values:
            return round(sum(redemption_values) / len(redemption_values), 4)
        return default_value

