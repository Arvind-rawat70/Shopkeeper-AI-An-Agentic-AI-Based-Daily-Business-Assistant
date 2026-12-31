import re

import pandas as pd


def model_item_id_for_product(product_id, mapping: str) -> str:
    """Return a mapped forecasting item ID, or the product ID as a fallback."""
    product_key = str(product_id).strip()
    for pair in mapping.split(";"):
        if ":" not in pair:
            continue
        mapped_product_id, item_id = pair.split(":", 1)
        if product_key == mapped_product_id.strip() and item_id.strip():
            return item_id.strip()
    return product_key


def build_direct_assistant_response(question: str) -> str | None:
    """Handle assistant identity and safely decline internal-system questions."""
    normalized_question = re.sub(r"\s+", " ", question.lower()).strip()
    normalized_question = re.sub(r"\byouself\b", "yourself", normalized_question)

    internal_system_patterns = (
        r"\btech(?:nology)? stack\b",
        r"\bwhat (?:technologies|technology|programming language|frameworks?)\b",
        r"\b(which|what)\b.{0,40}\b(model|llm|database|server|api|provider|tools?|frameworks?|programming language)\b",
        r"\bwhat is (?:this|the project|your system) built with\b",
        r"\bhow (?:was|is) (?:this|the project|your system) built\b",
        r"\bwhat (?:tools?|frameworks?|programming languages?)\b.{0,40}\b(used|use|using|built|run|power)\b",
        r"\b(system|software|application|app|backend|architecture|infrastructure)\b.{0,40}\b(details|design|work|built|implemented|configured|run|powered)\b",
        r"\b(model|llm|database|server|api|provider)\b.{0,30}\b(which|what|name|used|use|running|powered)\b",
        r"\b(system prompt|source code|internal configuration|environment variables|credentials|api key)\b",
    )
    if any(re.search(pattern, normalized_question) for pattern in internal_system_patterns):
        return (
            "Sorry, I can’t provide internal system, implementation, or configuration details. "
            "I can help with questions about your shop’s products, stock, sales, "
            "suppliers, expenses, or profit."
        )

    creator_patterns = (
        r"\bwho (?:made|created|built|developed|designed) (?:you|it|this|the app|the project|shopkeeper ai)\b",
        r"\b(?:who is|tell me) (?:the )?(?:creator|developer|owner|author|maker) (?:of )?(?:you|it|this|the app|the project|shopkeeper ai)\b",
        r"\bwho (?:owns|is behind) (?:it|this|the app|the project|shopkeeper ai)\b",
        r"\b(?:made|created|developed|built) by (?:who|whom)\b",
    )
    if any(re.search(pattern, normalized_question) for pattern in creator_patterns):
        return (
            "I was created by **Arvind Rawat**.\n\n"
            "LinkedIn: https://www.linkedin.com/in/arvind-rawat-27048b2b5/\n"
            "GitHub: https://github.com/Arvind-rawat70"
        )

    identity_patterns = (
        r"\bwho are you\b",
        r"\bwhat are you\b",
        r"\btell me about (yourself|you)\b",
        r"\bwhat do you do\b",
        r"\bwhat can you do\b",
        r"\bhow can you help\b",
    )
    if not any(re.search(pattern, normalized_question) for pattern in identity_patterns):
        return None

    return (
        "I’m Shopkeeper AI, a business assistant for retail shops. I can look up "
        "products, stock, sales, suppliers, and expenses from the shop’s stored "
        "data, and help summarize business performance. Demand forecasting is "
        "experimental, so I won’t treat its estimates as reliable until the "
        "real-store data has been validated."
    )


def direct_business_query_kind(question: str) -> str | None:
    """Identify common shop-data queries that can use deterministic SQL."""
    normalized_question = re.sub(r"\s+", " ", question.lower()).strip()
    normalized_question = normalized_question.replace("’", "'")

    low_stock_patterns = (
        r"\blow[- ]stock\b",
        r"\blow in stock\b",
        r"\bproducts? with (?:low|limited) stock\b",
        r"\bstock (?:is )?below (?:the )?(?:threshold|10)\b",
    )
    if any(re.search(pattern, normalized_question) for pattern in low_stock_patterns):
        return "low_stock"

    today_sales_patterns = (
        r"\btoday'?s (?:sales|transactions?)\b",
        r"\b(?:sales|transactions?) (?:for |from )?today\b",
        r"\bwhat (?:were|are) (?:the )?(?:sales|transactions?) today\b",
    )
    if any(re.search(pattern, normalized_question) for pattern in today_sales_patterns):
        return "today_sales"

    return None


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