import re

import pandas as pd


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