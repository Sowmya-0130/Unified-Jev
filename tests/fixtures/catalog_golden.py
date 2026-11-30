"""Test-only SQL catalog fixture (not used in production)."""
from __future__ import annotations

from sql_catalog import JoinEdge, SqlCatalog


def golden_dupont_catalog() -> SqlCatalog:
    tables = {
        ("dupoint_email_data", "orders"): {
            "OrderID",
            "Order_Date",
            "Total_Amount",
            "Product_Name",
            "Customer_ID",
        },
        ("dbo", "customers"): {"customer_id", "customer_name", "email"},
        ("dbo", "orders"): {
            "order_id",
            "customer_id",
            "total_amount",
            "order_date",
        },
        ("dbo", "amh_data"): {"document_type", "fine_amount"},
        ("dbo", "dupoint_email_data.orders"): {"OrderID", "Total_Amount"},
    }
    display = {
        ("dupoint_email_data", "orders"): ("dupoint_email_data", "Orders"),
        ("dbo", "dupoint_email_data.orders"): ("dbo", "dupoint_email_data.orders"),
        ("dbo", "orders"): ("dbo", "orders"),
        ("dbo", "customers"): ("dbo", "customers"),
        ("dbo", "amh_data"): ("dbo", "AMH_Data"),
    }
    column_types = {
        ("dupoint_email_data", "orders", "orderid"): "INT",
        ("dupoint_email_data", "orders", "order_date"): "DATETIME",
        ("dupoint_email_data", "orders", "total_amount"): "DECIMAL(18,2)",
        ("dupoint_email_data", "orders", "product_name"): "NVARCHAR(255)",
        ("dupoint_email_data", "orders", "customer_id"): "INT",
        ("dbo", "customers", "customer_id"): "INT",
        ("dbo", "customers", "customer_name"): "NVARCHAR(255)",
        ("dbo", "customers", "email"): "NVARCHAR(255)",
        ("dbo", "orders", "order_id"): "INT",
        ("dbo", "orders", "customer_id"): "INT",
        ("dbo", "orders", "total_amount"): "DECIMAL(18,2)",
        ("dbo", "orders", "order_date"): "DATETIME",
        ("dbo", "amh_data", "document_type"): "NVARCHAR(255)",
        ("dbo", "amh_data", "fine_amount"): "DECIMAL(18,2)",
    }
    row_counts = {
        ("dupoint_email_data", "orders"): 20,
        ("dbo", "customers"): 50,
        ("dbo", "orders"): 100,
        ("dbo", "amh_data"): 12,
        ("dbo", "dupoint_email_data.orders"): 0,
    }
    joins = [
        JoinEdge(
            parent=("dbo", "orders"),
            parent_column="customer_id",
            ref=("dbo", "customers"),
            ref_column="customer_id",
        )
    ]
    return SqlCatalog(
        tables=tables,
        display_names=display,
        column_types=column_types,
        row_counts=row_counts,
        join_edges=joins,
    )


def golden_catalog() -> SqlCatalog:
    """Canonical test catalog (import only from tests/)."""
    return golden_dupont_catalog()
