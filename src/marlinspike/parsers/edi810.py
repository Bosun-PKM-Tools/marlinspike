"""EDI 810 Electronic Invoice Parser for Broadline Foodservice Distributors.

Parses ANSI X12 EDI 810 invoice files into structured dictionary payloads
and canonical Markdown documents for On the Line Receiving Inbox integration.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional


def parse_edi810_content(content: str) -> Dict[str, Any]:
    """Parses ANSI X12 EDI 810 invoice text into structured JSON payload.

    Extracts: vendor name, invoice number, invoice date, total amount,
    item count, and itemized line items (description, quantity, unit, price, SKU).
    """
    # Normalize segment delimiters (standard '~' or newline)
    raw_segments = [seg.strip() for seg in content.replace("\r\n", "\n").replace("\n", "~").split("~") if seg.strip()]

    vendor_name = "Broadline Foodservice Supplier"
    invoice_number = "INV-UNKNOWN"
    invoice_date = ""
    po_number = ""
    total_amount = 0.0
    item_count = 0
    line_items: List[Dict[str, Any]] = []

    for seg in raw_segments:
        elements = seg.split("*")
        tag = elements[0].strip()

        if tag == "BIG" and len(elements) >= 3:
            # BIG*20260817*INV-994812*20260817*PO-4471
            date_raw = elements[1].strip()
            if len(date_raw) == 8:
                invoice_date = f"{date_raw[:4]}-{date_raw[4:6]}-{date_raw[6:]}"
            else:
                invoice_date = date_raw
            invoice_number = elements[2].strip()
            if len(elements) >= 5:
                po_number = elements[4].strip()

        elif tag == "N1" and len(elements) >= 3:
            # N1*SU*US Foods Inc
            entity_type = elements[1].strip()
            if entity_type in ("SU", "VN", "SE"):
                vendor_name = elements[2].strip()

        elif tag == "IT1" and len(elements) >= 5:
            # IT1*1*12*CA*45.50**VN*SKU-88219*CB*Romaine Cases
            try:
                line_no = int(elements[1].strip()) if elements[1].strip().isdigit() else len(line_items) + 1
                qty = float(elements[2].strip())
                unit = elements[3].strip()
                unit_price = float(elements[4].strip())
                
                sku = ""
                description = f"Item #{line_no}"
                
                # Scan qualifier value pairs starting after position 4
                non_empty = [e.strip() for e in elements[5:] if e.strip()]
                idx = 0
                while idx < len(non_empty) - 1:
                    qual = non_empty[idx]
                    val = non_empty[idx + 1]
                    if qual in ("VN", "VP", "SK"):
                        sku = val
                        idx += 2
                    elif qual in ("CB", "IN", "ND"):
                        description = val
                        idx += 2
                    else:
                        idx += 1


                item_total = round(qty * unit_price, 2)
                line_items.append({
                    "line_number": line_no,
                    "item_name": description,
                    "sku": sku,
                    "quantity": qty,
                    "unit": unit,
                    "unit_price": unit_price,
                    "extended_cost": item_total,
                })
            except Exception:
                continue

        elif tag == "TDS" and len(elements) >= 2:
            # TDS*142050 (in cents or decimal)
            try:
                raw_amt = float(elements[1].strip())
                # If cents format (e.g. 142050 for 1420.50)
                if raw_amt > 1000 and float(elements[1].strip()).is_integer() and "." not in elements[1]:
                    total_amount = raw_amt / 100.0
                else:
                    total_amount = raw_amt
            except ValueError:
                pass

        elif tag == "CTT" and len(elements) >= 2:
            try:
                item_count = int(elements[1].strip())
            except ValueError:
                pass

    if not item_count:
        item_count = len(line_items)

    if not total_amount and line_items:
        total_amount = round(sum(item["extended_cost"] for item in line_items), 2)

    return {
        "vendor_name": vendor_name,
        "invoice_number": invoice_number,
        "invoice_date": invoice_date,
        "po_number": po_number,
        "total_amount": total_amount,
        "item_count": item_count,
        "line_items": line_items,
    }


def parse_edi810_to_markdown(content: str) -> str:
    """Parses EDI 810 string into canonical Markdown with YAML frontmatter."""
    data = parse_edi810_content(content)
    
    frontmatter = [
        "---",
        f"title: \"EDI 810 Invoice: {data['vendor_name']} ({data['invoice_number']})\"",
        "type: invoice",
        f"vendor: \"{data['vendor_name']}\"",
        f"invoice_number: \"{data['invoice_number']}\"",
        f"invoice_date: \"{data['invoice_date']}\"",
        f"total_amount: {data['total_amount']}",
        f"item_count: {data['item_count']}",
        "---",
        "",
        f"# Invoice {data['invoice_number']} — {data['vendor_name']}",
        "",
        f"**Invoice Date:** {data['invoice_date']} | **Total Amount:** ${data['total_amount']:.2f} | **Item Count:** {data['item_count']}",
        "",
        "## Itemized Line Items",
        "",
        "| Line | Item Description | SKU | Qty | Unit | Unit Price | Extended Cost |",
        "|---|---|---|---|---|---|---|",
    ]

    for item in data["line_items"]:
        frontmatter.append(
            f"| {item['line_number']} | {item['item_name']} | {item['sku'] or '—'} | {item['quantity']} | {item['unit']} | ${item['unit_price']:.2f} | ${item['extended_cost']:.2f} |"
        )

    return "\n".join(frontmatter)
