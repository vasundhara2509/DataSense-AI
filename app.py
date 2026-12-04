import re
from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import streamlit as st
from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak

st.set_page_config(page_title="DataSense AI", page_icon="📊", layout="wide")


# -------------------------------------------------------------------
# DATASENSE AI V9 - VISUAL DESIGN SYSTEM
# -------------------------------------------------------------------
st.markdown(
    """
    <style>
    :root {
        --ds-accent: #4F46E5;
        --ds-accent-soft: rgba(99, 102, 241, 0.12);
        --ds-border: rgba(128, 128, 128, 0.22);
    }
    .block-container {
        max-width: 1450px;
        padding-top: 1.8rem;
        padding-bottom: 3rem;
    }
    [data-testid="stSidebar"] {
        border-right: 1px solid var(--ds-border);
    }
    [data-testid="stSidebar"] h1,
    [data-testid="stSidebar"] h2,
    [data-testid="stSidebar"] h3 {
        letter-spacing: -0.02em;
    }
    .ds-hero {
        padding: 1.35rem 1.5rem;
        border: 1px solid var(--ds-border);
        border-radius: 18px;
        background: linear-gradient(120deg, rgba(79,70,229,.13), rgba(14,165,233,.06));
        margin-bottom: 1rem;
    }
    .ds-eyebrow {
        text-transform: uppercase;
        letter-spacing: .12em;
        font-size: .72rem;
        font-weight: 700;
        opacity: .72;
        margin-bottom: .35rem;
    }
    .ds-title {
        font-size: clamp(1.8rem, 4vw, 2.55rem);
        line-height: 1.1;
        font-weight: 800;
        letter-spacing: -.045em;
        margin: 0;
    }
    .ds-subtitle {
        margin-top: .55rem;
        opacity: .78;
        font-size: 1rem;
    }
    .ds-status {
        display: inline-block;
        padding: .35rem .7rem;
        border: 1px solid var(--ds-border);
        border-radius: 999px;
        font-size: .78rem;
        font-weight: 650;
        margin-top: .9rem;
        background: rgba(255,255,255,.05);
    }
    div[data-testid="stMetric"] {
        border: 1px solid var(--ds-border);
        border-radius: 14px;
        padding: .85rem 1rem;
        background: rgba(128,128,128,.035);
    }
    div[data-testid="stMetricLabel"] p {
        font-size: .82rem;
        font-weight: 650;
    }
    .stTabs [data-baseweb="tab-list"] {
        gap: .35rem;
        border-bottom: 1px solid var(--ds-border);
    }
    .stTabs [data-baseweb="tab"] {
        border-radius: 10px 10px 0 0;
        padding: .65rem .95rem;
        font-weight: 650;
    }
    .stButton > button, .stDownloadButton > button {
        border-radius: 10px;
        font-weight: 650;
    }
    div[data-testid="stDataFrame"] {
        border: 1px solid var(--ds-border);
        border-radius: 12px;
        overflow: hidden;
    }
    div[data-testid="stExpander"] {
        border: 1px solid var(--ds-border);
        border-radius: 12px;
    }
    .ds-section-note {
        opacity: .72;
        font-size: .9rem;
        margin-top: -.35rem;
        margin-bottom: .8rem;
    }
    footer { visibility: hidden; }
    </style>
    """,
    unsafe_allow_html=True,
)


# -------------------------------------------------------------------
# DATA LOADING AND PREPARATION
# -------------------------------------------------------------------
def clean_column_names(df: pd.DataFrame) -> pd.DataFrame:
    """Make column names consistent while preserving their meaning."""
    df = df.copy()
    cleaned = []
    seen = {}

    for index, column in enumerate(df.columns):
        name = re.sub(
            r"_+",
            "_",
            re.sub(r"[^a-zA-Z0-9]+", "_", str(column).strip()),
        ).strip("_").lower()
        name = name or f"column_{index + 1}"

        seen[name] = seen.get(name, 0) + 1
        cleaned.append(name if seen[name] == 1 else f"{name}_{seen[name]}")

    df.columns = cleaned
    return df


def load_file(uploaded) -> pd.DataFrame:
    filename = uploaded.name.lower()
    if filename.endswith(".csv"):
        return pd.read_csv(uploaded)
    if filename.endswith((".xlsx", ".xls")):
        return pd.read_excel(uploaded)
    raise ValueError("Please upload a CSV or Excel file.")


def profile_data(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "column": df.columns,
        "data_type": [str(df[col].dtype) for col in df.columns],
        "missing_values": [int(df[col].isna().sum()) for col in df.columns],
        "unique_values": [int(df[col].nunique(dropna=True)) for col in df.columns],
    })


def make_basic_insights(df: pd.DataFrame) -> list[str]:
    """Create dataset-independent insights from the uploaded data."""
    insights = [
        f"The dataset contains {len(df):,} rows and {len(df.columns)} columns.",
        f"There are {int(df.isna().sum().sum()):,} missing cells across the dataset.",
        f"There are {int(df.duplicated().sum()):,} fully duplicated rows.",
    ]

    # Numeric column insights
    schema = detect_dataset_schema(df)
    numeric = df[schema["measures"]]
    for column in numeric.columns[:8]:
        series = pd.to_numeric(numeric[column], errors="coerce").dropna()
        if series.empty:
            continue

        insights.append(
            f"'{column}' has an average of {series.mean():,.2f}, "
            f"a minimum of {series.min():,.2f}, and a maximum of {series.max():,.2f}."
        )

        if len(series) >= 4:
            q1 = series.quantile(0.25)
            q3 = series.quantile(0.75)
            iqr = q3 - q1
            if iqr > 0:
                outliers = int(((series < q1 - 1.5 * iqr) |
                                (series > q3 + 1.5 * iqr)).sum())
                if outliers:
                    insights.append(
                        f"'{column}' has {outliers} potential outlier value(s) "
                        "using the 1.5×IQR rule."
                    )

    # Categorical column insights
    schema = detect_dataset_schema(df)
    # Use detected category roles instead of dtype aliases so this works across
    # supported pandas versions, including newer pandas string dtypes.
    categorical = df[schema["categories"]]
    for column in categorical.columns[:8]:
        values = categorical[column].dropna().astype(str)
        counts = values.value_counts()
        if not counts.empty:
            share = counts.iloc[0] / max(len(values), 1) * 100
            insights.append(
                f"The most frequent value in '{column}' is "
                f"'{counts.index[0]}' ({int(counts.iloc[0])} records, {share:.1f}% "
                "of non-missing values)."
            )

    # Strong numeric correlations, when enough numeric columns exist
    if len(numeric.columns) >= 2:
        corr = numeric.corr(numeric_only=True)
        pairs = []
        columns = list(corr.columns)
        for i in range(len(columns)):
            for j in range(i + 1, len(columns)):
                value = corr.iloc[i, j]
                if pd.notna(value):
                    pairs.append((abs(float(value)), float(value), columns[i], columns[j]))
        if pairs:
            strength, value, left, right = max(pairs, key=lambda item: item[0])
            if strength >= 0.5:
                direction = "positive" if value > 0 else "negative"
                insights.append(
                    f"'{left}' and '{right}' have a {direction} correlation "
                    f"(correlation coefficient {value:.2f}). Correlation does not "
                    "necessarily mean causation."
                )

    return insights


def is_identifier_column(column: str) -> bool:
    """Identify columns that represent record IDs rather than measures."""
    name = str(column).lower().strip()
    return (
        name in {"id", "uuid", "guid"}
        or name.endswith(("_id", "_uuid", "_number", "_code"))
        or "identifier" in name
    )


def detect_date_columns(df: pd.DataFrame) -> list[str]:
    """Detect date/time columns by dtype, name, and parseable values."""
    detected = []
    for column in df.columns:
        name = str(column).lower()
        if pd.api.types.is_datetime64_any_dtype(df[column]):
            detected.append(column)
            continue
        if any(token in name for token in ("date", "time", "timestamp")):
            detected.append(column)
            continue
        if df[column].dtype == "object" or str(df[column].dtype) in {"str", "string"}:
            non_missing = int(df[column].notna().sum())
            if non_missing:
                parsed = pd.to_datetime(df[column], errors="coerce")
                if parsed.notna().sum() / non_missing >= 0.8:
                    detected.append(column)
    return detected


def detect_dataset_schema(df: pd.DataFrame) -> dict:
    """Classify dataset fields into identifiers, dates, categories and measures."""
    identifiers = [col for col in df.columns if is_identifier_column(col)]
    dates = detect_date_columns(df)
    numeric = list(df.select_dtypes(include="number").columns)

    measures = [
        col for col in numeric
        if col not in identifiers and col not in dates
    ]
    categories = [
        col for col in df.columns
        if col not in identifiers
        and col not in dates
        and col not in measures
    ]

    return {
        "identifiers": identifiers,
        "dates": dates,
        "categories": categories,
        "measures": measures,
    }


def calculate_business_kpis(df: pd.DataFrame) -> list[tuple[str, str, str]]:
    """
    Calculate only KPIs supported by available columns.
    Returns (KPI label, formatted value, explanation).
    """
    schema = detect_dataset_schema(df)
    columns = list(df.columns)
    lower_map = {str(col).lower(): col for col in columns}

    def find_named(candidates):
        for candidate in candidates:
            for lower_name, original in lower_map.items():
                if candidate == lower_name or candidate in lower_name:
                    return original
        return None

    kpis = []
    quantity_col = find_named(["quantity", "units", "qty"])
    price_col = find_named(["unit_price", "price_per_unit", "selling_price"])
    revenue_col = find_named(["revenue", "sales_amount", "total_sales", "sales", "amount"])
    order_col = find_named(["order_id", "transaction_id", "invoice_id", "order_number"])

    # Avoid using an ID column as a numeric measure.
    if revenue_col in schema["identifiers"]:
        revenue_col = None
    if quantity_col in schema["identifiers"]:
        quantity_col = None
    if price_col in schema["identifiers"]:
        price_col = None

    if revenue_col and pd.api.types.is_numeric_dtype(df[revenue_col]):
        revenue = pd.to_numeric(df[revenue_col], errors="coerce")
        kpis.append((
            "Total revenue",
            f"{revenue.sum():,.2f}",
            f"Sum of '{revenue_col}'."
        ))
        kpis.append((
            "Average revenue per record",
            f"{revenue.mean():,.2f}",
            f"Mean of '{revenue_col}' across non-missing records."
        ))
    elif quantity_col and price_col:
        quantity = pd.to_numeric(df[quantity_col], errors="coerce")
        price = pd.to_numeric(df[price_col], errors="coerce")
        discount_col = find_named(["discount", "discount_rate"])
        if discount_col and pd.api.types.is_numeric_dtype(df[discount_col]):
            discount = pd.to_numeric(df[discount_col], errors="coerce").fillna(0)
            # Interpret discounts as rates only when values are between 0 and 1.
            if discount.dropna().empty or discount.dropna().between(0, 1).all():
                calculated_revenue = quantity * price * (1 - discount)
            else:
                calculated_revenue = quantity * price
        else:
            calculated_revenue = quantity * price

        kpis.append((
            "Estimated total revenue",
            f"{calculated_revenue.sum(skipna=True):,.2f}",
            f"Calculated from '{quantity_col}' × '{price_col}'"
            + (f" with '{discount_col}' discount." if discount_col else ".")
        ))
        kpis.append((
            "Average estimated order-line value",
            f"{calculated_revenue.mean(skipna=True):,.2f}",
            "Mean estimated value per dataset row; this is not necessarily "
            "average order value if an order contains multiple rows."
        ))

    if quantity_col and pd.api.types.is_numeric_dtype(df[quantity_col]):
        total_quantity = pd.to_numeric(df[quantity_col], errors="coerce").sum()
        kpis.append((
            "Total quantity",
            f"{total_quantity:,.2f}",
            f"Sum of '{quantity_col}'."
        ))

    if order_col:
        unique_orders = int(df[order_col].nunique(dropna=True))
        kpis.append((
            "Unique orders / transactions",
            f"{unique_orders:,}",
            f"Distinct values in '{order_col}'."
        ))

    return kpis


def make_pdf_chart_image(fig) -> BytesIO:
    """Render a Matplotlib figure into an in-memory PNG for the PDF report."""
    image_buffer = BytesIO()
    fig.savefig(image_buffer, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    image_buffer.seek(0)
    return image_buffer


def build_pdf_report_charts(df: pd.DataFrame) -> list:
    """Create useful chart images from detected date, category and measure fields."""
    chart_images = []
    schema = detect_dataset_schema(df)
    measures = schema["measures"]
    dates = schema["dates"]
    categories = schema["categories"]

    # Correlation heatmap for numeric measures
    if len(measures) >= 2:
        numeric = df[measures].apply(pd.to_numeric, errors="coerce")
        corr = numeric.corr()
        if not corr.empty and corr.notna().any().any():
            fig, ax = plt.subplots(figsize=(8.2, 4.8))
            image = ax.imshow(corr, cmap="RdBu_r", vmin=-1, vmax=1, aspect="auto")
            ax.set_xticks(range(len(corr.columns)))
            ax.set_yticks(range(len(corr.index)))
            ax.set_xticklabels(corr.columns, rotation=35, ha="right")
            ax.set_yticklabels(corr.index)
            for row in range(len(corr.index)):
                for col in range(len(corr.columns)):
                    value = corr.iloc[row, col]
                    if pd.notna(value):
                        ax.text(col, row, f"{value:.2f}", ha="center", va="center", fontsize=8)
            ax.set_title("Correlation heatmap")
            fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
            fig.tight_layout()
            chart_images.append(("Correlation heatmap", make_pdf_chart_image(fig)))

    # Time trend for the first detected date and measure fields
    if dates and measures:
        date_col, measure_col = dates[0], measures[0]
        trend = pd.DataFrame({
            "date": pd.to_datetime(df[date_col], errors="coerce"),
            "value": pd.to_numeric(df[measure_col], errors="coerce"),
        }).dropna()
        if not trend.empty:
            trend["period"] = trend["date"].dt.to_period("M").dt.start_time
            summary = trend.groupby("period", as_index=False)["value"].sum()
            if len(summary) >= 2:
                fig, ax = plt.subplots(figsize=(8.2, 4.2))
                ax.plot(summary["period"], summary["value"], marker="o", linewidth=2)
                ax.set_title(f"Monthly trend: {measure_col}")
                ax.set_xlabel("Month")
                ax.set_ylabel(f"Total {measure_col}")
                ax.grid(True, alpha=0.25)
                fig.autofmt_xdate()
                fig.tight_layout()
                chart_images.append(("Monthly trend", make_pdf_chart_image(fig)))

    # Category performance for first category and first numeric measure
    if categories and measures:
        category_col, measure_col = categories[0], measures[0]
        ranked = pd.DataFrame({
            "category": df[category_col].astype("string").fillna("(Missing)"),
            "value": pd.to_numeric(df[measure_col], errors="coerce"),
        }).dropna(subset=["value"])
        ranked = ranked.groupby("category", as_index=False)["value"].sum()
        ranked = ranked.sort_values("value", ascending=False).head(10)
        if not ranked.empty:
            fig, ax = plt.subplots(figsize=(8.2, 4.5))
            ax.bar(ranked["category"].astype(str), ranked["value"])
            ax.set_title(f"Top categories by total {measure_col}")
            ax.set_xlabel(category_col)
            ax.set_ylabel(f"Total {measure_col}")
            ax.tick_params(axis="x", rotation=30)
            ax.grid(axis="y", alpha=0.2)
            fig.tight_layout()
            chart_images.append(("Category performance", make_pdf_chart_image(fig)))

    return chart_images


def build_pdf_report(df: pd.DataFrame) -> bytes:
    """Create a PDF with overview, insights, data quality and numeric statistics."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=18*mm, leftMargin=18*mm,
        topMargin=18*mm, bottomMargin=18*mm,
        title="DataSense AI Analysis Report", author="DataSense AI"
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="ReportSmall", parent=styles["Normal"],
        fontSize=8, leading=11, textColor=colors.HexColor("#555555")
    ))
    story = [
        Paragraph("DataSense AI", styles["Title"]),
        Paragraph("Automated dataset analysis report", styles["ReportSmall"]),
        Paragraph(
            f"Generated: {pd.Timestamp.now().strftime('%d %B %Y, %I:%M %p')}",
            styles["Normal"]
        ),
        Spacer(1, 10),
        Paragraph("1. Dataset overview", styles["Heading2"]),
    ]

    overview = [
        ["Metric", "Value"],
        ["Rows", f"{len(df):,}"],
        ["Columns", f"{len(df.columns):,}"],
        ["Missing cells", f"{int(df.isna().sum().sum()):,}"],
        ["Duplicate rows", f"{int(df.duplicated().sum()):,}"],
    ]
    table = Table(overview, colWidths=[75*mm, 75*mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#17365D")),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("GRID", (0,0), (-1,-1), 0.4, colors.grey),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#F2F5F9")]),
        ("PADDING", (0,0), (-1,-1), 6),
    ]))
    story.append(table)

    story.append(Paragraph("2. Executive summary", styles["Heading2"]))
    executive_lines = [
        f"This dataset contains {len(df):,} records across {len(df.columns)} fields.",
        f"Data completeness is {((1 - (int(df.isna().sum().sum()) / max(1, df.size))) * 100):.1f}%.",
        f"The dataset has {int(df.duplicated().sum()):,} fully duplicated rows.",
    ]
    for line in executive_lines:
        story.append(Paragraph("• " + escape(line), styles["BodyText"]))
    executive_kpis = calculate_business_kpis(df)
    if executive_kpis:
        story.append(Spacer(1, 4))
        for label, value, explanation in executive_kpis[:4]:
            story.append(Paragraph(
                f"<b>{escape(str(label))}:</b> {escape(str(value))} — {escape(str(explanation))}",
                styles["BodyText"]
            ))

    story.append(Paragraph("3. Automatic insights", styles["Heading2"]))
    for item in make_basic_insights(df):
        safe = str(item).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        story.extend([Paragraph("• " + safe, styles["BodyText"]), Spacer(1, 3)])

    story.append(Paragraph("4. Data quality report", styles["Heading2"]))
    profile = profile_data(df)
    quality_cell = ParagraphStyle(
        "QualityCell", parent=styles["BodyText"], fontSize=7.5, leading=9
    )
    quality_header = ParagraphStyle(
        "QualityHeader", parent=quality_cell, fontName="Helvetica-Bold",
        textColor=colors.white
    )
    quality = [[
        Paragraph("Column", quality_header),
        Paragraph("Data type", quality_header),
        Paragraph("Missing", quality_header),
        Paragraph("Unique", quality_header),
    ]]
    for _, row in profile.iterrows():
        quality.append([
            Paragraph(escape(str(row["column"])), quality_cell),
            Paragraph(escape(str(row["data_type"])), quality_cell),
            Paragraph(str(row["missing_values"]), quality_cell),
            Paragraph(str(row["unique_values"]), quality_cell),
        ])
    qtable = Table(
        quality, colWidths=[55*mm, 42*mm, 25*mm, 25*mm],
        repeatRows=1, hAlign="LEFT"
    )
    qtable.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#17365D")),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("GRID", (0,0), (-1,-1), 0.35, colors.grey),
        ("FONTSIZE", (0,0), (-1,-1), 8),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#F2F5F9")]),
        ("PADDING", (0,0), (-1,-1), 5),
    ]))
    story.append(qtable)

    schema = detect_dataset_schema(df)
    story.append(Paragraph("5. Detected column roles", styles["Heading2"]))
    role_cell = ParagraphStyle(
        "RoleCell", parent=styles["BodyText"], fontSize=8, leading=10
    )
    role_header = ParagraphStyle(
        "RoleHeader", parent=role_cell, fontName="Helvetica-Bold",
        textColor=colors.white
    )
    role_rows = [[Paragraph("Role", role_header), Paragraph("Columns", role_header)]]
    for role, label in [
        ("identifiers", "Identifiers"),
        ("dates", "Date/time fields"),
        ("categories", "Categories"),
        ("measures", "Numeric measures"),
    ]:
        value = ", ".join(map(str, schema[role])) or "None detected"
        role_rows.append([
            Paragraph(escape(label), role_cell),
            Paragraph(escape(value), role_cell),
        ])
    role_table = Table(role_rows, colWidths=[45*mm, 105*mm], hAlign="LEFT")
    role_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#17365D")),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("GRID", (0,0), (-1,-1), 0.35, colors.grey),
        ("FONTSIZE", (0,0), (-1,-1), 8),
        ("PADDING", (0,0), (-1,-1), 5),
    ]))
    story.append(role_table)

    kpis = calculate_business_kpis(df)
    if kpis:
        story.append(Paragraph("6. Available business KPIs", styles["Heading2"]))

        cell_style = ParagraphStyle(
            "KpiCell", parent=styles["BodyText"], fontName="Helvetica",
            fontSize=7.5, leading=9, spaceAfter=0
        )
        header_style = ParagraphStyle(
            "KpiHeader", parent=cell_style, fontName="Helvetica-Bold",
            textColor=colors.white
        )
        kpi_rows = [[
            Paragraph("KPI", header_style),
            Paragraph("Value", header_style),
            Paragraph("Calculation / basis", header_style),
        ]]
        for label, value, explanation in kpis:
            kpi_rows.append([
                Paragraph(escape(str(label)), cell_style),
                Paragraph(escape(str(value)), cell_style),
                Paragraph(escape(str(explanation)), cell_style),
            ])
        kpi_table = Table(
            kpi_rows, colWidths=[38*mm, 30*mm, 82*mm],
            repeatRows=1, hAlign="LEFT"
        )
        kpi_table.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#17365D")),
            ("TEXTCOLOR", (0,0), (-1,0), colors.white),
            ("GRID", (0,0), (-1,-1), 0.35, colors.grey),
            ("FONTSIZE", (0,0), (-1,-1), 7.5),
            ("VALIGN", (0,0), (-1,-1), "TOP"),
            ("PADDING", (0,0), (-1,-1), 5),
        ]))
        story.append(kpi_table)

    numeric = df[schema["measures"]]
    if not numeric.empty:
        story.append(Paragraph("7. Numeric measure summary (identifiers excluded)", styles["Heading2"]))
        stats = numeric.describe().T.reset_index(names="Column")
        stats_cell = ParagraphStyle(
            "StatsCell", parent=styles["BodyText"], fontSize=7.5, leading=9
        )
        stats_header = ParagraphStyle(
            "StatsHeader", parent=stats_cell, fontName="Helvetica-Bold",
            textColor=colors.white
        )
        rows = [[
            Paragraph("Column", stats_header),
            Paragraph("Count", stats_header),
            Paragraph("Mean", stats_header),
            Paragraph("Min", stats_header),
            Paragraph("Median", stats_header),
            Paragraph("Max", stats_header),
        ]]
        for _, row in stats.iterrows():
            rows.append([
                Paragraph(escape(str(row["Column"])), stats_cell),
                Paragraph(f'{row["count"]:.0f}', stats_cell),
                Paragraph(f'{row["mean"]:.2f}', stats_cell),
                Paragraph(f'{row["min"]:.2f}', stats_cell),
                Paragraph(f'{row["50%"]:.2f}', stats_cell),
                Paragraph(f'{row["max"]:.2f}', stats_cell),
            ])
        stable = Table(
            rows, colWidths=[35*mm, 20*mm, 25*mm, 25*mm, 25*mm, 25*mm],
            repeatRows=1, hAlign="LEFT"
        )
        stable.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#17365D")),
            ("TEXTCOLOR", (0,0), (-1,0), colors.white),
            ("GRID", (0,0), (-1,-1), 0.35, colors.grey),
            ("FONTSIZE", (0,0), (-1,-1), 7.5),
            ("PADDING", (0,0), (-1,-1), 4),
        ]))
        story.append(stable)

    # Visual appendix: charts are generated from the same loaded dataset.
    pdf_charts = build_pdf_report_charts(df)
    if pdf_charts:
        story.append(PageBreak())
        story.append(Paragraph("8. Visual analytics", styles["Heading1"]))
        story.append(Paragraph(
            "The following charts are generated automatically from detected numeric, date and category fields.",
            styles["ReportSmall"]
        ))
        for chart_title, chart_buffer in pdf_charts:
            story.append(Paragraph(escape(chart_title), styles["Heading2"]))
            story.append(Image(chart_buffer, width=165*mm, height=88*mm, kind="proportional"))
            story.append(Spacer(1, 8))

    story.extend([
        Spacer(1, 12),
        Paragraph(
            "Generated locally by DataSense AI. Statistical patterns do not "
            "necessarily imply causation. This report reflects the dataset "
            "loaded when the report was generated.",
            styles["ReportSmall"]
        )
    ])
    doc.build(story)
    return buffer.getvalue()


def find_column(columns, candidates):
    """Find a column by exact or partial name match."""
    cols = list(columns)

    for candidate in candidates:
        candidate = str(candidate).lower().replace(" ", "_")
        if candidate in cols:
            return candidate

    for candidate in candidates:
        candidate = str(candidate).lower().replace(" ", "_")
        for col in cols:
            if candidate in col:
                return col
    return None


def match_column_from_question(question: str, columns):
    """Match a column mentioned by its name in a user's question."""
    q = question.lower().replace("_", " ")
    matches = []

    for col in columns:
        readable = str(col).lower().replace("_", " ")
        if readable and readable in q:
            matches.append(col)

    return max(matches, key=lambda col: len(str(col))) if matches else None


def quote_identifier(identifier: str) -> str:
    return '"' + str(identifier).replace('"', '""') + '"'


def run_duckdb_query(df: pd.DataFrame, sql: str) -> pd.DataFrame:
    connection = duckdb.connect(database=":memory:")
    try:
        connection.register("uploaded_data", df)
        return connection.execute(sql).df()
    finally:
        connection.close()


# -------------------------------------------------------------------
# GENERAL QUESTION INTERPRETATION (LOCAL; NO PAID API)
# -------------------------------------------------------------------
def answer_question(question: str, df: pd.DataFrame):
    """
    A rule-based local analytics engine.
    It dynamically uses the uploaded dataset's columns.
    It is not a generative AI model.
    """
    q = question.lower().strip()
    numeric_cols = list(df.select_dtypes(include="number").columns)
    categorical_cols = list(
        df.select_dtypes(include=["object", "category", "bool"]).columns
    )
    mentioned_col = match_column_from_question(q, df.columns)

    # Dataset overview / column questions
    if any(term in q for term in [
        "what is in this dataset", "describe dataset", "dataset summary",
        "summarize dataset", "summary of dataset", "show columns",
        "list columns", "column names", "what columns",
    ]):
        result = pd.DataFrame({
            "column": df.columns,
            "data_type": [str(df[col].dtype) for col in df.columns],
            "non_null_values": [int(df[col].notna().sum()) for col in df.columns],
            "unique_values": [int(df[col].nunique(dropna=True)) for col in df.columns],
        })
        return result, "Dataset structure and column summary.", (
            "This summary describes the columns detected in your uploaded dataset."
        )

    # Data quality
    if any(term in q for term in ["missing", "null", "empty", "data quality"]):
        result = profile_data(df)[["column", "missing_values", "unique_values"]]
        result["missing_percent"] = [
            round(float(df[col].isna().mean() * 100), 2) for col in df.columns
        ]
        return result, "Missing-value profile for all columns.", (
            "This shows missing cells and distinct values for each column."
        )

    if any(term in q for term in ["duplicate", "duplicated"]):
        result = pd.DataFrame({
            "duplicate_rows": [int(df.duplicated().sum())]
        })
        return result, "Count fully duplicated rows.", (
            "A duplicate row has the same values in every column."
        )

    # General row / column counts
    if any(term in q for term in [
        "how many rows", "number of rows", "row count",
        "how many records", "number of records", "how many entries",
    ]):
        return pd.DataFrame({"row_count": [len(df)]}), (
            "Count all rows in the uploaded dataset."
        ), f"The dataset contains {len(df):,} rows."

    if any(term in q for term in [
        "how many columns", "number of columns", "column count",
    ]):
        return pd.DataFrame({"column_count": [len(df.columns)]}), (
            "Count all columns in the uploaded dataset."
        ), f"The dataset contains {len(df.columns)} columns."

    # Frequency / category distribution
    if any(term in q for term in [
        "how many in each", "count by", "number by", "distribution",
        "frequency", "most common", "breakdown", "group by",
    ]):
        group_col = mentioned_col
        if group_col is None:
            group_col = next(
                (col for col in categorical_cols if col in q), None
            )
        if group_col is None and len(categorical_cols) == 1:
            group_col = categorical_cols[0]

        if group_col:
            result = (
                df[group_col].astype("string").fillna("(Missing)")
                .value_counts(dropna=False)
                .rename_axis(group_col)
                .reset_index(name="count")
            )
            return result, (
                f"Count records grouped by {quote_identifier(group_col)}."
            ), f"Here is the record count for each value in '{group_col}'."

    # Date-based monthly analysis
    if any(term in q for term in [
        "monthly", "by month", "per month", "month-wise", "month wise",
    ]):
        date_col = mentioned_col or find_column(
            df.columns,
            ["date", "created_at", "timestamp", "time"],
        )
        if date_col:
            dates = pd.to_datetime(df[date_col], errors="coerce")
            valid = dates.notna()
            if valid.any():
                temp = pd.DataFrame({
                    "month": dates[valid].dt.to_period("M").astype(str),
                })
                measure = next(
                    (col for col in numeric_cols if col in q), None
                )
                if measure:
                    temp[measure] = pd.to_numeric(
                        df.loc[valid, measure], errors="coerce"
                    ).values
                    result = temp.groupby("month", as_index=False)[measure].sum()
                    return result, (
                        f"Group {quote_identifier(measure)} by calendar month."
                    ), f"Monthly totals are calculated using '{measure}'."

                result = temp.groupby("month").size().reset_index(name="record_count")
                return result, (
                    f"Count records by month using {quote_identifier(date_col)}."
                ), "This shows the number of records in each month."
        return None, None, (
            "I couldn't identify a date column. Include a date or timestamp column "
            "to ask monthly questions."
        )

    # Average / mean
    if "average" in q or "mean" in q or "avg " in q:
        measure = mentioned_col if mentioned_col in numeric_cols else None
        if measure is None:
            measure = next(
                (col for col in numeric_cols if col in q), None
            )
        if measure is None and len(numeric_cols) == 1:
            measure = numeric_cols[0]

        if measure:
            value = pd.to_numeric(df[measure], errors="coerce").mean()
            result = pd.DataFrame({f"average_{measure}": [value]})
            return result, (
                f"SELECT AVG({quote_identifier(measure)}) AS average "
                "FROM uploaded_data;"
            ), f"The average of '{measure}' is {value:,.2f}."

        return None, None, (
            "I couldn't identify which numeric column to average. "
            "Mention a numeric column name in your question."
        )

    # Sum / total
    if any(term in q for term in ["total", "sum of", "sum "]):
        measure = mentioned_col if mentioned_col in numeric_cols else None
        if measure is None:
            measure = next((col for col in numeric_cols if col in q), None)
        if measure is None and len(numeric_cols) == 1:
            measure = numeric_cols[0]

        if measure:
            value = pd.to_numeric(df[measure], errors="coerce").sum()
            result = pd.DataFrame({f"total_{measure}": [value]})
            return result, (
                f"SELECT SUM({quote_identifier(measure)}) AS total "
                "FROM uploaded_data;"
            ), f"The total of '{measure}' is {value:,.2f}."

        return None, None, (
            "I couldn't identify which numeric column to total. "
            "Mention a numeric column name in your question."
        )

    # Minimum / maximum
    extremum = None
    if any(term in q for term in ["highest", "maximum", "max ", "largest", "most"]):
        extremum = "max"
    elif any(term in q for term in ["lowest", "minimum", "min ", "smallest", "least"]):
        extremum = "min"

    if extremum:
        measure = mentioned_col if mentioned_col in numeric_cols else None
        if measure is None:
            measure = next((col for col in numeric_cols if col in q), None)
        if measure is None and len(numeric_cols) == 1:
            measure = numeric_cols[0]

        if measure:
            working = df[[measure]].copy()
            working[measure] = pd.to_numeric(working[measure], errors="coerce")
            target = working[measure].max() if extremum == "max" else working[measure].min()
            result = df.loc[working[measure] == target].copy()
            return result, (
                f"Filter rows where {quote_identifier(measure)} equals "
                f"{target!r}."
            ), f"Showing the row(s) with the {extremum} '{measure}' value."

    # Top / bottom N values, including categorical frequency ranking
    top_match = re.search(r"(?:top|bottom|highest|lowest)\s+(\d+)", q)
    limit = int(top_match.group(1)) if top_match else 5
    limit = max(1, min(limit, 100))

    if any(term in q for term in ["top", "bottom", "highest", "lowest"]):
        measure = mentioned_col if mentioned_col in numeric_cols else None
        if measure is None:
            measure = next((col for col in numeric_cols if col in q), None)

        if measure:
            ascending = "bottom" in q or "lowest" in q
            result = df.sort_values(measure, ascending=ascending).head(limit)
            direction = "lowest" if ascending else "highest"
            return result, (
                f"SELECT * FROM uploaded_data ORDER BY "
                f"{quote_identifier(measure)} "
                f"{'ASC' if ascending else 'DESC'} LIMIT {limit};"
            ), f"Showing the {limit} {direction}-scoring rows by '{measure}'."

        group_col = mentioned_col
        if group_col is None:
            group_col = next(
                (col for col in categorical_cols if col in q), None
            )
        if group_col:
            counts = (
                df[group_col].astype("string").fillna("(Missing)")
                .value_counts()
                .rename_axis(group_col)
                .reset_index(name="count")
            )
            ascending = "bottom" in q or "lowest" in q
            result = counts.sort_values("count", ascending=ascending).head(limit)
            return result, (
                f"Rank values in {quote_identifier(group_col)} by frequency."
            ), f"Showing the {limit} most/least frequent values in '{group_col}'."

    # Generic value counts when a categorical column is named
    if any(term in q for term in ["count", "how many", "number of"]):
        group_col = mentioned_col
        if group_col is None and len(categorical_cols) == 1:
            group_col = categorical_cols[0]

        if group_col:
            result = (
                df[group_col].astype("string").fillna("(Missing)")
                .value_counts()
                .rename_axis(group_col)
                .reset_index(name="count")
            )
            return result, (
                f"Count records by {quote_identifier(group_col)}."
            ), f"Here is the count for each value in '{group_col}'."

    # General descriptive statistics
    if any(term in q for term in [
        "statistics", "describe", "descriptive", "numeric summary",
    ]):
        if numeric_cols:
            result = df[numeric_cols].describe().T.reset_index(names="column")
            return result, "Calculate descriptive statistics for numeric columns.", (
                "This includes count, mean, standard deviation, minimum, "
                "quartiles and maximum."
            )
        return None, None, "There are no numeric columns to summarize."

    suggestions = [
        "How many rows are in the dataset?",
        "Show the dataset summary.",
        "Show missing values in each column.",
        "What is the average [numeric column name]?",
        "Which row has the highest [numeric column name]?",
        "Show the top 5 values in [category column name].",
        "Show the count by [category column name].",
        "Show descriptive statistics.",
    ]
    return None, None, (
        "I couldn't confidently interpret that question. Try one of these: "
        + " | ".join(suggestions)
    )


# -------------------------------------------------------------------
# SIDEBAR AND DATASET
# -------------------------------------------------------------------
with st.sidebar:
    st.markdown("## 📊 DataSense AI")
    st.caption("Local data analysis workspace")
    st.divider()
    st.subheader("1. Upload your data")
    uploaded = st.file_uploader(
        "Choose a CSV or Excel file",
        type=["csv", "xlsx", "xls"],
        help="Supported formats: CSV, XLSX and XLS.",
    )
    st.divider()
    st.subheader("2. Sample dataset")
    st.caption(
        "No file yet? The included retail sales dataset loads automatically."
    )
    st.divider()
    st.markdown("**Analysis mode**")
    st.success("Local analytics · No paid API credits")
    st.caption("Your uploaded data is processed by this local application.")

if uploaded is not None:
    try:
        df = clean_column_names(load_file(uploaded))
    except Exception as exc:
        st.error(f"Could not read the file: {exc}")
        st.stop()
elif Path("data/sample_retail_sales.csv").exists():
    df = clean_column_names(pd.read_csv("data/sample_retail_sales.csv"))
    st.info(
        "Showing the included sample retail dataset. Upload your own file from the sidebar."
    )
else:
    st.warning("Upload a CSV or Excel file to begin.")
    st.stop()

if df.empty:
    st.error("The dataset has no rows.")
    st.stop()

# -------------------------------------------------------------------
# APP HEADER AND TABS
# -------------------------------------------------------------------
st.markdown(
    f"""
    <div class="ds-hero">
        <div class="ds-eyebrow">Local analytics workspace · Version 9</div>
        <div class="ds-title">📊 DataSense AI</div>
        <div class="ds-subtitle">Turn datasets into clear answers, useful insights and professional reports.</div>
        <div class="ds-status">● Dataset ready &nbsp;·&nbsp; {len(df):,} rows &nbsp;·&nbsp; {len(df.columns)} columns &nbsp;·&nbsp; No paid API credits</div>
    </div>
    """,
    unsafe_allow_html=True,
)

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "📌 Overview",
    "🧹 Data quality",
    "🤖 Ask your data",
    "📈 Explore",
    "🧠 Advanced analytics",
])

with tab1:
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Rows", f"{len(df):,}")
    col2.metric("Columns", f"{len(df.columns):,}")
    col3.metric("Missing cells", f"{int(df.isna().sum().sum()):,}")
    col4.metric("Duplicate rows", f"{int(df.duplicated().sum()):,}")

    schema = detect_dataset_schema(df)
    st.subheader("Smart column detection")
    role_cols = st.columns(4)
    role_items = [
        ("Identifiers", schema["identifiers"]),
        ("Date / time", schema["dates"]),
        ("Categories", schema["categories"]),
        ("Numeric measures", schema["measures"]),
    ]
    for container, (label, values) in zip(role_cols, role_items):
        with container:
            st.markdown(f"**{label}**")
            st.write(", ".join(map(str, values)) if values else "None detected")

    kpis = calculate_business_kpis(df)
    if kpis:
        st.subheader("Available business KPIs")
        kpi_cols = st.columns(min(len(kpis), 4))
        for index, (label, value, explanation) in enumerate(kpis):
            with kpi_cols[index % len(kpi_cols)]:
                st.metric(label, value)
                st.caption(explanation)
    else:
        st.info(
            "No standard business KPIs could be calculated from the detected "
            "columns. Add relevant numeric measures such as revenue, quantity "
            "or unit price to enable more KPI calculations."
        )

    st.subheader("Data preview")
    st.dataframe(df.head(100), width="stretch")

    st.subheader("Automatic insights")
    for insight in make_basic_insights(df):
        st.write("• " + insight)

    st.divider()
    st.subheader("Download analysis report")
    st.caption(
        "Export the executive summary, dataset overview, automatic insights, data quality profile, numeric summary and charts as a PDF."
    )
    try:
        pdf_report = build_pdf_report(df)
        st.download_button(
            "Download PDF analysis report",
            data=pdf_report,
            file_name="datasense_ai_professional_analysis_report.pdf",
            mime="application/pdf",
            type="primary",
        )
    except Exception as exc:
        st.error(f"Could not create the PDF report: {exc}")

with tab2:
    st.subheader("Data quality report")
    st.dataframe(profile_data(df), width="stretch")

    st.subheader("Cleaning options")
    clean_col1, clean_col2 = st.columns(2)

    with clean_col1:
        if st.button("Remove duplicate rows"):
            cleaned = df.drop_duplicates().copy()
            st.session_state["cleaned_data"] = cleaned
            st.success(
                f"Removed {len(df) - len(cleaned):,} duplicate rows. "
                f"Current rows: {len(cleaned):,}."
            )

    with clean_col2:
        if st.button("Fill missing numeric values with median"):
            cleaned = df.copy()
            numeric_columns = cleaned.select_dtypes(include="number").columns
            for column in numeric_columns:
                if cleaned[column].isna().any():
                    cleaned[column] = cleaned[column].fillna(
                        cleaned[column].median()
                    )
            st.session_state["cleaned_data"] = cleaned
            st.success("Missing numeric values filled with column medians.")

    if "cleaned_data" in st.session_state:
        st.download_button(
            "Download cleaned dataset",
            st.session_state["cleaned_data"].to_csv(index=False).encode("utf-8"),
            "datasense_cleaned_data.csv",
            "text/csv",
        )

    st.caption(
        "Cleaning actions create a downloadable cleaned copy; "
        "the original uploaded file is not modified."
    )

with tab3:
    st.subheader("Ask questions in plain English")
    st.info(
        "Local analytics mode: questions are interpreted using Python and "
        "Pandas. No OpenAI API key or paid API credits are required. "
        "This is a rule-based analytics engine, not a generative AI model."
    )

    with st.expander("See example questions"):
        st.markdown(
            """
            **Dataset understanding**
            - What is in this dataset?
            - Show the column names.
            - How many rows are in the dataset?

            **Numeric analysis**
            - What is the average lead_score?
            - What is the total revenue?
            - Which row has the highest marks?

            **Category analysis**
            - Show the count by category.
            - How many records are in each department?
            - Show the top 5 values in region.

            **Data quality and dates**
            - Show missing values in each column.
            - How many duplicate rows are there?
            - What are the monthly totals?
            - Show descriptive statistics.
            """
        )

    question = st.text_input(
        "Your question",
        placeholder="For example: What is the average lead_score?",
        key="question_input",
    )

    if st.button(
        "Analyse question",
        type="primary",
        disabled=not question.strip(),
    ):
        with st.spinner("Analysing your dataset locally..."):
            result, query, explanation = answer_question(question, df)

        st.subheader("Analysis")
        st.write(explanation)

        if result is not None:
            st.subheader("Answer")
            st.dataframe(result, width="stretch")
            st.session_state["last_result"] = result
            st.session_state["last_question"] = question

            if query:
                with st.expander("Show analysis details"):
                    st.code(query, language="sql" if query.lstrip().upper().startswith("SELECT") else "text")

            st.download_button(
                "Download answer as CSV",
                result.to_csv(index=False).encode("utf-8"),
                "datasense_answer.csv",
                "text/csv",
            )
        else:
            st.warning(explanation)

    if "last_question" in st.session_state:
        st.caption(f"Last analysed question: {st.session_state['last_question']}")

with tab4:
    st.subheader("Explore your data")
    all_columns = list(df.columns)

    # Detect dates by column name and by parsing values. Date and ID fields
    # should not be treated as ordinary measures or categories.
    def is_identifier_column(column):
        name = str(column).lower().strip()
        return (
            name in {"id", "uuid", "guid"}
            or name.endswith("_id")
            or name.endswith("_uuid")
            or "identifier" in name
            or name in {"order_number", "invoice_number", "customer_number"}
        )

    def detect_date_column(column):
        name = str(column).lower()
        if any(token in name for token in ["date", "time", "timestamp"]):
            return True
        if pd.api.types.is_datetime64_any_dtype(df[column]):
            return True
        if df[column].dtype == "object" or str(df[column].dtype) in {"str", "string"}:
            parsed = pd.to_datetime(df[column], errors="coerce")
            non_missing = df[column].notna().sum()
            return non_missing > 0 and parsed.notna().sum() / non_missing >= 0.8
        return False

    date_columns = [col for col in all_columns if detect_date_column(col)]
    identifier_columns = [col for col in all_columns if is_identifier_column(col)]

    numeric_columns = [
        col for col in df.select_dtypes(include="number").columns
        if col not in identifier_columns
    ]
    categorical_columns = [
        col for col in df.select_dtypes(
            include=["object", "str", "category", "bool"]
        ).columns
        if col not in date_columns and col not in identifier_columns
    ]

    # Prefer business measures over arbitrary numeric fields.
    measure_priority = [
        "revenue", "sales", "amount", "total", "profit", "cost",
        "quantity", "units", "price", "score", "value"
    ]

    def measure_rank(column):
        name = str(column).lower()
        for rank, term in enumerate(measure_priority):
            if term in name:
                return rank
        return len(measure_priority)

    preferred_numeric = sorted(numeric_columns, key=measure_rank)
    primary_measure = preferred_numeric[0] if preferred_numeric else None

    st.markdown("#### Smart chart recommendations")
    st.caption(
        "Recommendations exclude identifier columns and treat date columns "
        "as time fields. Choose a suggested chart or build your own below."
    )

    recommendations = []

    if categorical_columns and primary_measure:
        category_col = categorical_columns[0]
        recommendations.append((
            "Compare a measure across categories",
            "Bar chart",
            f"Compare '{primary_measure}' across values in '{category_col}'.",
            category_col,
            primary_measure,
            "Bar",
        ))
        recommendations.append((
            "Share by category",
            "Pie chart",
            f"Show the share of '{primary_measure}' across '{category_col}'.",
            category_col,
            primary_measure,
            "Pie",
        ))

    if len(preferred_numeric) >= 2:
        x_numeric, y_numeric = preferred_numeric[:2]
        recommendations.append((
            "Explore a numeric relationship",
            "Scatter plot",
            f"Explore the relationship between '{x_numeric}' and '{y_numeric}'.",
            x_numeric,
            y_numeric,
            "Scatter",
        ))

    if date_columns and primary_measure:
        date_col = date_columns[0]
        recommendations.append((
            "Explore change over time",
            "Line chart",
            f"Track '{primary_measure}' over time using '{date_col}'.",
            date_col,
            primary_measure,
            "Line",
        ))

    if categorical_columns:
        category_col = categorical_columns[0]
        recommendations.append((
            "See category frequency",
            "Bar chart",
            f"Count records in each '{category_col}' group.",
            category_col,
            "__count__",
            "Count",
        ))

    if recommendations:
        for title, chart_kind, reason, x_value, y_value, kind in recommendations:
            with st.container(border=True):
                st.markdown(f"**{title} · {chart_kind}**")
                st.write(reason)
                if st.button(
                    f"Generate: {title}",
                    key=f"recommend_{kind}_{x_value}_{y_value}",
                ):
                    try:
                        if kind == "Count":
                            chart_data = (
                                df[x_value].astype("string").fillna("(Missing)")
                                .value_counts()
                                .rename_axis(x_value)
                                .reset_index(name="record_count")
                            )
                            fig = px.bar(
                                chart_data, x=x_value, y="record_count",
                                title=f"Record count by {x_value}",
                            )
                        elif kind == "Pie":
                            chart_data = df.groupby(
                                x_value, dropna=False
                            )[y_value].sum().reset_index()
                            fig = px.pie(
                                chart_data, names=x_value, values=y_value,
                                title=f"{y_value} share by {x_value}",
                            )
                        elif kind == "Scatter":
                            fig = px.scatter(
                                df, x=x_value, y=y_value,
                                title=f"{y_value} vs {x_value}",
                            )
                        elif kind == "Line":
                            chart_data = df.copy()
                            chart_data[x_value] = pd.to_datetime(
                                chart_data[x_value], errors="coerce"
                            )
                            chart_data = chart_data.dropna(subset=[x_value])
                            chart_data = chart_data.groupby(
                                x_value, as_index=False
                            )[y_value].sum().sort_values(x_value)
                            fig = px.line(
                                chart_data, x=x_value, y=y_value,
                                markers=True, title=f"{y_value} over time",
                            )
                        else:
                            chart_data = df.groupby(
                                x_value, dropna=False
                            )[y_value].sum().reset_index()
                            fig = px.bar(
                                chart_data, x=x_value, y=y_value,
                                title=f"{y_value} by {x_value}",
                            )
                        st.plotly_chart(fig, width="stretch")
                    except Exception as exc:
                        st.error(f"Could not create recommended chart: {exc}")
    else:
        st.info(
            "No suitable chart combinations were detected. This dataset may "
            "need at least one category and one numeric measure, or a date "
            "column with a numeric measure."
        )

    st.divider()
    st.markdown("#### Build a custom chart")
    if all_columns:
        x_col = st.selectbox("Choose a category / X-axis", all_columns, key="custom_x")
        y_options = numeric_columns if numeric_columns else all_columns
        y_col = st.selectbox("Choose a numeric / Y-axis", y_options, key="custom_y")
        chart_type = st.selectbox(
            "Chart type", ["Bar", "Line", "Scatter", "Pie"], key="custom_chart_type"
        )

        if st.button("Generate custom chart", type="primary"):
            try:
                if x_col == y_col:
                    chart_df = (
                        df[x_col].astype("string").fillna("(Missing)")
                        .value_counts()
                        .rename_axis(x_col)
                        .reset_index(name="count")
                    )
                    figure = px.bar(
                        chart_df, x=x_col, y="count",
                        title=f"Count by {x_col}",
                    )
                elif chart_type == "Scatter":
                    figure = px.scatter(
                        df, x=x_col, y=y_col,
                        title=f"{y_col} vs {x_col}",
                    )
                else:
                    chart_df = df.groupby(
                        x_col, dropna=False
                    )[y_col].sum().reset_index()

                    if chart_type == "Line":
                        figure = px.line(
                            chart_df, x=x_col, y=y_col,
                            markers=True, title=f"{y_col} by {x_col}",
                        )
                    elif chart_type == "Pie":
                        figure = px.pie(
                            chart_df, names=x_col, values=y_col,
                            title=f"{y_col} share by {x_col}",
                        )
                    else:
                        figure = px.bar(
                            chart_df, x=x_col, y=y_col,
                            title=f"{y_col} by {x_col}",
                        )

                st.plotly_chart(figure, width="stretch")
            except Exception as exc:
                st.error(f"Could not create chart: {exc}")


with tab5:
    st.subheader("Advanced analytics")
    st.caption(
        "Explore relationships, time-based patterns, category rankings and "
        "data-driven observations. Results are calculated locally from the "
        "currently loaded dataset."
    )

    advanced_schema = detect_dataset_schema(df)
    advanced_numeric = advanced_schema["measures"]
    advanced_dates = advanced_schema["dates"]
    advanced_categories = advanced_schema["categories"]

    # 1. Correlation analysis
    st.markdown("#### 1. Correlation analysis")
    if len(advanced_numeric) >= 2:
        corr = df[advanced_numeric].apply(pd.to_numeric, errors="coerce").corr()
        st.plotly_chart(
            px.imshow(
                corr, text_auto=".2f", aspect="auto",
                color_continuous_scale="RdBu_r", zmin=-1, zmax=1,
                title="Correlation matrix of numeric measures",
            ),
            width="stretch",
        )
        pairs = []
        corr_columns = list(corr.columns)
        for i in range(len(corr_columns)):
            for j in range(i + 1, len(corr_columns)):
                coefficient = corr.iloc[i, j]
                if pd.notna(coefficient):
                    pairs.append((corr_columns[i], corr_columns[j], float(coefficient)))
        pairs.sort(key=lambda item: abs(item[2]), reverse=True)
        if pairs:
            strongest = pairs[0]
            st.info(
                f"Strongest observed relationship: **{strongest[0]}** and "
                f"**{strongest[1]}** (r = {strongest[2]:.2f}). "
                "Correlation describes association, not causation."
            )
            st.dataframe(
                pd.DataFrame(pairs, columns=["Measure 1", "Measure 2", "Correlation"]),
                width="stretch",
            )
    else:
        st.info("Correlation analysis needs at least two detected numeric measures.")

    st.divider()

    # 2. Time trend analysis
    st.markdown("#### 2. Trend analysis over time")
    if advanced_dates and advanced_numeric:
        trend_col1, trend_col2 = st.columns(2)
        with trend_col1:
            trend_date = st.selectbox("Date column", advanced_dates, key="v7_trend_date")
        with trend_col2:
            trend_measure = st.selectbox(
                "Measure to analyse", advanced_numeric, key="v7_trend_measure"
            )
        frequency_label = st.selectbox(
            "Time grouping", ["Daily", "Weekly", "Monthly", "Quarterly", "Yearly"],
            index=2, key="v7_trend_frequency"
        )
        frequency_map = {
            "Daily": "D", "Weekly": "W", "Monthly": "M",
            "Quarterly": "Q", "Yearly": "Y",
        }
        trend_data = pd.DataFrame({
            "date": pd.to_datetime(df[trend_date], errors="coerce"),
            trend_measure: pd.to_numeric(df[trend_measure], errors="coerce"),
        }).dropna(subset=["date"])
        if not trend_data.empty:
            trend_data["period"] = trend_data["date"].dt.to_period(
                frequency_map[frequency_label]
            ).dt.start_time
            trend_summary = (
                trend_data.groupby("period", as_index=False)[trend_measure]
                .sum(min_count=1).sort_values("period")
            )
            st.plotly_chart(
                px.line(
                    trend_summary, x="period", y=trend_measure, markers=True,
                    title=f"{frequency_label} {trend_measure}",
                ),
                width="stretch",
            )
            if len(trend_summary) >= 2:
                first_value = trend_summary[trend_measure].iloc[0]
                last_value = trend_summary[trend_measure].iloc[-1]
                change = last_value - first_value
                if pd.notna(first_value) and first_value != 0:
                    pct_change = change / abs(first_value) * 100
                    st.metric(
                        "Change from first to last period",
                        f"{change:,.2f}", f"{pct_change:+.1f}%"
                    )
                else:
                    st.metric("Change from first to last period", f"{change:,.2f}")
            st.dataframe(trend_summary, width="stretch")
        else:
            st.warning("No valid dates were found in the selected date column.")
    else:
        st.info("Trend analysis needs at least one date/time column and one numeric measure.")

    st.divider()

    # 3. Category performance ranking
    st.markdown("#### 3. Top-performing and lowest-performing categories")
    if advanced_categories and advanced_numeric:
        rank_col1, rank_col2 = st.columns(2)
        with rank_col1:
            rank_category = st.selectbox(
                "Category", advanced_categories, key="v7_rank_category"
            )
        with rank_col2:
            rank_measure = st.selectbox(
                "Performance measure", advanced_numeric, key="v7_rank_measure"
            )
        rank_data = df[[rank_category, rank_measure]].copy()
        rank_data[rank_category] = rank_data[rank_category].astype("string").fillna("(Missing)")
        rank_data[rank_measure] = pd.to_numeric(rank_data[rank_measure], errors="coerce")
        rank_summary = (
            rank_data.groupby(rank_category, as_index=False)[rank_measure]
            .agg(total="sum", average="mean", records="count")
            .sort_values("total", ascending=False)
        )
        rank_view = st.selectbox(
            "Rank categories by", ["Total", "Average"], key="v7_rank_metric"
        )
        sort_column = "total" if rank_view == "Total" else "average"
        ranked = rank_summary.sort_values(sort_column, ascending=False)
        top_n = st.slider(
            "Number of categories to show", min_value=3, max_value=20,
            value=min(5, max(3, len(ranked))), key="v7_rank_n"
        )
        top_data = ranked.head(top_n).copy()
        bottom_data = ranked.tail(top_n).sort_values(sort_column).copy()
        rank_left, rank_right = st.columns(2)
        with rank_left:
            st.markdown("**Top categories**")
            st.plotly_chart(
                px.bar(top_data, x=rank_category, y=sort_column,
                       title=f"Top {top_n} by {rank_view.lower()} {rank_measure}"),
                width="stretch",
            )
        with rank_right:
            st.markdown("**Lowest categories**")
            st.plotly_chart(
                px.bar(bottom_data, x=rank_category, y=sort_column,
                       title=f"Lowest {top_n} by {rank_view.lower()} {rank_measure}"),
                width="stretch",
            )
        st.dataframe(rank_summary, width="stretch")
    else:
        st.info("Category ranking needs at least one category and one numeric measure.")

    st.divider()

    # 4. Rule-based business observations
    st.markdown("#### 4. Data-driven observations")
    observations = []
    missing_total = int(df.isna().sum().sum())
    duplicate_total = int(df.duplicated().sum())
    if missing_total:
        observations.append(
            f"Review missing values: {missing_total:,} empty cells were detected. "
            "Check whether they should be filled, corrected or left blank."
        )
    else:
        observations.append("No missing cells were detected in the loaded dataset.")
    if duplicate_total:
        observations.append(
            f"Review {duplicate_total:,} fully duplicated rows before analysis. "
            "Confirm whether they are accidental duplicates."
        )
    else:
        observations.append("No fully duplicated rows were detected.")
    if advanced_numeric:
        for metric_col in advanced_numeric[:5]:
            metric_values = pd.to_numeric(df[metric_col], errors="coerce").dropna()
            if len(metric_values) >= 4:
                q1, q3 = metric_values.quantile([0.25, 0.75])
                iqr = q3 - q1
                if iqr > 0:
                    outlier_count = int(((metric_values < q1 - 1.5 * iqr) |
                                         (metric_values > q3 + 1.5 * iqr)).sum())
                    if outlier_count:
                        observations.append(
                            f"'{metric_col}' contains {outlier_count:,} potential outlier(s) "
                            "under the 1.5×IQR rule. Validate these values before removing them."
                        )
    if advanced_categories and advanced_numeric:
        category = advanced_categories[0]
        metric = advanced_numeric[0]
        temp = df[[category, metric]].copy()
        temp[category] = temp[category].astype("string").fillna("(Missing)")
        temp[metric] = pd.to_numeric(temp[metric], errors="coerce")
        grouped = temp.groupby(category)[metric].sum(min_count=1).dropna()
        if not grouped.empty:
            observations.append(
                f"For '{metric}', '{grouped.idxmax()}' has the highest total and "
                f"'{grouped.idxmin()}' has the lowest total among values in '{category}'. "
                "Investigate the drivers behind this difference."
            )
    for observation in observations:
        st.write("• " + observation)
    st.caption(
        "These are rule-based observations from the available data, not causal "
        "conclusions or advice. Validate findings with business context."
    )

st.divider()
st.caption(
    "DataSense AI v9 · Local analytics prototype · No OpenAI API credits required · "
    "Do not upload confidential or personally identifiable data."
)
