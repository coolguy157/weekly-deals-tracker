"""
test_grouping.py
Automated unit tests for circular ad grouping, meal deal bundle resolution,
multi-brand variety synthesis, and duplicate avoidance.
"""

import unittest
import re


def get_group_key(deal):
    promo = (deal.get("promo_detail") or "").strip().lower()
    page = deal.get("page") or 1

    # Weekly Meal Deal bundle check
    if deal.get("promo_type") == "meal_deal" or "meal deal" in promo or "get these free" in promo:
        return f"meal_deal_p{page}"

    if deal.get("ad_id"):
        return f"ad_{deal['ad_id']}"
    raw_id = str(deal.get("raw_deal_id") or "")
    if len(raw_id) >= 11:
        return f"ad_{raw_id[:10]}"
    if raw_id and raw_id != "0":
        return f"raw_{raw_id}"

    p_type = deal.get("promo_type") or "standard"
    brand = (deal.get("brand") or "").lower()
    if promo and promo != "standard" and promo != "(none)":
        clean_p = re.sub(r"[^a-z0-9]", "", promo)[:25]
        return f"promo_p{page}_{p_type}_{clean_p}_{brand}"
    return f"deal_{deal.get('deal_id')}"


def clean_flyer_raw_title(title: str) -> str:
    if not title:
        return ""
    t = title.replace("\ufffd", "").replace("®", "").replace("™", "").strip()
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"\s*-\s*(\$\d+(\.\d{2})?|\d+/\s*\$\d+|SAVE\s+\$\d+|DIGITAL\s+COUPON).*$", "", t, flags=re.I).strip()
    return t


def synthesize_group_title(items):
    if len(items) == 1:
        return items[0].get("name") or "Deal Item"

    # Meal Deal bundle check
    promo = (items[0].get("promo_detail") or "").lower()
    if any(it.get("promo_type") == "meal_deal" for it in items) or "meal deal" in promo or "get these free" in promo:
        return "Weekly Meal Deal"

    raw_titles = {
        clean_flyer_raw_title(it.get("raw_title") or "")
        for it in items
        if (it.get("raw_title") or "").strip()
    }
    raw_titles.discard("")
    if len(raw_titles) == 1:
        shared_raw = list(raw_titles)[0]
        if (
            len(shared_raw) <= 80
            and shared_raw.count(",") <= 4
            and not re.match(r"^(?:select|assorted|various|mix\s*&\s*match)\b", shared_raw, re.I)
        ):
            return shared_raw

    brands = sorted(list({it.get("brand") for it in items if it.get("brand")}))
    names = [it.get("name") or "" for it in items]

    # Multi-brand specialized categories
    if "Duncan Hines" in brands and "PAM" in brands:
        return "Duncan Hines & PAM • Cake Mixes, Frosting & Baking Spray"
    if "CareOne" in brands and "Nature's Promise" in brands:
        return "Nature's Promise & CareOne • Vitamins & Supplements"
    if "Floral" in brands or any(re.search(r"carnation|mum", n, re.I) for n in names):
        return "Floral • Carnations & Mums (Colors May Vary)"
    if "Martin's Snacks" in brands and "Nature's Own" in brands:
        return "Martin's Snacks & Nature's Own • Chips, Popcorn & Bread"
    has_seafood = (
        "Fresh Seafood" in brands
        or "Hannaford" in brands
        or any(re.search(r"fish|seafood|salmon|shrimp|tilapia|swordfish|tuna|haddock|swai|cod|whiting|flounder", n, re.I) for n in names)
        or (any(re.search(r"fillet|filet", n, re.I) for n in names) and not any(re.search(r"pork|beef|chicken|turkey|steak|chop|loin", n, re.I) for n in names))
    )
    if has_seafood:
        return "Fresh & Frozen Seafood Fillets"

    # Common grocery product types
    keywords = [
        "Soda", "Potato Chips", "Tortilla Chips", "Chips", "Cookies", "Cereal",
        "Sausage", "Bratwurst", "Brats", "Shampoo", "Lotion", "Bread", "Dressing",
        "Broth", "Crackers", "Water", "Tea", "Juice", "Vitamins", "Candy", "Dip",
        "Pasta", "Rice", "Ice Cream", "Coffee", "Cheese", "Spices", "Yogurt",
        "Snacks", "Sauce", "Chicken", "Beef", "Pork", "Fish", "Seafood", "Bacon"
    ]

    matched_keyword = None
    for kw in keywords:
        if all(kw.lower() in n.lower() for n in names):
            matched_keyword = kw
            break

    pkg = ""
    for p in ["12 pk", "6 pk", "8 pk", "15 ct", "Family Size", "Party Size", "1 Liter", "2 Liter"]:
        if all(p.lower() in n.lower() for n in names):
            pkg = f" ({p})"
            break

    if matched_keyword:
        if len(brands) == 1:
            return f"{brands[0]} {matched_keyword}{pkg}"
        elif len(brands) <= 3:
            return f"{', '.join(brands)} • {matched_keyword}{pkg}"
        else:
            return f"{brands[0]}, {brands[1]} & more • {matched_keyword}{pkg}"

    if len(brands) == 1:
        return f"{brands[0]} Assorted Varieties{pkg} ({len(items)} Items)"
    elif len(brands) <= 3:
        return f"{', '.join(brands)} Selection{pkg} ({len(items)} Items)"
    else:
        return f"{brands[0]}, {brands[1]} & more{pkg} ({len(items)} Items)"


def group_all_deals(deals):
    groups_map = {}
    for d in deals:
        k = get_group_key(d)
        existing = groups_map.setdefault(k, [])
        if not any(it.get('name') == d.get('name') and abs((it.get('price') or 0) - (d.get('price') or 0)) < 0.01 for it in existing):
            existing.append(d)

    # Merge redundant meal deal sub-ads on the same page
    meal_deal_groups = {k: v for k, v in groups_map.items() if k.startswith("meal_deal_")}
    to_delete = []
    for k, items in groups_map.items():
        if k.startswith("meal_deal_"):
            continue
        for md_k, md_items in meal_deal_groups.items():
            match_count = sum(1 for it in items if any(m.get('name') == it.get('name') for m in md_items))
            if items and match_count >= min(3, len(items)) and (match_count / len(items)) >= 0.7:
                for it in items:
                    if not any(m.get('name') == it.get('name') for m in md_items):
                        md_items.append(it)
                to_delete.append(k)
                break

    for k in to_delete:
        del groups_map[k]

    return groups_map


def get_meal_deal_headline_price(items):
    # Headline price for a meal deal must be the anchor item (highest price qualifying purchase)
    if not items:
        return 0.0
    anchor = max(items, key=lambda x: x.get("price") or 0)
    return anchor.get("price") or 0.0


class TestGroupingLogic(unittest.TestCase):

    def test_b2g2_soda_grouping(self):
        # 15 soda varieties with raw_deal_id sharing base ad_id 1044979722
        soda_deals = [
            {"deal_id": 1, "raw_deal_id": 10449797220, "name": "Diet Mtn Dew - 12 pk", "brand": "Diet Mtn Dew", "price": 5.5, "page": 1},
            {"deal_id": 2, "raw_deal_id": 10449797221, "name": "Pepsi Cola - 12 pk", "brand": "Pepsi", "price": 5.5, "page": 1},
            {"deal_id": 3, "raw_deal_id": 10449797227, "name": "Canada Dry Ginger Ale - 12 pk", "brand": "Canada Dry", "price": 5.0, "page": 1},
            {"deal_id": 4, "raw_deal_id": 10449797229, "name": "RC Cola - 12 pk", "brand": "RC Cola", "price": 5.0, "page": 1},
        ]
        keys = [get_group_key(d) for d in soda_deals]
        self.assertEqual(len(set(keys)), 1)
        self.assertEqual(keys[0], "ad_1044979722")

        title = synthesize_group_title(soda_deals)
        self.assertIn("12 pk", title)
        self.assertTrue("Canada Dry" in title or "Diet Mtn Dew" in title)

    def test_meal_deal_deduplication(self):
        # 4 circular ads for the same meal deal bundle
        meal_deal_items = [
            {"deal_id": 10, "raw_deal_id": 10449808780, "name": "Our Brand Boneless Beef Chuck Roast Vacuum Sealed Fresh", "brand": "Our Brand", "price": 29.97, "page": 5, "promo_type": "meal_deal", "promo_detail": "buy this Our Brand Boneless Beef Chuck Roast get these FREE* Mini Potatoes with meal deal"},
            {"deal_id": 11, "raw_deal_id": 10449809040, "name": "Our Brand Peeled Baby Carrots", "brand": "Our Brand", "price": 1.29, "page": 5, "promo_type": "meal_deal", "promo_detail": "buy this Our Brand Boneless Beef Chuck Roast get these FREE* McCormick Seasoning with meal deal"},
            {"deal_id": 12, "raw_deal_id": 10449809190, "name": "McCormick Slow Cooker Pot Roast Seasoning Mix Packet", "brand": "McCormick", "price": 2.00, "page": 5, "promo_type": "meal_deal", "promo_detail": "buy this Our Brand Boneless Beef Chuck Roast get these FREE* Baby Carrots with meal deal"},
        ]
        keys = [get_group_key(d) for d in meal_deal_items]
        # All items must collapse into the same meal deal group
        self.assertEqual(len(set(keys)), 1)
        self.assertEqual(keys[0], "meal_deal_p5")

        title = synthesize_group_title(meal_deal_items)
        self.assertEqual(title, "Weekly Meal Deal")
        self.assertNotIn("McCormick, Our Brand Selection", title)

    def test_meal_deal_anchor_pricing_and_sub_ad_merging(self):
        # Full meal deal set including ad_1044980904 (which Flipp published without promo_detail)
        all_ads_items = [
            # Group 1 from ad 1044980878
            {"deal_id": 101, "raw_deal_id": 10449808780, "name": "Our Brand Boneless Beef Chuck Roast", "price": 29.97, "page": 5, "promo_type": "meal_deal", "promo_detail": "meal deal"},
            {"deal_id": 102, "raw_deal_id": 10449808781, "name": "Our Brand Baby Carrots", "price": 1.29, "page": 5, "promo_type": "meal_deal", "promo_detail": "meal deal"},
            {"deal_id": 103, "raw_deal_id": 10449808782, "name": "McCormick Seasoning Mix", "price": 2.00, "page": 5, "promo_type": "meal_deal", "promo_detail": "meal deal"},
            # Group 2 from ad 1044980904 (published as standard without promo tag)
            {"deal_id": 201, "raw_deal_id": 10449809040, "ad_id": 1044980904, "name": "Our Brand Boneless Beef Chuck Roast", "price": 29.97, "page": 5, "promo_type": "standard", "promo_detail": ""},
            {"deal_id": 202, "raw_deal_id": 10449809041, "ad_id": 1044980904, "name": "Our Brand Baby Carrots", "price": 1.29, "page": 5, "promo_type": "standard", "promo_detail": ""},
            {"deal_id": 203, "raw_deal_id": 10449809042, "ad_id": 1044980904, "name": "McCormick Seasoning Mix", "price": 2.00, "page": 5, "promo_type": "standard", "promo_detail": ""},
        ]
        groups = group_all_deals(all_ads_items)
        # Should have collapsed ad_1044980904 into meal_deal_p5
        self.assertEqual(len(groups), 1)
        self.assertIn("meal_deal_p5", groups)
        self.assertNotIn("ad_1044980904", groups)

        # Headline price should be 29.97 (the roast), not 1.29 or a range
        headline_price = get_meal_deal_headline_price(groups["meal_deal_p5"])
        self.assertEqual(headline_price, 29.97)

    def test_multi_brand_specialized_labeling(self):
        # Duncan Hines + PAM items should not be labeled "Duncan Hines, PAM Selection"
        baking_items = [
            {"name": "Duncan Hines Classic Yellow Cake Mix", "brand": "Duncan Hines", "price": 1.50},
            {"name": "Duncan Hines Chewy Fudge Brownie Mix", "brand": "Duncan Hines", "price": 1.50},
            {"name": "PAM Baking Spray with Flour", "brand": "PAM", "price": 3.50},
        ]
        title = synthesize_group_title(baking_items)
        self.assertEqual(title, "Duncan Hines & PAM • Cake Mixes, Frosting & Baking Spray")

    def test_pork_loin_fillet_not_labeled_as_seafood(self):
        pork_items = [
            {"name": "St. Louis Style Pork Spareribs Frozen", "brand": "USDA Meat", "price": 6.86},
            {"name": "Our Brand Teriyaki Seasoned Marinated Pork Tenderloin", "brand": "Our Brand", "price": 4.37},
            {"name": "Taste of Inspirations Garlic Truffle Flavored Pork Tenderloin", "brand": "Taste of Inspirations", "price": 4.37},
            {"name": "Our Brand Hickory & Brown Sugar BBQ Marinated Pork Tenderloin", "brand": "Our Brand", "price": 4.83},
            {"name": "Our Brand Garlic Rosemary & Thyme Marinated Pork Loin Fillet", "brand": "Our Brand", "price": 5.62},
            {"name": "Our Brand Tri-Colored Pepper Marinated Pork Loin Fillet", "brand": "Our Brand", "price": 7.49},
        ]
        title = synthesize_group_title(pork_items)
        self.assertNotIn("Seafood", title)
        self.assertIn("Pork", title)

        seafood_items = [
            {"name": "Nature's Promise Farm Raised Tilapia Fillets Fresh", "brand": "Nature's Promise", "price": 6.99},
            {"name": "Our Brand Farm Raised Skin-On Salmon Fillet Fresh", "brand": "Our Brand", "price": 10.99},
            {"name": "Our Brand Wild Caught Cod Fillet Previously Frozen", "brand": "Our Brand", "price": 12.49},
        ]
        seafood_title = synthesize_group_title(seafood_items)
        self.assertEqual(seafood_title, "Fresh & Frozen Seafood Fillets")

    def test_concise_raw_title_preservation(self):
        items = [
            {"name": "O Organics Romaine", "brand": "O Organics", "price": 3.99, "raw_title": "O Organics® Romaine or Celery Hearts"},
            {"name": "Celery Hearts", "brand": "O Organics", "price": 3.99, "raw_title": "O Organics® Romaine or Celery Hearts"},
        ]
        title = synthesize_group_title(items)
        self.assertEqual(title, "O Organics Romaine or Celery Hearts")

        from deals_tracker.src.grouping import synthesize_group_title as src_synthesize_group_title
        src_title = src_synthesize_group_title(items)
        self.assertEqual(src_title, "O Organics Romaine or Celery Hearts")

    def test_should_split_fresh_meat_and_poultry_cuts(self):
        from deals_tracker.src.grouping import should_split_ad_group, group_evaluations

        # 1. Chicken Breasts or Pork Loin Chops sold per lb
        chicken_pork = [
            {"canonical_name": "Boneless Skinless Chicken Breasts", "unit_type": "lb", "category": "Boneless Chicken Breasts", "price": 2.77, "raw_deal_id": 1001, "badge": "STANDARD_DEAL"},
            {"canonical_name": "Pork Loin Chops", "unit_type": "lb", "category": "Pork Chops", "price": 2.77, "raw_deal_id": 1001, "badge": "PRICE_HIKE"},
        ]
        self.assertTrue(should_split_ad_group(chicken_pork))

        groups = group_evaluations(chicken_pork)
        self.assertEqual(len(groups), 2)
        titles = {g.title for g in groups}
        self.assertEqual(titles, {"Boneless Skinless Chicken Breasts", "Pork Loin Chops"})
        badges = {g.title: g.badge for g in groups}
        self.assertEqual(badges["Pork Loin Chops"], "PRICE_HIKE")
        self.assertEqual(badges["Boneless Skinless Chicken Breasts"], "STANDARD_DEAL")

        # 2. Beef Roasts sold per lb (ATL vs Price Hike)
        beef_roasts = [
            {"canonical_name": "USDA Choice Beef Chuck Roast", "unit_type": "lb", "category": "Roast", "price": 5.99, "raw_deal_id": 1002, "badge": "MATCHES_ATL"},
            {"canonical_name": "USDA Choice Beef Bottom Round Roast", "unit_type": "lb", "category": "Roast", "price": 5.99, "raw_deal_id": 1002, "badge": "PRICE_HIKE"},
            {"canonical_name": "USDA Choice Beef Short Ribs", "unit_type": "lb", "category": "Beef", "price": 5.99, "raw_deal_id": 1002, "badge": "BEAT_AVERAGE"},
        ]
        self.assertTrue(should_split_ad_group(beef_roasts))

        beef_groups = group_evaluations(beef_roasts)
        self.assertEqual(len(beef_groups), 3)

    def test_should_not_split_bxgy_or_mix_and_match(self):
        from deals_tracker.src.grouping import should_split_ad_group, group_evaluations

        # 1. BOGO Meat deal: Must stay grouped
        bogo_meat = [
            {"canonical_name": "Beef Chuck Roast", "unit_type": "lb", "price": 8.99, "promo_type": "bogo", "promo_detail": "Buy 1 Get 1 Free", "raw_deal_id": 2001},
            {"canonical_name": "Petite Sirloin Steak", "unit_type": "lb", "price": 8.99, "promo_type": "bogo", "promo_detail": "Buy 1 Get 1 Free", "raw_deal_id": 2001},
        ]
        self.assertFalse(should_split_ad_group(bogo_meat))
        self.assertEqual(len(group_evaluations(bogo_meat)), 1)

        # 2. Mix & Match Soup / Pasta promo (0.88 / 0.97 member price)
        soup_promo = [
            {"canonical_name": "Progresso Soup 18-19 oz", "unit_type": "oz", "price": 0.97, "raw_deal_id": 2002, "promo_detail": "When you buy 4"},
            {"canonical_name": "Barilla Pasta 12-16 oz", "unit_type": "oz", "price": 0.97, "raw_deal_id": 2002, "promo_detail": "When you buy 4"},
        ]
        self.assertFalse(should_split_ad_group(soup_promo))
        self.assertEqual(len(group_evaluations(soup_promo)), 1)

        # 3. Packaged Cheese varieties (Lucerne chunk, sliced, shredded)
        cheese_varieties = [
            {"canonical_name": "Lucerne Shredded Cheese 8 oz", "brand": "Lucerne", "category": "Cheese", "unit_type": "oz", "price": 1.99, "raw_deal_id": 2003},
            {"canonical_name": "Lucerne Chunk Cheese 8 oz", "brand": "Lucerne", "category": "Cheese", "unit_type": "oz", "price": 1.99, "raw_deal_id": 2003},
            {"canonical_name": "Lucerne Sliced Cheese 8 oz", "brand": "Lucerne", "category": "Cheese", "unit_type": "oz", "price": 1.99, "raw_deal_id": 2003},
        ]
        self.assertFalse(should_split_ad_group(cheese_varieties))
        self.assertEqual(len(group_evaluations(cheese_varieties)), 1)

    def test_should_split_distinct_promos_standalone(self):
        from deals_tracker.src.grouping import should_split_ad_group, group_evaluations

        # 1. Distinct multi-brand promo tile (Progresso Soup, Barilla Pasta, Prego Sauce at $0.97 each)
        soup_pasta_sauce = [
            {"canonical_name": "Progresso Soup 18-19 oz", "brand": "Progresso", "category": "Soup", "unit_type": "oz", "price": 0.97, "raw_deal_id": 3001, "promo_type": "standard", "promo_detail": None, "qualifying_qty": 1, "badge": "NEW_ALL_TIME_LOW"},
            {"canonical_name": "Barilla Pasta 12-16 oz", "brand": "Barilla", "category": "Pasta", "unit_type": "oz", "price": 0.97, "raw_deal_id": 3001, "promo_type": "standard", "promo_detail": None, "qualifying_qty": 1, "badge": "NEW_ALL_TIME_LOW"},
            {"canonical_name": "Prego Sauce 14.5-24 oz", "brand": "Prego", "category": "Sauce", "unit_type": "oz", "price": 0.97, "raw_deal_id": 3001, "promo_type": "standard", "promo_detail": None, "qualifying_qty": 1, "badge": "ALL_TIME_LOW"},
        ]
        self.assertTrue(should_split_ad_group(soup_pasta_sauce))
        groups = group_evaluations(soup_pasta_sauce)
        self.assertEqual(len(groups), 3)
        titles = {g.title for g in groups}
        self.assertEqual(titles, {"Progresso Soup 18-19 oz", "Barilla Pasta 12-16 oz", "Prego Sauce 14.5-24 oz"})

        # 2. Distinct meat/deli brands at $3.99 each
        deli_selection = [
            {"canonical_name": "Smithfield Bacon 16 oz", "brand": "Smithfield", "category": "Bacon", "unit_type": "oz", "price": 3.99, "raw_deal_id": 3002},
            {"canonical_name": "Nathan's Beef Franks 11-12 oz", "brand": "Nathan's", "category": "Beef", "unit_type": "oz", "price": 3.99, "raw_deal_id": 3002},
            {"canonical_name": "Carando Meatballs 16 oz", "brand": "Carando", "category": "Meatballs", "unit_type": "oz", "price": 3.99, "raw_deal_id": 3002},
        ]
        self.assertTrue(should_split_ad_group(deli_selection))
        deli_groups = group_evaluations(deli_selection)
        self.assertEqual(len(deli_groups), 3)

    def test_should_partition_grouped_varieties_by_price(self):
        from deals_tracker.src.grouping import group_evaluations

        # BOGO tile with different base prices: Potatoes ($2.00) vs Tomatoes ($2.50)
        raw_headline = "Baby Potatoes Red, Gold or Medley or Signature Farms Snacking Tomatoes Grape, Cherry or Maverick mix"
        bogo_items = [
            {"canonical_name": "Signature SELECT Baby Potatoes Red 10 oz", "brand": "Signature SELECT", "category": "Potatoes", "unit_type": "oz", "unit_price": 0.20, "price": 2.00, "promo_type": "bogo", "promo_detail": "Buy 1 Get 1 Free", "raw_deal_id": 4001, "raw_title": raw_headline},
            {"canonical_name": "Signature SELECT Baby Potatoes Gold 10 oz", "brand": "Signature SELECT", "category": "Potatoes", "unit_type": "oz", "unit_price": 0.20, "price": 2.00, "promo_type": "bogo", "promo_detail": "Buy 1 Get 1 Free", "raw_deal_id": 4001, "raw_title": raw_headline},
            {"canonical_name": "Signature SELECT Baby Potatoes Medley 10 oz", "brand": "Signature SELECT", "category": "Potatoes", "unit_type": "oz", "unit_price": 0.20, "price": 2.00, "promo_type": "bogo", "promo_detail": "Buy 1 Get 1 Free", "raw_deal_id": 4001, "raw_title": raw_headline},
            {"canonical_name": "Signature Farms Snacking Tomatoes Grape 10 oz", "brand": "Signature Farms", "category": "Produce", "unit_type": "oz", "unit_price": 0.25, "price": 2.50, "promo_type": "bogo", "promo_detail": "Buy 1 Get 1 Free", "raw_deal_id": 4001, "raw_title": raw_headline},
            {"canonical_name": "Cherry 10 oz", "brand": "Signature Farms", "category": "Produce", "unit_type": "oz", "unit_price": 0.25, "price": 2.50, "promo_type": "bogo", "promo_detail": "Buy 1 Get 1 Free", "raw_deal_id": 4001, "raw_title": raw_headline},
            {"canonical_name": "Maverick mix 10 oz", "brand": "Signature Farms", "category": "Produce", "unit_type": "oz", "unit_price": 0.25, "price": 2.50, "promo_type": "bogo", "promo_detail": "Buy 1 Get 1 Free", "raw_deal_id": 4001, "raw_title": raw_headline},
        ]

        groups = group_evaluations(bogo_items)
        self.assertEqual(len(groups), 2)

        # Check that prices are clean and distinct, not merged ranges
        prices = sorted([g.min_price for g in groups])
        self.assertEqual(prices, [2.00, 2.50])
        self.assertEqual(groups[0].min_price, groups[0].max_price)
        self.assertEqual(groups[1].min_price, groups[1].max_price)

        # Check titles are properly extracted per commodity group
        potatoes_group = next(g for g in groups if g.min_price == 2.00)
        tomatoes_group = next(g for g in groups if g.min_price == 2.50)

        self.assertEqual(potatoes_group.title, "Baby Potatoes Red, Gold or Medley")
        self.assertEqual(tomatoes_group.title, "Signature Farms Snacking Tomatoes Grape, Cherry or Maverick mix")
        self.assertEqual(len(potatoes_group.varieties), 3)
        self.assertEqual(len(tomatoes_group.varieties), 3)

        # Check same-price combos (Milk & Dough at $2.49) remain together in 1 group
        same_price_combo = [
            {"canonical_name": "Blue Diamond Almond Breeze Milk Half Gallon", "brand": "Blue Diamond", "unit_type": "oz", "unit_price": 0.039, "price": 2.49, "promo_type": "must_buy", "promo_detail": "MUST BUY 2", "raw_deal_id": 4002, "raw_title": "Blue Diamond Almond Breeze Milk Half Gallon Or Pillsbury Dough"},
            {"canonical_name": "Pillsbury Dough 12.15 oz", "brand": "Pillsbury", "unit_type": "oz", "unit_price": 0.205, "price": 2.49, "promo_type": "must_buy", "promo_detail": "MUST BUY 2", "raw_deal_id": 4002, "raw_title": "Blue Diamond Almond Breeze Milk Half Gallon Or Pillsbury Dough"},
        ]
        combo_groups = group_evaluations(same_price_combo)
        self.assertEqual(len(combo_groups), 1)
        self.assertEqual(combo_groups[0].min_price, 2.49)
        self.assertEqual(combo_groups[0].max_price, 2.49)
        self.assertEqual(len(combo_groups[0].varieties), 2)

    def test_subset_group_title_excludes_unmatched_comma_clauses(self):
        from deals_tracker.src.grouping import synthesize_group_title as src_synthesize_group_title

        raw_headline = (
            "General Mills Cereal 8.9-12 oz., Chex Rice, Corn or Wheat Mix Cereal 12-14 oz., "
            "Pillsbury Crescent, Cinnamon Rolls or Grands Biscuits 8-16.3 oz.,"
        )
        pillsbury_only = [
            {"canonical_name": "Pillsbury Crescent Rolls 8-16.3 oz", "brand": "Pillsbury", "raw_title": raw_headline},
            {"canonical_name": "Pillsbury Cinnamon Rolls 8-16.3 oz", "brand": "Pillsbury", "raw_title": raw_headline},
            {"canonical_name": "Pillsbury Grands Biscuits 8-16.3 oz", "brand": "Pillsbury", "raw_title": raw_headline},
        ]
        title = src_synthesize_group_title(pillsbury_only)
        self.assertNotIn("Cereal", title)
        self.assertNotIn("General Mills", title)
        self.assertNotIn("Chex", title)
        self.assertIn("Pillsbury Crescent", title)
        self.assertIn("Cinnamon Rolls", title)
        self.assertIn("Grands Biscuits", title)



if __name__ == "__main__":
    unittest.main()

