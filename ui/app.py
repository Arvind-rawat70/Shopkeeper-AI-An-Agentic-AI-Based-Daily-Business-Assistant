import os
import re
import sys
import time
import ssl
import uuid
from pathlib import Path
from datetime import date, timedelta, datetime

import pandas as pd
import altair as alt
import requests
import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from langchain_groq import ChatGroq
from langsmith import traceable
import sqlglot
from sqlglot import exp

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.database.error_diagnostics import database_error_guidance

try:
    from chat_response_utils import (
        build_direct_assistant_response,
        build_direct_business_answer,
        monthly_profitability_request,
        model_item_id_for_product,
    )
    from backend.database.prompts.chat_prompts import (
        make_business_answer_prompt,
        make_sql_prompt as build_sql_prompt,
    )
    from backend.database.chat_queries import build_common_shop_query
    from backend.database.routing_rules import classify_request
except ImportError:
    # Streamlit deployments can occasionally start from an incomplete/stale
    # checkout. Keep the UI bootable if the root-level helper module is absent.
    def model_item_id_for_product(product_id, mapping: str) -> str:
        product_key = str(product_id).strip()
        for pair in mapping.split(";"):
            if ":" not in pair:
                continue
            mapped_product_id, item_id = pair.split(":", 1)
            if product_key == mapped_product_id.strip() and item_id.strip():
                return item_id.strip()
        return product_key

    def monthly_profitability_request(question: str):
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
        if direction == "lowest" and year and re.search(r"\b(sales|revenue)\b", normalized_question):
            return None
        return direction, year

    def build_direct_assistant_response(question: str):
        normalized_question = re.sub(r"\s+", " ", question.lower()).strip()
        normalized_question = re.sub(r"\byouself\b", "yourself", normalized_question)
        tech_stack_patterns = (
            r"\btech(?:nology)? stack\b",
            r"\bwhat (?:technologies|technology) (?:do you use|are you using)\b",
            r"\b(which|what)\b.{0,40}\b(model|llm|database|server|api|provider|tools?|frameworks?|programming language)\b",
            r"\bwhat is (?:this|the project) built with\b",
            r"\bwhat (?:tools?|frameworks?|programming languages?)\b.{0,40}\b(used|use|using|built|run|power)\b",
            r"\b(system|software|application|app|backend|architecture|infrastructure)\b.{0,40}\b(details|design|work|built|implemented|configured|run|powered)\b",
            r"\b(model|llm|database|server|api|provider)\b.{0,30}\b(which|what|name|used|use|using|running|powered)\b",
            r"\b(system prompt|source code|internal configuration|environment variables|credentials|api key)\b",
        )
        if any(re.search(pattern, normalized_question) for pattern in tech_stack_patterns):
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
        if any(re.search(pattern, normalized_question) for pattern in identity_patterns):
            return (
                "I’m Shopkeeper AI, a business assistant for retail shops. I can look up "
                "products, stock, sales, suppliers, and expenses from the shop’s stored "
                "data, and help summarize business performance. Demand forecasting is "
                "experimental, so I won’t treat its estimates as reliable until the "
                "real-store data has been validated."
            )
        return None

    def build_common_shop_query(question: str):
        return None

    def classify_request(messages) -> str | None:
        return None

    def build_sql_prompt(question: str):
        return f"Return only a read-only MySQL SELECT query for this shop-data question: {question}"

    def make_business_answer_prompt(question: str, columns, rows):
        return (
            "Answer warmly and concisely using only this query result. "
            f"Question: {question}\nColumns: {columns}\nRows: {rows[:20]}"
        )

    def build_direct_business_answer(question: str, result_df: pd.DataFrame):
        normalized_question = re.sub(r"\s+", " ", question.lower()).strip()
        if "lowest stock" not in normalized_question or result_df is None or result_df.empty:
            return None
        if "name" not in result_df.columns or "stock_quantity" not in result_df.columns:
            return None
        stocks = pd.to_numeric(result_df["stock_quantity"], errors="coerce")
        valid_rows = result_df.loc[stocks.notna()]
        if valid_rows.empty:
            return None
        lowest_index = pd.to_numeric(valid_rows["stock_quantity"], errors="coerce").idxmin()
        product = valid_rows.loc[lowest_index]
        return (
            f"The product with the lowest stock right now is {product['name']}, "
            f"with {int(product['stock_quantity'])} units currently in stock."
        )

# Import the logger from its actual package location; logging is optional if
# the hosting platform does not permit writing to the app directory.
try:
    from backend.database.logger import init_db, write_log

    try:
        init_db()
    except Exception:
        pass
except Exception:
    def write_log(*args, **kwargs):
        pass

load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(PROJECT_ROOT / "database" / ".env")

# Streamlit Community Cloud stores deployment variables in st.secrets rather
# than the process environment. Bridge scalar secrets for existing config code.
try:
    for secret_name, secret_value in st.secrets.items():
        if isinstance(secret_value, (str, int, float, bool)):
            os.environ.setdefault(secret_name, str(secret_value))
except Exception:
    # Local runs may not have a Streamlit secrets file configured.
    pass

# -------------------------------------------------------------------
# Configuration
# -------------------------------------------------------------------
st.set_page_config(
    page_title="Shopkeeper AI",
    page_icon="🛍️",
    layout="wide",
    initial_sidebar_state="expanded",
)

raw_host = os.getenv("DB_HOST", "localhost").strip()
raw_port = os.getenv("DB_PORT", "3306").strip()
if ":" in raw_host and raw_host.count(":") == 1:
    candidate_host, candidate_port = raw_host.rsplit(":", 1)
    if candidate_port.isdigit():
        raw_host = candidate_host
        raw_port = candidate_port

DB_USER = os.getenv("DB_USER", "")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_HOST = raw_host or "localhost"
DB_PORT = raw_port or "3306"
DB_NAME = os.getenv("DB_NAME", "shopkeeper_ai")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL",  "openai/gpt-oss-120b")
API_BASE_URL = os.getenv("SHOPKEEPER_API_URL", "http://127.0.0.1:8000")

ALLOWED_TABLES = {"products", "suppliers", "sales", "expenses"}
MAX_CHAT_ROWS = 200


# -------------------------------------------------------------------
# Connections
# -------------------------------------------------------------------
@st.cache_resource
def get_engine():
    """Create one reusable SQLAlchemy connection pool."""
    if not all([DB_USER, DB_PASSWORD, DB_HOST, DB_NAME]):
        raise ValueError(
            "Set DB_USER, DB_PASSWORD, DB_HOST, and DB_NAME in your project .env file before starting Streamlit."
        )

    url = URL.create(
        drivername="mysql+pymysql",
        username=DB_USER,
        password=DB_PASSWORD,
        host=DB_HOST,
        port=int(DB_PORT),
        database=DB_NAME,
    )
    is_local_database = DB_HOST.lower() in {"localhost", "127.0.0.1", "::1"}
    ssl_setting = os.getenv("DB_SSL", "false" if is_local_database else "true").lower()
    connect_args = {}
    if ssl_setting in {"1", "true", "yes", "on"}:
        connect_args["ssl"] = ssl.create_default_context()
    return create_engine(
        url,
        connect_args=connect_args,
        pool_pre_ping=True,
        pool_recycle=1800,
    )


@st.cache_resource
def get_llm():
    if not GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY is missing from your .env file.")
    return ChatGroq(
        model=GROQ_MODEL,
        temperature=0.0,
        api_key=GROQ_API_KEY,
    )


def read_df(query, params=None):
    """Read a SQL query into a DataFrame."""
    return pd.read_sql(text(query), get_engine(), params=params or {})


def scalar(query, params=None, default=0):
    try:
        df = read_df(query, params)
        if df.empty:
            return default
        value = df.iloc[0, 0]
        return default if pd.isna(value) else value
    except Exception:
        return default


def money(value):
    try:
        return f"₹{float(value):,.2f}"
    except (TypeError, ValueError):
        return "₹0.00"


def make_sql_prompt(question):
        return build_sql_prompt(question)


def validate_readonly_sql(sql):
    """Allow only a single SELECT query over the app's allow-listed tables."""
    sql = sql.strip()
    sql = re.sub(r"^```(?:sql)?\s*", "", sql, flags=re.IGNORECASE)
    sql = re.sub(r"\s*```$", "", sql).strip()

    if not sql:
        raise ValueError("The assistant did not produce a SQL query.")
    if ";" in sql.rstrip(";"):
        raise ValueError("Only one SQL statement is allowed.")
    sql = sql.rstrip(";").strip()

    blocked = re.compile(
        r"\b(insert|update|delete|drop|alter|create|truncate|replace|"
        r"grant|revoke|call|outfile|load_file|sleep|benchmark|"
        r"information_schema|performance_schema|mysql\.|sys\.)\b",
        flags=re.IGNORECASE,
    )
    if blocked.search(sql):
        raise ValueError("The generated query contains a blocked SQL operation.")

    try:
        parsed = sqlglot.parse_one(sql, read="mysql")
    except Exception as exc:
        raise ValueError(f"Could not parse the generated SQL: {exc}") from exc

    # Only a SELECT query (or a WITH query whose body is SELECT) is accepted.
    if not isinstance(parsed, (exp.Select, exp.Subquery, exp.Union, exp.Intersect, exp.Except, exp.With)):
        raise ValueError("Only read-only SELECT queries are allowed.")

    cte_names = {
        cte.alias_or_name.lower()
        for cte in parsed.find_all(exp.CTE)
        if getattr(cte, "alias_or_name", None)
    }

    for table in parsed.find_all(exp.Table):
        table_name = table.name.lower() if table.name else ""
        if table_name in cte_names:
            continue
        if table_name not in ALLOWED_TABLES:
            raise ValueError(
                f"The query referenced '{table_name}', which is not an allowed table."
            )

    # Avoid potentially dangerous SQL functions even inside a SELECT.
    for func in parsed.find_all(exp.Func):
        func_name = func.sql_name().upper()
        if func_name in {"SLEEP", "BENCHMARK", "LOAD_FILE"}:
            raise ValueError(f"The SQL function {func_name} is not allowed.")

    # Bound results. Add a limit only when one isn't already present.
    if not parsed.args.get("limit"):
        sql += f" LIMIT {MAX_CHAT_ROWS}"
    return sql


def _trace_chat_inputs(inputs):
    return {"question": inputs.get("question", "")}


def _trace_chat_outputs(outputs):
    answer = outputs[0] if isinstance(outputs, (tuple, list)) and outputs else outputs
    return {"answer": str(answer)}


@traceable(
    name="Shopkeeper AI - Chat Request",
    run_type="chain",
    tags=["shopkeeper-ai", "streamlit", "chat-request"],
    metadata={"interface": "streamlit"},
    process_inputs=_trace_chat_inputs,
    process_outputs=_trace_chat_outputs,
)
def ask_business_question(question):
    """Generate safe read-only SQL and return the matching rows as a DataFrame."""
    started_at = time.perf_counter()
    direct_assistant_answer = build_direct_assistant_response(question)
    if direct_assistant_answer:
        return direct_assistant_answer, None, None

    specialist = classify_request([("user", question)])
    if specialist in {"reorder", "recommendation"}:
        from backend.database.agent import graph as shopkeeper_agent_graph

        agent_result = shopkeeper_agent_graph.invoke(
            {"messages": [("user", question)]},
            config={
                "configurable": {"thread_id": uuid.uuid4().hex},
                "run_name": "Shopkeeper AI - Streamlit",
                "tags": ["shopkeeper-ai", "streamlit", specialist],
                "metadata": {"interface": "streamlit", "specialist": specialist},
            },
        )
        return agent_result["messages"][-1].content, None, None

    common_query = build_common_shop_query(question)
    if common_query:
        query_kind, sql = common_query
        sql = validate_readonly_sql(sql)
        result_df = read_df(sql)

        if query_kind == "low_stock":
            if result_df.empty:
                answer = "Good news—no products are at or below the low-stock threshold of 10 units."
            else:
                items = ", ".join(
                    f"{row['name']} ({int(row['stock_quantity'])} units)"
                    for _, row in result_df.iterrows()
                )
                answer = f"I found {len(result_df)} low-stock product(s) at or below 10 units: {items}."
            return answer, sql, result_df

        if query_kind == "today_sales":
            if result_df.empty:
                answer = "I couldn't find any sales recorded for today in the available data."
            else:
                total_revenue = pd.to_numeric(result_df["sale_total"], errors="coerce").fillna(0).sum()
                total_units = pd.to_numeric(result_df["quantity"], errors="coerce").fillna(0).sum()
                answer = (
                    f"You have {len(result_df)} sale record(s) today, covering "
                    f"{int(total_units)} unit(s) and {money(total_revenue)} in recorded sales."
                )
            return answer, sql, result_df

        if query_kind == "supplier_mapping":
            assigned = int(result_df["supplier_name"].notna().sum()) if not result_df.empty else 0
            answer = (
                f"Here are the supplier details for {assigned} of {len(result_df)} products. "
                "Products without a listed supplier are marked as unavailable in the table."
                if assigned
                else "I couldn't find supplier details for the products in the available data."
            )
            return answer, sql, result_df

        if query_kind == "top_sellers":
            if result_df.empty:
                answer = "I couldn't find sales records to identify top-selling products in the available data."
            else:
                top = result_df.iloc[0]
                answer = (
                    f"The top-selling product in the returned results is {top['product_name']}, "
                    f"with {int(top['units_sold'])} units sold. The table shows the full ranking."
                )
            return answer, sql, result_df

        if query_kind == "monthly_expenses":
            if result_df.empty:
                answer = "I couldn't find any expense records for this month in the available data."
            else:
                total_expenses = pd.to_numeric(result_df["amount"], errors="coerce").fillna(0).sum()
                answer = (
                    f"I found {len(result_df)} expense record(s) this month, "
                    f"totaling {money(total_expenses)}."
                )
            return answer, sql, result_df

        if query_kind == "monthly_profit":
            row = result_df.iloc[0]
            answer = (
                f"Your estimated net profit this month is {money(row['estimated_net_profit'])}. "
                f"That includes {money(row['revenue'])} in revenue, "
                f"{money(row['product_cost'])} in product costs, and {money(row['expenses'])} in expenses."
            )
            return answer, sql, result_df

    llm = get_llm()
    try:
        write_log(datetime.utcnow().isoformat(), "INFO", "ui_question", question, {"source": "ui"})
    except Exception:
        pass

    # Handle this strict monthly-profitability question deterministically.
    # It avoids LLM-generated GROUP BY errors and is fully compatible with
    # MySQL's ONLY_FULL_GROUP_BY mode.
    q = question.strip().lower()
    profitability_request = monthly_profitability_request(question)
    if profitability_request:
        direction, requested_year = profitability_request
        year_filter_sales = "WHERE YEAR(s.sale_date) = :year" if requested_year else ""
        year_filter_expenses = "WHERE YEAR(expense_date) = :year" if requested_year else ""
        sort_order = "DESC" if direction == "highest" else "ASC"
        sql = f"""
WITH monthly_sales AS (
    SELECT
        YEAR(s.sale_date) AS sales_year,
        MONTH(s.sale_date) AS sales_month,
        SUM(s.quantity * s.sale_price) AS revenue,
        SUM(s.quantity * p.purchase_price) AS product_cost
    FROM sales s
    JOIN products p ON p.product_id = s.product_id
    {year_filter_sales}
    GROUP BY YEAR(s.sale_date), MONTH(s.sale_date)
), monthly_expenses AS (
    SELECT
        YEAR(expense_date) AS expense_year,
        MONTH(expense_date) AS expense_month,
        SUM(amount) AS total_expense
    FROM expenses
    {year_filter_expenses}
    GROUP BY YEAR(expense_date), MONTH(expense_date)
)
SELECT
    ms.sales_year AS year,
    ms.sales_month AS month_number,
    ms.revenue,
    ms.product_cost,
    IFNULL(me.total_expense, 0) AS expenses,
    ms.revenue - ms.product_cost - IFNULL(me.total_expense, 0) AS net_profit
FROM monthly_sales ms
LEFT JOIN monthly_expenses me
  ON ms.sales_year = me.expense_year
 AND ms.sales_month = me.expense_month
ORDER BY net_profit {sort_order}, ms.sales_year DESC, ms.sales_month ASC
LIMIT 1
"""
        params = {"year": requested_year} if requested_year else None
        sql = validate_readonly_sql(sql)
        result_df = read_df(sql, params)
        if result_df.empty:
            answer = "No monthly sales records were found" + (f" for {requested_year}." if requested_year else ".")
        else:
            row = result_df.iloc[0]
            month_names = ["", "January", "February", "March", "April", "May", "June",
                           "July", "August", "September", "October", "November", "December"]
            month_name = month_names[int(row["month_number"])]
            year_text = f" {int(row['year'])}" if not requested_year else ""
            qualifier = "most" if direction == "highest" else "least"
            answer = (
                f"The {qualifier} profitable month is {month_name}{year_text}, "
                f"with estimated net profit of {money(row['net_profit'])}."
            )
        try:
            write_log(datetime.utcnow().isoformat(), "INFO", "generated_sql", sql,
                      {"source": "ui", "deterministic": True})
            write_log(datetime.utcnow().isoformat(), "INFO", "assistant_answer", answer,
                      {"source": "ui", "direct": True,
                       "response_time_ms": round((time.perf_counter() - started_at) * 1000, 2)})
        except Exception:
            pass
        return answer, sql, None

    asks_lowest_profitable_month = (
        "month" in q
        and ("lowest" in q or "least" in q or "minimum" in q)
        and ("sales" in q or "revenue" in q)
        and ("profit" in q or "profitable" in q)
        and re.search(r"20\d{2}", q)
    )

    if asks_lowest_profitable_month:
        year_match = re.search(r"20\d{2}", q)
        year = int(year_match.group(0))
        sql = """
WITH monthly_sales AS (
    SELECT
        YEAR(s.sale_date) AS sales_year,
        MONTH(s.sale_date) AS sales_month,
        SUM(s.quantity * s.sale_price) AS revenue,
        SUM(s.quantity * p.purchase_price) AS product_cost,
        SUM(s.quantity * s.sale_price) - SUM(s.quantity * p.purchase_price) AS gross_profit
    FROM sales s
    JOIN products p ON p.product_id = s.product_id
    WHERE YEAR(s.sale_date) = :year
    GROUP BY YEAR(s.sale_date), MONTH(s.sale_date)
),
monthly_expenses AS (
    SELECT
        YEAR(expense_date) AS expense_year,
        MONTH(expense_date) AS expense_month,
        SUM(amount) AS total_expense
    FROM expenses
    WHERE YEAR(expense_date) = :year
    GROUP BY YEAR(expense_date), MONTH(expense_date)
)
SELECT
    ms.sales_month AS month_number,
    ms.revenue,
    ms.product_cost,
    ms.gross_profit,
    IFNULL(me.total_expense, 0) AS expenses,
    ms.gross_profit - IFNULL(me.total_expense, 0) AS net_profit
FROM monthly_sales ms
LEFT JOIN monthly_expenses me
  ON ms.sales_year = me.expense_year
 AND ms.sales_month = me.expense_month
WHERE ms.gross_profit - IFNULL(me.total_expense, 0) > 0
ORDER BY ms.revenue ASC
LIMIT 1
"""
        result_df = read_df(sql, {"year": year})
        sql = validate_readonly_sql(sql)
        try:
            write_log(datetime.utcnow().isoformat(), "INFO", "generated_sql", sql, {"source": "ui", "deterministic": True})
        except Exception:
            pass

        if result_df.empty:
            answer = f"No profitable month with sales was found for {year}."
        else:
            row = result_df.iloc[0]
            month_names = ["", "January", "February", "March", "April", "May", "June",
                           "July", "August", "September", "October", "November", "December"]
            month_number = int(row["month_number"])
            answer = (
                f"The month with the lowest sales and positive profit in {year} is "
                f"{month_names[month_number]}, with sales of {money(row['revenue'])} "
                f"and estimated net profit of {money(row['net_profit'])}."
            )

        try:
            write_log(datetime.utcnow().isoformat(), "INFO", "assistant_answer", answer,
                      {"source": "ui", "direct": True, "response_time_ms": round((time.perf_counter() - started_at) * 1000, 2)})
        except Exception:
            pass
        return answer, sql, None

    date_match = re.search(r"(\d{1,2})[/-](\d{1,2})[/-](20\d{2})", q)
    if date_match and ("units" in q or "sold" in q):
        day, month, year = int(date_match.group(1)), int(date_match.group(2)), int(date_match.group(3))
        product_name = None
        product_match = re.search(r"(?:of|for)\s+(.+?)\s+(?:were\s+)?sold", question, flags=re.IGNORECASE)
        if product_match:
            product_name = product_match.group(1).strip()
        sql = "SELECT IFNULL(SUM(s.quantity), 0) AS total_units_sold FROM sales s JOIN products p ON p.product_id = s.product_id WHERE s.sale_date = :sale_date"
        params = {"sale_date": date(year, month, day)}
        if product_name:
            sql += " AND p.name LIKE :product_name"
            params["product_name"] = f"%{product_name}%"
        result_df = read_df(sql, params)
        sql = validate_readonly_sql(sql)
        units = int(result_df.iloc[0]["total_units_sold"])
        answer = f"{units} units of {product_name} were sold on {day}/{month}/{year}." if product_name else f"A total of {units} units were sold on {day}/{month}/{year}."
        return answer, sql, None

    report_year_match = re.search(r"20\d{2}", q)
    report_year = int(report_year_match.group(0)) if report_year_match else 2026
    asks_all_months = "month" in q and ("all" in q or "every" in q or "each" in q) and ("sales" in q or "revenue" in q or "profit" in q)
    asks_october = "october" in q or "octobar" in q

    if asks_all_months or asks_october:
        if asks_october:
            sql = """
WITH ms AS (
 SELECT YEAR(s.sale_date) AS sales_year, MONTH(s.sale_date) AS sales_month,
 SUM(s.quantity*s.sale_price) AS revenue,
 SUM(s.quantity*s.sale_price)-SUM(s.quantity*p.purchase_price) AS gross_profit
 FROM sales s JOIN products p ON p.product_id=s.product_id
 WHERE MONTH(s.sale_date)=10 AND YEAR(s.sale_date) IN (:previous_year,:current_year)
 GROUP BY YEAR(s.sale_date),MONTH(s.sale_date)
), me AS (
 SELECT YEAR(expense_date) AS expense_year,MONTH(expense_date) AS expense_month,
 SUM(amount) AS total_expense
 FROM expenses
 WHERE MONTH(expense_date)=10 AND YEAR(expense_date) IN (:previous_year,:current_year)
 GROUP BY YEAR(expense_date),MONTH(expense_date)
)
SELECT ms.sales_year AS year,ms.revenue,ms.gross_profit,
IFNULL(me.total_expense,0) AS expenses,
ms.gross_profit-IFNULL(me.total_expense,0) AS net_profit
FROM ms LEFT JOIN me ON ms.sales_year=me.expense_year AND ms.sales_month=me.expense_month
ORDER BY ms.sales_year DESC LIMIT 2
"""
            params = {"previous_year": report_year - 1, "current_year": report_year}
        else:
            sql = """
WITH ms AS (
 SELECT YEAR(s.sale_date) AS sales_year,MONTH(s.sale_date) AS sales_month,
 SUM(s.quantity*s.sale_price) AS revenue,
 SUM(s.quantity*s.sale_price)-SUM(s.quantity*p.purchase_price) AS gross_profit
 FROM sales s JOIN products p ON p.product_id=s.product_id
 WHERE YEAR(s.sale_date)=:year
 GROUP BY YEAR(s.sale_date),MONTH(s.sale_date)
), me AS (
 SELECT YEAR(expense_date) AS expense_year,MONTH(expense_date) AS expense_month,
 SUM(amount) AS total_expense
 FROM expenses WHERE YEAR(expense_date)=:year
 GROUP BY YEAR(expense_date),MONTH(expense_date)
)
SELECT ms.sales_month AS month_number,ms.revenue,ms.gross_profit,
IFNULL(me.total_expense,0) AS expenses,
ms.gross_profit-IFNULL(me.total_expense,0) AS net_profit
FROM ms LEFT JOIN me ON ms.sales_year=me.expense_year AND ms.sales_month=me.expense_month
ORDER BY ms.sales_month ASC LIMIT 12
"""
            params = {"year": report_year}
        result_df = read_df(sql, params)
        sql = validate_readonly_sql(sql)
        month_names = ["","January","February","March","April","May","June","July","August","September","October","November","December"]
        if result_df.empty:
            answer = f"No matching monthly records were found for {report_year}."
        elif asks_october:
            answer = "October comparison:\n" + "\n".join(f"- {int(r['year'])}: sales {money(r['revenue'])}, net profit {money(r['net_profit'])}." for _, r in result_df.iterrows())
        else:
            answer = f"Here is the monthly sales and profit report for {report_year}:\n" + "\n".join(f"- {month_names[int(r['month_number'])]}: sales {money(r['revenue'])}, expenses {money(r['expenses'])}, net profit {money(r['net_profit'])}." for _, r in result_df.iterrows())
        return answer, sql, None

    sql_response = llm.invoke(make_sql_prompt(question))
    try:
        sql = validate_readonly_sql(str(sql_response.content))
    except ValueError as exc:
        if "Could not parse the generated SQL" not in str(exc):
            raise
        answer = (
            "Sorry, I couldn't safely understand that as a question about your shop data. "
            "I can help with products, stock, sales, suppliers, expenses, and profit. "
            "Please rephrase your question around one of those topics."
        )
        try:
            write_log(
                datetime.utcnow().isoformat(),
                "WARNING",
                "chat_out_of_scope",
                question,
                {"source": "ui", "reason": "invalid_generated_sql"},
            )
        except Exception:
            pass
        return answer, None, None
    # Log the generated SQL
    try:
        write_log(datetime.utcnow().isoformat(), "INFO", "generated_sql", sql, {"source": "ui"})
    except Exception:
        pass

    # Use a read-only MySQL user for the app in production as an additional safeguard.
    result_df = read_df(sql)

    direct_answer = build_direct_business_answer(question, result_df)
    if direct_answer:
        # For single-fact questions, do not expose the whole table or unrelated columns.
        try:
            elapsed_ms = (time.perf_counter() - started_at) * 1000
            write_log(
                datetime.utcnow().isoformat(),
                "INFO",
                "assistant_answer",
                direct_answer,
                {"source": "ui", "direct": True, "response_time_ms": round(elapsed_ms, 2)},
            )
        except Exception:
            pass
        return direct_answer, sql, None

    # Handle month-based reports deterministically. This avoids invalid
    # LLM-generated joins and GROUP BY expressions under ONLY_FULL_GROUP_BY.
    report_year_match = re.search(r"20\d{2}", q)
    report_year = int(report_year_match.group(0)) if report_year_match else 2026

    asks_all_months = (
        "month" in q
        and ("all" in q or "every" in q or "each" in q)
        and ("sales" in q or "revenue" in q or "profit" in q)
    )
    asks_october = "october" in q or "octobar" in q

    if asks_all_months or asks_october:
        if asks_october:
            sql = """
WITH monthly_sales AS (
    SELECT YEAR(s.sale_date) AS sales_year,
           MONTH(s.sale_date) AS sales_month,
           SUM(s.quantity * s.sale_price) AS revenue,
           SUM(s.quantity * s.sale_price) - SUM(s.quantity * p.purchase_price) AS gross_profit
    FROM sales s JOIN products p ON p.product_id = s.product_id
    WHERE MONTH(s.sale_date) = 10
      AND YEAR(s.sale_date) IN (:previous_year, :current_year)
    GROUP BY YEAR(s.sale_date), MONTH(s.sale_date)
), monthly_expenses AS (
    SELECT YEAR(expense_date) AS expense_year,
           MONTH(expense_date) AS expense_month,
           SUM(amount) AS total_expense
    FROM expenses
    WHERE MONTH(expense_date) = 10
      AND YEAR(expense_date) IN (:previous_year, :current_year)
    GROUP BY YEAR(expense_date), MONTH(expense_date)
)
SELECT ms.sales_year AS year,
       ms.revenue,
       ms.gross_profit,
       IFNULL(me.total_expense, 0) AS expenses,
       ms.gross_profit - IFNULL(me.total_expense, 0) AS net_profit
FROM monthly_sales ms
LEFT JOIN monthly_expenses me
  ON ms.sales_year = me.expense_year AND ms.sales_month = me.expense_month
ORDER BY ms.sales_year DESC LIMIT 2
"""
            params = {"previous_year": report_year - 1, "current_year": report_year}
        else:
            sql = """
WITH monthly_sales AS (
    SELECT YEAR(s.sale_date) AS sales_year,
           MONTH(s.sale_date) AS sales_month,
           SUM(s.quantity * s.sale_price) AS revenue,
           SUM(s.quantity * s.sale_price) - SUM(s.quantity * p.purchase_price) AS gross_profit
    FROM sales s JOIN products p ON p.product_id = s.product_id
    WHERE YEAR(s.sale_date) = :year
    GROUP BY YEAR(s.sale_date), MONTH(s.sale_date)
), monthly_expenses AS (
    SELECT YEAR(expense_date) AS expense_year,
           MONTH(expense_date) AS expense_month,
           SUM(amount) AS total_expense
    FROM expenses
    WHERE YEAR(expense_date) = :year
    GROUP BY YEAR(expense_date), MONTH(expense_date)
)
SELECT ms.sales_month AS month_number,
       ms.revenue,
       ms.gross_profit,
       IFNULL(me.total_expense, 0) AS expenses,
       ms.gross_profit - IFNULL(me.total_expense, 0) AS net_profit
FROM monthly_sales ms
LEFT JOIN monthly_expenses me
  ON ms.sales_year = me.expense_year AND ms.sales_month = me.expense_month
ORDER BY ms.sales_month ASC LIMIT 12
"""
            params = {"year": report_year}

        result_df = read_df(sql, params)
        sql = validate_readonly_sql(sql)
        month_names = ["", "January", "February", "March", "April", "May", "June",
                       "July", "August", "September", "October", "November", "December"]
        if result_df.empty:
            answer = f"No matching monthly records were found for {report_year}."
        elif asks_october:
            lines = ["October comparison:"]
            for _, row in result_df.iterrows():
                lines.append(f"- {int(row['year'])}: sales {money(row['revenue'])}, net profit {money(row['net_profit'])}.")
            answer = "\n".join(lines)
        else:
            lines = [f"Here is the monthly sales and profit report for {report_year}:\n"]
            for _, row in result_df.iterrows():
                month_number = int(row["month_number"])
                lines.append(f"- {month_names[month_number]}: sales {money(row['revenue'])}, expenses {money(row['expenses'])}, net profit {money(row['net_profit'])}.")
            answer = "\n".join(lines)

        try:
            write_log(datetime.utcnow().isoformat(), "INFO", "assistant_answer", answer,
                      {"source": "ui", "direct": True,
                       "response_time_ms": round((time.perf_counter() - started_at) * 1000, 2)})
            write_log(datetime.utcnow().isoformat(), "INFO", "generated_sql", sql,
                      {"source": "ui", "deterministic": True})
        except Exception:
            pass
        return answer, sql, None

    # Summarize the result without asking the LLM to generate or execute more SQL.
    summary_prompt = make_business_answer_prompt(
        question,
        list(result_df.columns),
        result_df.to_dict(orient="records"),
    )
    summary = llm.invoke(summary_prompt)
    elapsed_ms = (time.perf_counter() - started_at) * 1000
    # Log the assistant summary/answer
    try:
        write_log(
            datetime.utcnow().isoformat(),
            "INFO",
            "assistant_answer",
            str(summary.content),
            {"source": "ui", "response_time_ms": round(elapsed_ms, 2)},
        )
    except Exception:
        pass
    return str(summary.content), sql, result_df


# -------------------------------------------------------------------
# Page header and sidebar
# -------------------------------------------------------------------
if not all([DB_USER, DB_PASSWORD, DB_HOST, DB_NAME]):
    st.warning("Database is not configured yet. Add your MySQL connection details to the project .env file.")
    st.code(
        "DB_USER=your_db_user\n"
        "DB_PASSWORD=your_db_password\n"
        "DB_HOST=localhost\n"
        "DB_PORT=3306\n"
        "DB_NAME=shopkeeper_ai\n"
        "GROQ_API_KEY=your_groq_key\n"
        "GROQ_MODEL=openai/gpt-oss-120b",
        language="dotenv",
    )
    st.stop()

st.title("🛍️ Shopkeeper AI")
st.caption("Your intelligent retail business dashboard — inventory, sales, expenses and demand forecasting.")

with st.sidebar:
    st.header("💬 Shopkeeper Chat")
    st.write("Ask a question about your shop. The result table is generated to match your query.")

    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []

    for message in st.session_state.chat_history:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if message.get("data") is not None:
                st.dataframe(message["data"], use_container_width=True, hide_index=True)
            if message.get("sql") and message["role"] == "assistant":
                with st.expander("View SQL used"):
                    st.code(message["sql"], language="sql")

    question = st.chat_input(
        "e.g. Which products are low in stock?",
        key="shopkeeper_chat_input",
    )

    if question:
        st.session_state.chat_history.append({"role": "user", "content": question})
        try:
            with st.spinner("Checking your shop data..."):
                answer, generated_sql, result_df = ask_business_question(question)
            st.session_state.chat_history.append(
                {
                    "role": "assistant",
                    "content": answer,
                    "sql": generated_sql,
                    "data": None if result_df is None or result_df.empty or "The product with the lowest stock right now" in answer else result_df.copy(),
                }
            )
        except Exception as exc:
            exception_module = exc.__class__.__module__.lower()
            exception_name = exc.__class__.__name__.lower()
            if "sqlalchemy" in exception_module or any(
                marker in exception_name for marker in ("operationalerror", "databaseerror", "programmingerror")
            ):
                failure_message = database_error_guidance(exc)
            elif any(marker in exception_module for marker in ("groq", "openai", "httpx")):
                failure_message = (
                    "The AI query service is temporarily unavailable. Please retry shortly, "
                    "or try one of the standard shop questions shown below."
                )
            elif isinstance(exc, ValueError):
                failure_message = (
                    "I couldn't safely interpret that shop-data request. Please rephrase it "
                    "or ask about products, stock, suppliers, sales, expenses, or profit."
                )
            else:
                failure_message = (
                    "I couldn't complete that request because of an unexpected processing issue. "
                    "Please try again or ask a supported shop-data question."
                )
            st.session_state.chat_history.append(
                {
                    "role": "assistant",
                    "content": failure_message,
                    "sql": None,
                    "data": None,
                }
            )
            try:
                write_log(
                    datetime.utcnow().isoformat(),
                    "ERROR",
                    "ui_error",
                    f"Chat request failed: {exc}",
                    {
                        "source": "ui",
                        "exception_type": exc.__class__.__name__,
                        "exception_module": exc.__class__.__module__,
                        "query": question,
                    },
                )
            except Exception:
                pass
        st.rerun()

    st.divider()
    st.caption("Examples")
    st.markdown(
        "- Which products are low in stock?\n"
        "- What were today's sales?\n"
        "- Show the top 10 selling products.\n"
        "- Which supplier provides each product?\n"
        "- What were my expenses this month?\n"
        "- Calculate estimated profit this month."
    )


# -------------------------------------------------------------------
# Dashboard
# -------------------------------------------------------------------
try:
    engine = get_engine()
    # Check database connectivity early and provide a clear error if it fails.
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
except Exception as exc:
    st.error(
        "Could not connect to MySQL. Check DB_USER, DB_PASSWORD, DB_HOST and DB_NAME "
        f"in your .env file. Details: {exc}"
    )
    st.stop()

# Date range controls
filter_col1, filter_col2 = st.columns([1, 3])
with filter_col1:
    period = st.selectbox("Sales period", ["Today", "Last 7 days", "Last 30 days", "All time"])
with filter_col2:
    st.caption("Dashboard metrics are calculated from your MySQL tables: products, sales, suppliers and expenses.")

if period == "Today":
    sales_where = "DATE(s.sale_date) = CURDATE()"
    expense_where = "DATE(e.expense_date) = CURDATE()"
elif period == "Last 7 days":
    sales_where = "s.sale_date >= DATE_SUB(CURDATE(), INTERVAL 6 DAY)"
    expense_where = "e.expense_date >= DATE_SUB(CURDATE(), INTERVAL 6 DAY)"
elif period == "Last 30 days":
    sales_where = "s.sale_date >= DATE_SUB(CURDATE(), INTERVAL 29 DAY)"
    expense_where = "e.expense_date >= DATE_SUB(CURDATE(), INTERVAL 29 DAY)"
else:
    sales_where = "1=1"
    expense_where = "1=1"

total_products = scalar("SELECT COUNT(*) FROM products")
low_stock_count = scalar("SELECT COUNT(*) FROM products WHERE stock_quantity <= 10")
supplier_count = scalar("SELECT COUNT(*) FROM suppliers")

revenue = scalar(
    f"SELECT COALESCE(SUM(s.quantity * s.sale_price), 0) "
    f"FROM sales s WHERE {sales_where}"
)
expenses_total = scalar(
    f"SELECT COALESCE(SUM(e.amount), 0) FROM expenses e WHERE {expense_where}"
)
estimated_cost = scalar(
    f"SELECT COALESCE(SUM(s.quantity * p.purchase_price), 0) "
    f"FROM sales s JOIN products p ON p.product_id = s.product_id "
    f"WHERE {sales_where}"
)
estimated_profit = float(revenue or 0) - float(estimated_cost or 0) - float(expenses_total or 0)

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Products", f"{int(total_products):,}")
k2.metric("Low-stock products", f"{int(low_stock_count):,}")
k3.metric("Sales revenue", money(revenue))
k4.metric("Expenses", money(expenses_total))
k5.metric("Estimated net profit", money(estimated_profit))

st.divider()

# Main dashboard tabs
tab_overview, tab_inventory, tab_sales, tab_forecast = st.tabs(
    ["📊 Overview", "📦 Inventory", "🧾 Sales & Expenses", "🔮 Demand & Reorder"]
)

with tab_overview:
    left, right = st.columns([1.5, 1])

    with left:
        st.subheader("Sales trend")
        try:
            years_df = read_df("SELECT DISTINCT YEAR(sale_date) AS year_value FROM sales ORDER BY year_value DESC")
            year_options = [int(y) for y in years_df["year_value"].tolist()] if not years_df.empty else [date.today().year]
            selected_year = st.selectbox("Select year", year_options, index=0, key="sales_year_filter")

            month_order = [
                "Jan", "Feb", "Mar", "Apr", "May", "Jun",
                "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"
            ]
            month_options = ["All months", *month_order]
            selected_month = st.radio(
                "Select month",
                options=month_options,
                index=0,
                horizontal=True,
                key="sales_month_filter",
            )

            query = """
                SELECT DATE_FORMAT(s.sale_date, '%Y-%m') AS month_key,
                       DATE_FORMAT(s.sale_date, '%b') AS month_name,
                       SUM(s.quantity * s.sale_price) AS revenue
                FROM sales s
                WHERE YEAR(s.sale_date) = :year
            """
            params = {"year": selected_year}

            if selected_month != "All months":
                query += " AND MONTH(s.sale_date) = :month_number "
                params["month_number"] = month_order.index(selected_month) + 1

            query += """
                GROUP BY DATE_FORMAT(s.sale_date, '%Y-%m'), DATE_FORMAT(s.sale_date, '%b')
                ORDER BY DATE_FORMAT(s.sale_date, '%Y-%m')
            """

            trend = read_df(query, params)
            if not trend.empty:
                trend["month_name"] = pd.Categorical(trend["month_name"], categories=month_order, ordered=True)
                trend = trend.sort_values("month_name").dropna(subset=["month_name"]).reset_index(drop=True)

                if selected_month == "All months":
                    chart = alt.Chart(trend).mark_bar(color="#4C78A8", cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
                        x=alt.X("month_name:N", title="Month", sort=month_order),
                        y=alt.Y("revenue:Q", title="Sales Revenue (₹)", axis=alt.Axis(format="~s")),
                        tooltip=[
                            alt.Tooltip("month_name:N", title="Month"),
                            alt.Tooltip("revenue:Q", title="Revenue (₹)", format=",.2f")
                        ],
                    ).properties(
                        title=f"Monthly Sales Revenue - {selected_year}",
                        height=300,
                        width="container",
                    ).configure_axis(labelAngle=0)
                    st.altair_chart(chart, use_container_width=True, theme="streamlit")
                    st.caption("Click a month above to focus on that month’s income trend.")
                else:
                    monthly_detail = read_df(
                        """
                        SELECT DATE(s.sale_date) AS sale_day,
                               SUM(s.quantity * s.sale_price) AS revenue
                        FROM sales s
                        WHERE YEAR(s.sale_date) = :year
                          AND MONTH(s.sale_date) = :month_number
                        GROUP BY DATE(s.sale_date)
                        ORDER BY DATE(s.sale_date)
                        """,
                        {"year": selected_year, "month_number": month_order.index(selected_month) + 1},
                    )

                    if not monthly_detail.empty or True:
                        monthly_detail["sale_day"] = pd.to_datetime(monthly_detail["sale_day"])

                        full_month = []
                        for day in range(1, 31):
                            try:
                                full_month.append(pd.Timestamp(year=selected_year, month=month_order.index(selected_month) + 1, day=day))
                            except ValueError:
                                continue

                        full_month_df = pd.DataFrame({"sale_day": full_month})
                        monthly_detail = full_month_df.merge(monthly_detail, on="sale_day", how="left")
                        monthly_detail["revenue"] = monthly_detail["revenue"].fillna(0)

                        detail_chart = alt.Chart(monthly_detail).mark_bar(color="#2E8B57", cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
                            x=alt.X("sale_day:T", title="Day", axis=alt.Axis(format="%d")),
                            y=alt.Y("revenue:Q", title=f"{selected_month} Income (₹)", axis=alt.Axis(format="~s")),
                            tooltip=[
                                alt.Tooltip("sale_day:T", title="Date", format="%b %d, %Y"),
                                alt.Tooltip("revenue:Q", title="Revenue (₹)", format=",.2f")
                            ],
                        ).properties(
                            title=f"{selected_month} Income Trend - {selected_year}",
                            height=300,
                            width="container",
                        ).configure_axis(labelAngle=0)
                        st.altair_chart(detail_chart, use_container_width=True, theme="streamlit")
                    else:
                        st.info(f"No sales found for {selected_month} in {selected_year}.")
            else:
                st.info(f"No sales found for {selected_month.lower()} in {selected_year}.")
        except Exception as exc:
            st.warning(f"Could not load the sales trend: {exc}")

    with right:
        st.subheader("Low-stock alerts")
        try:
            low_stock = read_df(
                """
                SELECT p.product_id, p.name AS product, p.category,
                       p.stock_quantity AS stock, p.selling_price,
                       s.name AS supplier
                FROM products p
                LEFT JOIN suppliers s ON s.supplier_id = p.supplier_id
                WHERE p.stock_quantity <= 10
                ORDER BY p.stock_quantity ASC
                LIMIT 20
                """
            )
            if low_stock.empty:
                st.success("No products currently have 10 or fewer units in stock.")
            else:
                st.dataframe(low_stock, use_container_width=True, hide_index=True)
        except Exception as exc:
            st.warning(f"Could not load low-stock products: {exc}")

with tab_inventory:
    st.subheader("Inventory table")
    inv_search = st.text_input("Search product name or category", key="inventory_search")
    try:
        inventory = read_df(
            """
            SELECT p.product_id, p.name AS product, p.category,
                   p.purchase_price, p.selling_price, p.stock_quantity,
                   s.name AS supplier, s.contact AS supplier_contact
            FROM products p
            LEFT JOIN suppliers s ON s.supplier_id = p.supplier_id
            ORDER BY p.name
            """
        )
        if inv_search:
            mask = (
                inventory.astype(str)
                .apply(lambda col: col.str.contains(inv_search, case=False, na=False))
                .any(axis=1)
            )
            inventory = inventory[mask]
        st.dataframe(inventory, use_container_width=True, hide_index=True)
        st.download_button(
            "Download inventory CSV",
            data=inventory.to_csv(index=False).encode("utf-8"),
            file_name="shopkeeper_inventory.csv",
            mime="text/csv",
        )
    except Exception as exc:
        st.error(f"Could not load inventory: {exc}")

with tab_sales:
    sales_col, expenses_col = st.columns(2)

    with sales_col:
        st.subheader("Sales revenue trend")
        try:
            sales_chart = read_df(
                f"""
                SELECT DATE(s.sale_date) AS sale_day,
                       SUM(s.quantity * s.sale_price) AS revenue
                FROM sales s
                WHERE {sales_where}
                GROUP BY DATE(s.sale_date)
                ORDER BY sale_day
                """
            )
            if not sales_chart.empty:
                sales_chart["sale_day"] = pd.to_datetime(sales_chart["sale_day"])
                st.line_chart(sales_chart.set_index("sale_day")["revenue"])
            else:
                st.info("No sales data available for the selected period.")
        except Exception as exc:
            st.warning(f"Could not render the sales chart: {exc}")

        st.subheader("Recent sales")
        try:
            recent_sales = read_df(
                """
                SELECT s.sale_id, s.sale_date, p.name AS product,
                       s.quantity, s.sale_price,
                       (s.quantity * s.sale_price) AS line_revenue
                FROM sales s
                JOIN products p ON p.product_id = s.product_id
                ORDER BY s.sale_date DESC
                LIMIT 100
                """
            )
            st.dataframe(recent_sales, use_container_width=True, hide_index=True)
            st.download_button(
                "Download sales CSV",
                data=recent_sales.to_csv(index=False).encode("utf-8"),
                file_name="shopkeeper_sales.csv",
                mime="text/csv",
                key="download_sales",
            )
        except Exception as exc:
            st.error(f"Could not load sales: {exc}")

    with expenses_col:
        st.subheader("Recent expenses")
        try:
            recent_expenses = read_df(
                """
                SELECT expense_id, description, amount, expense_date
                FROM expenses
                ORDER BY expense_date DESC
                LIMIT 100
                """
            )
            st.dataframe(recent_expenses, use_container_width=True, hide_index=True)
            st.download_button(
                "Download expenses CSV",
                data=recent_expenses.to_csv(index=False).encode("utf-8"),
                file_name="shopkeeper_expenses.csv",
                mime="text/csv",
                key="download_expenses",
            )
        except Exception as exc:
            st.error(f"Could not load expenses: {exc}")

with tab_forecast:
    st.subheader("Demand prediction and reorder recommendation")
    st.caption(
        "These buttons call your FastAPI endpoints. The model must receive product IDs "
        "and features compatible with the data used to train it."
    )

    try:
        product_options = read_df(
            """
            SELECT product_id, name, selling_price, stock_quantity
            FROM products
            ORDER BY name
            """
        )
    except Exception as exc:
        product_options = pd.DataFrame()
        st.error(f"Could not load products for forecasting: {exc}")

    if not product_options.empty:
        product_labels = {
            f'{row["name"]} (ID: {row["product_id"]})': row
            for _, row in product_options.iterrows()
        }
        selected_label = st.selectbox("Product", list(product_labels.keys()))
        selected = product_labels[selected_label]

        # The M5 model may expect item IDs such as HOBBIES_1_001.
        # This override lets the user map a MySQL product to the model's training ID.
        default_model_item_id = os.getenv("MODEL_ITEM_ID_MAP", "").strip()
        mapped_value = model_item_id_for_product(
            selected["product_id"], default_model_item_id
        )

        model_item_id = st.text_input(
            "Model item_id",
            value=mapped_value,
            help="Use the exact item_id format used during model training, such as HOBBIES_1_001. MySQL product_id values like 1 are not the same as training item_id values.",
        )

        c1, c2, c3 = st.columns(3)
        with c1:
            target_week = st.date_input("Target date", value=date.today() + timedelta(days=1))
        with c2:
            current_price = st.number_input(
                "Current selling price (₹)",
                min_value=0.01,
                value=max(0.01, float(selected["selling_price"] or 0.01)),
                step=1.0,
            )
        with c3:
            current_stock = st.number_input(
                "Current stock",
                min_value=0,
                value=max(0, int(selected["stock_quantity"] or 0)),
                step=1,
            )

        safe_stock = st.number_input("Safety stock", min_value=0, value=10, step=1)

        predict_col, reorder_col = st.columns(2)

        with predict_col:
            if st.button("Predict demand", type="primary", use_container_width=True):
                payload = {
                    "item_id": model_item_id,
                    "target_week": target_week.isoformat(),
                    "current_sell_price": float(current_price),
                }
                try:
                    response = requests.post(
                        f"{API_BASE_URL}/predict-demand",
                        json=payload,
                        timeout=60,
                    )
                    response.raise_for_status()
                    result = response.json()
                    st.success("Demand prediction received.")
                    st.metric("Predicted demand", result.get("predicted_demand", "—"))
                    st.json(result)
                except Exception as exc:
                    st.error(
                        f"Prediction request failed: {exc}. Make sure api.py is running "
                        "with `uvicorn api:app --reload`."
                    )

        with reorder_col:
            if st.button("Recommend reorder", use_container_width=True):
                payload = {
                    "item_id": model_item_id,
                    "target_week": target_week.isoformat(),
                    "current_sell_price": float(current_price),
                    "safe_stock": int(safe_stock),
                    "current_stock": int(current_stock),
                }
                try:
                    response = requests.post(
                        f"{API_BASE_URL}/reorder-recommendation",
                        json=payload,
                        timeout=60,
                    )
                    response.raise_for_status()
                    result = response.json()
                    st.success("Reorder recommendation received.")
                    st.metric("Recommended order quantity", result.get("recommended_order", "—"))
                    st.json(result)
                except Exception as exc:
                    st.error(
                        f"Reorder request failed: {exc}. Check that the endpoint exists "
                        "and that the request field names match your FastAPI model."
                    )
    else:
        st.info("Add products to the MySQL products table before using demand forecasting.")

st.divider()
st.caption(
    "Shopkeeper AI • Read-only chat queries • Forecasting via FastAPI • "
    "Estimated profit depends on the correctness of your stored prices and expenses."
)
