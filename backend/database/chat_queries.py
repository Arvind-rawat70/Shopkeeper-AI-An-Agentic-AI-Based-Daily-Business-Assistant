"""Deterministic read-only SQL templates for common shop questions."""
import re


def build_common_shop_query(question: str) -> tuple[str, str] | None:
    """Return (intent, SQL) for common questions, or None for LLM fallback."""
    normalized = re.sub(r"\s+", " ", question.lower()).strip().replace("’", "'")

    if any(re.search(pattern, normalized) for pattern in (
        r"\blow[- ]stock\b",
        r"\blow in stock\b",
        r"\bproducts? with (?:low|limited) stock\b",
        r"\bstock (?:is )?below (?:the )?(?:threshold|10)\b",
    )):
        return "low_stock", """
SELECT product_id, name, category, stock_quantity
FROM products
WHERE stock_quantity <= 10
ORDER BY stock_quantity ASC, name ASC
LIMIT 200
"""

    if any(re.search(pattern, normalized) for pattern in (
        r"\btoday'?s (?:sales|transactions?)\b",
        r"\b(?:sales|transactions?) (?:for |from )?today\b",
        r"\bwhat (?:were|are) (?:the )?(?:sales|transactions?) today\b",
    )):
        return "today_sales", """
SELECT s.sale_id, p.name AS product_name, s.quantity, s.sale_price,
       (s.quantity * s.sale_price) AS sale_total, s.sale_date
FROM sales s
JOIN products p ON p.product_id = s.product_id
WHERE DATE(s.sale_date) = CURDATE()
ORDER BY s.sale_date, s.sale_id
LIMIT 200
"""

    if (
        re.search(r"\b(which|what) supplier\b", normalized)
        and re.search(r"\b(each|every|all) products?\b", normalized)
    ) or re.search(r"\bsupplier for each product\b", normalized):
        return "supplier_mapping", """
SELECT p.product_id, p.name AS product_name, p.category,
       s.name AS supplier_name, s.contact AS supplier_contact
FROM products p
LEFT JOIN suppliers s ON s.supplier_id = p.supplier_id
ORDER BY p.name
LIMIT 200
"""

    top_match = re.search(
        r"\btop\s*(\d{1,3})\s+(?:(?:best[- ]?)?(?:selling|sold)\s+)?products?\b|"
        r"\btop\s*(\d{1,3})\s+(?:best[- ]?)?sellers?\b",
        normalized,
    )
    if top_match:
        limit = max(1, min(int(top_match.group(1) or top_match.group(2)), 100))
        return "top_sellers", f"""
SELECT p.product_id, p.name AS product_name, p.category,
       SUM(s.quantity) AS units_sold,
       SUM(s.quantity * s.sale_price) AS sales_revenue
FROM sales s
JOIN products p ON p.product_id = s.product_id
GROUP BY p.product_id, p.name, p.category
ORDER BY units_sold DESC, p.name ASC
LIMIT {limit}
"""

    if (
        re.search(r"\b(expenses?|spending)\b", normalized)
        and re.search(r"\b(this|current) month\b", normalized)
    ):
        return "monthly_expenses", """
SELECT expense_id, description, amount, expense_date
FROM expenses
WHERE YEAR(expense_date) = YEAR(CURDATE())
  AND MONTH(expense_date) = MONTH(CURDATE())
ORDER BY expense_date DESC, expense_id DESC
LIMIT 200
"""

    if (
        re.search(r"\b(profit|profitable)\b", normalized)
        and re.search(r"\b(this|current) month\b", normalized)
    ):
        return "monthly_profit", """
SELECT
    COALESCE(sales_totals.revenue, 0) AS revenue,
    COALESCE(sales_totals.product_cost, 0) AS product_cost,
    COALESCE(expense_totals.total_expenses, 0) AS expenses,
    COALESCE(sales_totals.revenue, 0)
      - COALESCE(sales_totals.product_cost, 0)
      - COALESCE(expense_totals.total_expenses, 0) AS estimated_net_profit
FROM (
    SELECT SUM(s.quantity * s.sale_price) AS revenue,
           SUM(s.quantity * p.purchase_price) AS product_cost
    FROM sales s
    JOIN products p ON p.product_id = s.product_id
    WHERE YEAR(s.sale_date) = YEAR(CURDATE())
      AND MONTH(s.sale_date) = MONTH(CURDATE())
) AS sales_totals
CROSS JOIN (
    SELECT SUM(amount) AS total_expenses
    FROM expenses
    WHERE YEAR(expense_date) = YEAR(CURDATE())
      AND MONTH(expense_date) = MONTH(CURDATE())
) AS expense_totals
"""

    return None
