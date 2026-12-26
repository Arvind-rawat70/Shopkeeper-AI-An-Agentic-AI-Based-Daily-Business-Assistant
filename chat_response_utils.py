import re

import pandas as pd


def monthly_profitability_request(question: str) -> tuple[str, int | None] | None:
    """Recognize monthly profit ranking questions and their optional year."""
    normalized_question = re.sub(r"\s+", " ", question.lower()).strip()
    if "month" not in normalized_question or not re.search(r"\bprofit(?:able)?\b", normalized_question):
        return None

    if re.search(r"\b(most|highest|maximum|best)\b", normalized_question):
        direction = "highest"
    elif re.search(r"\b(least|lowest|minimum|worst)\b", normalized_question):
        direction = "lowest"
    else:
        return None

    year_match = re.search(r"\b(20\d{2})\b", normalized_question)
    year = int(year_match.group(1)) if year_match else None
    # Preserve the older, distinct request for the lowest-revenue profitable
    # month in a particular year; it is handled separately by the UI.
    if direction == "lowest" and year and re.search(r"\b(sales|revenue)\b", normalized_question):
        return None
    return direction, year


def build_direct_business_answer(question: str, result_df: pd.DataFrame) -> str | None:
    """Return a concise deterministic answer for supported single-fact queries."""
    normalized_question = re.sub(r"\s+", " ", question.lower()).strip()
    if "lowest stock" not in normalized_question:
        return None
    if result_df is None or result_df.empty:
        return None
    if "name" not in result_df.columns or "stock_quantity" not in result_df.columns:
        return None

    stocks = pd.to_numeric(result_df["stock_quantity"], errors="coerce")
    valid_rows = result_df.loc[stocks.notna()].copy()
    if valid_rows.empty:
        return None

    lowest_index = pd.to_numeric(valid_rows["stock_quantity"], errors="coerce").idxmin()
    product = valid_rows.loc[lowest_index]
    name = str(product["name"])
    quantity = int(product["stock_quantity"])
    return (
        f"The product with the lowest stock right now is {name}, "
        f"with {quantity} units currently in stock."
    )