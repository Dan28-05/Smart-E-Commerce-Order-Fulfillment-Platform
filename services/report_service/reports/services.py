from decimal import Decimal
from typing import Any, Dict, List, Optional

from reports.client import OrderServiceClient, ProductServiceClient
from reports.models import ReportSnapshot, ReportType


def _to_decimal(val: Any) -> Decimal:
    if val is None or val == "":
        return Decimal("0.00")
    return Decimal(str(val))


def _filter_valid_orders(orders: List[Dict[str, Any]], status_filter: Optional[str]) -> List[Dict[str, Any]]:
    if status_filter:
        target = status_filter.upper()
        return [o for o in orders if o.get("status", "").upper() == target]
    # Mặc định không tính các đơn hàng đã hủy vào doanh thu / hàng đã bán
    return [o for o in orders if o.get("status", "").upper() != "CANCELLED"]


def _resolve_item_unit_cost(item: Dict[str, Any], product_map: Dict[int, Dict[str, Any]]) -> Decimal:
    """Lấy giá vốn đơn vị: ưu tiên snapshot trên OrderItem, fallback về Product Service."""
    unit_cost = _to_decimal(item.get("unit_cost"))
    if unit_cost > Decimal("0.00"):
        return unit_cost
    product = product_map.get(item.get("product_id"))
    if product:
        return _to_decimal(product.get("cost_price"))
    return Decimal("0.00")


def build_summary_report(status_filter: Optional[str] = None) -> Dict[str, Any]:
    """
    Tổng hợp báo cáo toàn hệ thống:
    - Số lượng hàng tồn & giá trị tồn kho
    - Số lượng hàng bán được
    - Doanh thu, Chi phí, Lợi nhuận & Tỷ suất lợi nhuận
    """
    products = ProductServiceClient().list_products()
    all_orders = OrderServiceClient().list_orders()

    product_map = {p["id"]: p for p in products}
    valid_orders = _filter_valid_orders(all_orders, status_filter)
    cancelled_count = sum(1 for o in all_orders if o.get("status", "").upper() == "CANCELLED")

    total_stock_quantity = 0
    total_inventory_cost_value = Decimal("0.00")
    total_inventory_retail_value = Decimal("0.00")

    for p in products:
        qty = int(p.get("stock_quantity", 0))
        price = _to_decimal(p.get("price"))
        cost_price = _to_decimal(p.get("cost_price"))
        total_stock_quantity += qty
        total_inventory_cost_value += qty * cost_price
        total_inventory_retail_value += qty * price

    total_sold_quantity = 0
    total_revenue = Decimal("0.00")
    total_cost = Decimal("0.00")

    for order in valid_orders:
        for item in order.get("items", []):
            qty = int(item.get("quantity", 0))
            revenue = _to_decimal(item.get("subtotal"))
            unit_cost = _resolve_item_unit_cost(item, product_map)
            cost = qty * unit_cost

            total_sold_quantity += qty
            total_revenue += revenue
            total_cost += cost

    total_profit = total_revenue - total_cost
    profit_margin = (
        round((total_profit / total_revenue) * Decimal("100"), 2)
        if total_revenue > Decimal("0.00")
        else Decimal("0.00")
    )

    return {
        "filter_status": status_filter.upper() if status_filter else "ALL_ACTIVE (EXCLUDING_CANCELLED)",
        "total_products": len(products),
        "total_stock_quantity": total_stock_quantity,
        "total_inventory_cost_value": str(total_inventory_cost_value),
        "total_inventory_retail_value": str(total_inventory_retail_value),
        "total_orders": len(valid_orders),
        "cancelled_orders_count": cancelled_count,
        "total_sold_quantity": total_sold_quantity,
        "total_revenue": str(total_revenue),
        "total_cost": str(total_cost),
        "total_profit": str(total_profit),
        "profit_margin_percent": str(profit_margin),
    }


def build_product_report(
    status_filter: Optional[str] = None,
    product_id_filter: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Báo cáo chi tiết theo từng sản phẩm:
    Tồn kho, số lượng đã bán, doanh thu, chi phí, lợi nhuận cho mỗi sản phẩm.
    """
    products = ProductServiceClient().list_products()
    all_orders = OrderServiceClient().list_orders()

    product_map = {p["id"]: p for p in products}
    valid_orders = _filter_valid_orders(all_orders, status_filter)

    # Khởi tạo thống kê cho từng sản phẩm
    stats: Dict[int, Dict[str, Any]] = {}
    for p in products:
        pid = p["id"]
        stock_qty = int(p.get("stock_quantity", 0))
        unit_price = _to_decimal(p.get("price"))
        cost_price = _to_decimal(p.get("cost_price"))
        stats[pid] = {
            "product_id": pid,
            "sku": p.get("sku", ""),
            "name": p.get("name", ""),
            "is_active": p.get("is_active", True),
            "unit_price": unit_price,
            "cost_price": cost_price,
            "stock_quantity": stock_qty,
            "inventory_cost_value": stock_qty * cost_price,
            "sold_quantity": 0,
            "revenue": Decimal("0.00"),
            "cost": Decimal("0.00"),
            "profit": Decimal("0.00"),
        }

    # Cộng dồn dữ liệu bán hàng từ các đơn hàng hợp lệ
    for order in valid_orders:
        for item in order.get("items", []):
            pid = item.get("product_id")
            qty = int(item.get("quantity", 0))
            revenue = _to_decimal(item.get("subtotal"))
            unit_cost = _resolve_item_unit_cost(item, product_map)
            cost = qty * unit_cost

            if pid not in stats:
                # Trường hợp sản phẩm đã bị xóa khỏi Product Service nhưng vẫn có trong lịch sử đơn
                stats[pid] = {
                    "product_id": pid,
                    "sku": "N/A",
                    "name": item.get("product_name", f"Product #{pid}"),
                    "is_active": False,
                    "unit_price": _to_decimal(item.get("unit_price")),
                    "cost_price": unit_cost,
                    "stock_quantity": 0,
                    "inventory_cost_value": Decimal("0.00"),
                    "sold_quantity": 0,
                    "revenue": Decimal("0.00"),
                    "cost": Decimal("0.00"),
                    "profit": Decimal("0.00"),
                }

            stats[pid]["sold_quantity"] += qty
            stats[pid]["revenue"] += revenue
            stats[pid]["cost"] += cost
            stats[pid]["profit"] = stats[pid]["revenue"] - stats[pid]["cost"]

    rows = list(stats.values())
    if product_id_filter is not None:
        rows = [r for r in rows if r["product_id"] == product_id_filter]

    # Tính tổng hợp
    total_stock = sum(r["stock_quantity"] for r in rows)
    total_sold = sum(r["sold_quantity"] for r in rows)
    total_revenue = sum((r["revenue"] for r in rows), Decimal("0.00"))
    total_cost = sum((r["cost"] for r in rows), Decimal("0.00"))
    total_profit = total_revenue - total_cost

    serialized_rows = [
        {
            "product_id": r["product_id"],
            "sku": r["sku"],
            "name": r["name"],
            "is_active": r["is_active"],
            "unit_price": str(r["unit_price"]),
            "cost_price": str(r["cost_price"]),
            "stock_quantity": r["stock_quantity"],
            "inventory_cost_value": str(r["inventory_cost_value"]),
            "sold_quantity": r["sold_quantity"],
            "revenue": str(r["revenue"]),
            "cost": str(r["cost"]),
            "profit": str(r["profit"]),
        }
        for r in rows
    ]

    return {
        "filter_status": status_filter.upper() if status_filter else "ALL_ACTIVE (EXCLUDING_CANCELLED)",
        "summary": {
            "product_count": len(serialized_rows),
            "total_stock_quantity": total_stock,
            "total_sold_quantity": total_sold,
            "total_revenue": str(total_revenue),
            "total_cost": str(total_cost),
            "total_profit": str(total_profit),
        },
        "products": serialized_rows,
    }


def build_order_report(
    status_filter: Optional[str] = None,
    order_id_filter: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Báo cáo chi tiết theo từng đơn hàng:
    Số lượng hàng bán trong đơn, doanh thu, chi phí, lợi nhuận của từng đơn và từng mặt hàng.
    """
    products = ProductServiceClient().list_products()
    all_orders = OrderServiceClient().list_orders()

    product_map = {p["id"]: p for p in products}
    total_stock_quantity = sum(int(p.get("stock_quantity", 0)) for p in products)

    if order_id_filter is not None:
        target_orders = [o for o in all_orders if o.get("id") == order_id_filter]
    else:
        target_orders = _filter_valid_orders(all_orders, status_filter)

    order_rows = []
    total_sold = 0
    total_revenue = Decimal("0.00")
    total_cost = Decimal("0.00")

    for order in target_orders:
        order_qty = 0
        order_rev = Decimal("0.00")
        order_cost = Decimal("0.00")
        item_rows = []

        for item in order.get("items", []):
            qty = int(item.get("quantity", 0))
            rev = _to_decimal(item.get("subtotal"))
            unit_cost = _resolve_item_unit_cost(item, product_map)
            cost = qty * unit_cost
            profit = rev - cost

            order_qty += qty
            order_rev += rev
            order_cost += cost

            item_rows.append({
                "product_id": item.get("product_id"),
                "product_name": item.get("product_name", ""),
                "quantity": qty,
                "unit_price": str(_to_decimal(item.get("unit_price"))),
                "unit_cost": str(unit_cost),
                "revenue": str(rev),
                "cost": str(cost),
                "profit": str(profit),
            })

        order_profit = order_rev - order_cost
        total_sold += order_qty
        total_revenue += order_rev
        total_cost += order_cost

        order_rows.append({
            "order_id": order.get("id"),
            "order_code": order.get("order_code"),
            "customer_name": order.get("customer_name"),
            "status": order.get("status"),
            "status_display": order.get("status_display", order.get("status")),
            "created_at": order.get("created_at"),
            "total_items_quantity": order_qty,
            "revenue": str(order_rev),
            "cost": str(order_cost),
            "profit": str(order_profit),
            "items": item_rows,
        })

    total_profit = total_revenue - total_cost

    return {
        "filter_status": status_filter.upper() if status_filter else "ALL_ACTIVE (EXCLUDING_CANCELLED)",
        "summary": {
            "order_count": len(order_rows),
            "total_stock_quantity": total_stock_quantity,
            "total_sold_quantity": total_sold,
            "total_revenue": str(total_revenue),
            "total_cost": str(total_cost),
            "total_profit": str(total_profit),
        },
        "orders": order_rows,
    }


def save_report_snapshot(
    report_type: str,
    report_data: Dict[str, Any],
    filter_status: str = "",
) -> ReportSnapshot:
    """Lưu bản chụp báo cáo vào cơ sở dữ liệu riêng (report_db.sqlite3)."""
    if report_type == ReportType.SUMMARY:
        summary = report_data
    else:
        summary = report_data.get("summary", {})

    snapshot = ReportSnapshot.objects.create(
        report_type=report_type,
        filter_status=filter_status or report_data.get("filter_status", ""),
        total_stock_quantity=int(summary.get("total_stock_quantity", 0)),
        total_sold_quantity=int(summary.get("total_sold_quantity", 0)),
        total_revenue=_to_decimal(summary.get("total_revenue")),
        total_cost=_to_decimal(summary.get("total_cost")),
        total_profit=_to_decimal(summary.get("total_profit")),
        payload=report_data,
    )
    return snapshot
