# Deals Anomaly Review Queue & Quarantine Guide

## Overview
The review queue automatically captures, quarantines, and manages suspicious or anomalous circular pricing observations before they can contaminate user-facing weekly digests, price histories, all-time lows (ATLs), or web exports.

---

## Automatic Triggers & Quarantine Behavior

Deals are evaluated during circular sync (`python -m deals_tracker.src.cli sync`) and on-demand audits (`deals-tracker queue scan` or `lint`):
1. **Unrealistic Meat / Poultry Unit Price**: Any meat, poultry, or deli item with a unit price $< \$0.20/\text{lb}$ when advertised price $\ge \$0.50$ (typically caused by dividing a per-pound rate by total package or bird weight).
2. **Unrealistic Advertised Price**: Any price $> \$200.00$ (e.g. concatenated UPC / SKU IDs like `$7949891.00`).
3. **Quarantine Invariant**: Quarantined observations (`is_quarantined = 1`) are excluded from:
   - Active flyer deals evaluations (`deals-tracker deals`)
   - Historical all-time lows and category average baselines (`get_flyer_product_histories`, `get_commodity_unit_price_history`)
   - Web static JSON feeds (`deals-tracker export`)

---

## CLI Commands Reference

All commands support both `queue` and alias `review`.

### 1. List Queue Items
```powershell
# List pending items awaiting review (default)
python -m deals_tracker.src.cli queue list

# Filter by status: pending, approved, dismissed, fixed, or all
python -m deals_tracker.src.cli queue list --status all
python -m deals_tracker.src.cli queue list --status approved

# Filter by specific flyer ID
python -m deals_tracker.src.cli queue list --flyer-id 1001
```

### 2. Inspect Item Details
```powershell
# Show full metadata card by Review ID or Deal ID
python -m deals_tracker.src.cli queue show <ID>
```

### 3. Approve Legitimate Deals
Releases the deal from quarantine and restores it to active feeds:
```powershell
python -m deals_tracker.src.cli queue approve <ID> --notes "Legitimate outdoor patio furniture"
```

### 4. Dismiss Invalid / Corrupted Deals
Permanently quarantines the deal and flags it as untrusted (`is_trusted = 0`):
```powershell
python -m deals_tracker.src.cli queue dismiss <ID> --notes "Corrupted barcode SKU in circular"
```

### 5. Fix Deal Rates & Units
Applies manual corrections to price, unit size, or unit type, and releases the deal from quarantine:
```powershell
python -m deals_tracker.src.cli queue fix <ID> --price 0.69 --unit-price 0.69 --unit-size 1.0 --unit-type lb --notes "Sold by lb, not divided by package weight"
```

### 6. Scan Database for Anomalies
Audits existing circulars or a specific flyer and stages any detected anomalies into the queue:
```powershell
python -m deals_tracker.src.cli queue scan
python -m deals_tracker.src.cli queue scan --flyer-id 1001
```
