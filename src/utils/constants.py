"""Domain constants and controlled mappings for NIGHT OWL."""

from __future__ import annotations

CANONICAL_CITIES: tuple[str, ...] = ("Bengaluru", "Mumbai", "Gurugram", "Hyderabad")

CITY_STANDARDIZATION_MAP: dict[str, str] = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}

LAUNCH_TIMESTAMP_IST: str = "2026-09-28 00:00:00"
LAUNCH_DATE_STR: str = "2026-09-28"
DATASET_START_DATE_STR: str = "2026-08-03"
DATASET_END_DATE_STR: str = "2026-11-22"

NIGHT_START_HOUR: int = 0   # inclusive: 00:00:00 IST
NIGHT_END_HOUR: int = 4     # exclusive: 04:00:00 IST

IST_TIMEZONE: str = "Asia/Kolkata"
UTC_TIMEZONE: str = "UTC"

SOURCE_SYSTEM_APP: str = "app"
SOURCE_SYSTEM_LEGACY_POS: str = "legacy_pos"

STATUS_DELIVERED: str = "DELIVERED"
STATUS_REFUNDED: str = "REFUNDED"
STATUS_CANCELLED: str = "CANCELLED"

EXPERIMENT_FREE_DELIVERY: str = "free_delivery"
EXPERIMENT_CONTROL: str = "control"

REQUIRED_RAW_FILES: tuple[str, ...] = (
    "orders.csv",
    "customers.csv",
    "stores.csv",
    "riders.csv",
    "experiment_assignment.csv",
    "cost_sheet.json",
    "cost_rider_by_hour.csv",
)

EXPECTED_ORDERS_COLUMNS: tuple[str, ...] = (
    "order_id",
    "customer_id",
    "store_id",
    "rider_id",
    "city",
    "created_at",
    "source_system",
    "status",
    "gmv",
    "discount",
    "delivery_fee",
    "promo_code",
    "promised_minutes",
    "delivered_minutes",
    "is_test",
)
