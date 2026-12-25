import os
import smtplib
import sys
from email.message import EmailMessage
from pathlib import Path
from html import escape

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv

from backend.database.agent import graph


load_dotenv()

host = os.getenv("EMAIL_HOST", "smtp.gmail.com")
port = int(os.getenv("EMAIL_PORT", "587"))
sender = os.getenv("EMAIL_SENDER")
password = (os.getenv("EMAIL_PASSWORD") or "").replace(" ", "")
recipient = os.getenv("OWNER_EMAIL", "arvii7706@gmail.com")

if len(password) != 16:
    raise SystemExit(f"Invalid App Password length: {len(password)}; expected 16")

report_prompt = """
Create a detailed Shopkeeper AI business report using the available database tools.
Use explicit date range 2026-12-24 to 2026-12-24.

You must call these tools where applicable:
1. get_revenue_and_profit
2. get_best_selling_products
3. get_slow_moving_products
4. get_low_stock_products
5. get_all_products
6. get_expenses_by_date_range

Do not read or use CSV files. Return only a concise but detailed business report with:
- report date
- revenue and estimated profit
- product costs and expenses
- top-selling products
- slow-moving products
- low-stock products
- restock recommendations
- key business recommendations

For every product table, include only these columns:
product_id, name, category, purchase_price, selling_price, stock_quantity, supplier_id.
Do not include sub_category, maximum_stock, or any other product columns.
Format all data tables using Markdown pipe-table syntax with matching header separators.
Do not use Unicode box-drawing characters, ellipsis, or broken row separators in tables.
Use rupee figures plainly and do not dump raw JSON.
"""

agent_result = graph.invoke(
    {"messages": [("user", report_prompt)]},
    config={"configurable": {"thread_id": "detailed-report-email"}},
)
report_text = agent_result["messages"][-1].content


def markdown_table_row(line: str):
    stripped = line.strip()
    if not stripped.startswith("|") or not stripped.endswith("|"):
        return None
    return [cell.strip() for cell in stripped[1:-1].split("|")]


def is_separator_row(cells):
    return bool(cells) and all(set(cell.replace("-", "")) <= set(":") for cell in cells)


def markdown_report_to_html(text: str):
    lines = text.splitlines()
    html = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()

        if not line:
            i += 1
            continue

        if line.startswith("|"):
            header = markdown_table_row(line)
            i += 1
            if i < len(lines):
                separator = markdown_table_row(lines[i])
                if header and separator and is_separator_row(separator):
                    i += 1
                    html.append('<table role="table"><thead><tr>')
                    html.extend(f"<th scope=\"col\">{escape(cell)}</th>" for cell in header)
                    html.append("</tr></thead><tbody>")
                    while i < len(lines):
                        row = markdown_table_row(lines[i])
                        if not row:
                            break
                        html.append("<tr>")
                        html.extend(f"<td>{escape(cell)}</td>" for cell in row)
                        html.append("</tr>")
                        i += 1
                    html.append("</tbody></table>")
                    continue

        if line.startswith("### "):
            html.append(f"<h3>{escape(line[4:].strip())}</h3>")
        elif line.startswith("## "):
            html.append(f"<h2>{escape(line[3:].strip())}</h2>")
        elif line.startswith("# "):
            html.append(f"<h1>{escape(line[2:].strip())}</h1>")
        elif line.startswith("- **"):
            label_end = line.find("**", 3)
            if label_end != -1:
                label = line[3:label_end]
                rest = line[label_end + 2:].lstrip(": ")
                html.append(f"<p><b>{escape(label)}</b>: {escape(rest)}</p>")
            else:
                html.append(f"<p>{escape(line)}</p>")
        elif line.startswith("- "):
            html.append(f"<p>&bull; {escape(line[2:].strip())}</p>")
        elif line in {"---", "***"}:
            pass
        else:
            html.append(f"<p>{escape(line)}</p>")
        i += 1

    return "".join(html)


html_report = f"""
<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body {{ margin:0; padding:24px; background:#f4f7fb; color:#1f2937; font-family:Arial,sans-serif; line-height:1.45; }}
.report {{ max-width:980px; margin:auto; background:#ffffff; border-radius:10px; padding:24px; box-shadow:0 2px 10px rgba(0,0,0,.08); }}
h1,h2,h3 {{ color:#172554; }}
p {{ margin:7px 0; }}
.table-wrap {{ width:100%; overflow-x:auto; }}
table {{ border-collapse:collapse; width:100%; margin:14px 0 20px; font-size:14px; }}
th {{ background:#1e3a8a; color:#ffffff; text-align:left; }}
th,td {{ border:1px solid #cbd5e1; padding:8px 10px; vertical-align:top; }}
tr:nth-child(even) td {{ background:#f8fafc; }}
@media (max-width:600px) {{ body {{ padding:8px; }} .report {{ padding:14px; }} th,td {{ padding:6px; font-size:12px; }} }}
</style>
</head>
<body><div class="report">{markdown_report_to_html(report_text)}</div></body>
</html>
"""

message = EmailMessage()
message["From"] = sender
message["To"] = recipient
message["Subject"] = "Shopkeeper AI — Detailed Agent-Based Business Report"
message.set_content(report_text)  # Set plain-text fallback
message.add_alternative(html_report, subtype="html")  # Add HTML content

with smtplib.SMTP(host, port, timeout=30) as smtp:
    smtp.starttls()
    smtp.login(sender, password)
    smtp.send_message(message)

print(f"AGENT_REPORT_SENT to {recipient}")
