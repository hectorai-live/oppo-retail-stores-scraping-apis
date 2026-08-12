"""
Step 1 of the run: read the product ids / URLs from the Google Sheet.

    sheet_client.py  - the raw gspread call. Raises on failure.
    product_ids.py   - wraps it, explains every failure, never raises.

`read_product_ids()` is the only thing the rest of the project needs.
"""

from .product_ids import read_product_ids
from .sheet_client import read_ids_from_sheet

__all__ = ["read_product_ids", "read_ids_from_sheet"]
