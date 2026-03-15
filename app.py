"""
app.py — Budget Bidet Streamlit dashboard.

Tabs:
  1. Overview       — metric cards, pie chart, bar chart, top merchants
  2. Transactions   — searchable/filterable transaction table
  3. By Source      — per-card expense breakdown
"""

from __future__ import annotations

import os
from datetime import date, timedelta

import pandas as pd
import plotly.express as px
import streamlit as st

from categorizer import categorize
from parsers import Transaction, parse_file

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------
st.set_page_config(page_title="Budget Bidet", page_icon="💰", layout="wide")

DEMO_DIR = os.path.join(os.path.dirname(__file__), "statements", "v1")

# ---------------------------------------------------------------------------
# Session state init
# ---------------------------------------------------------------------------
if "saved_sets" not in st.session_state:
    st.session_state.saved_sets = {}  # name → list[Transaction]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def txns_to_df(txns: list[Transaction]) -> pd.DataFrame:
    if not txns:
        return pd.DataFrame(
            columns=["date", "description", "amount", "is_income", "source", "category"]
        )
    df = pd.DataFrame([
        {
            "date": t.date,
            "description": t.description,
            "amount": t.amount,
            "is_income": t.is_income,
            "source": t.source,
            "category": t.category,
        }
        for t in txns
    ])
    df["date"] = pd.to_datetime(df["date"])
    return df


def load_uploaded_files(uploaded_files) -> list[Transaction]:
    all_txns: list[Transaction] = []
    for uf in uploaded_files:
        try:
            content = uf.read().decode("utf-8", errors="replace")
            txns = parse_file(content, uf.name)
            for t in txns:
                t.category = categorize(t.description)
            all_txns.extend(txns)
        except Exception as e:
            st.sidebar.warning(f"Could not parse **{uf.name}**: {e}")
    return all_txns


def load_demo() -> list[Transaction]:
    all_txns: list[Transaction] = []
    for fname in os.listdir(DEMO_DIR):
        fpath = os.path.join(DEMO_DIR, fname)
        if not os.path.isfile(fpath):
            continue
        if fname.startswith("."):
            continue
        try:
            with open(fpath, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
            txns = parse_file(content, fname)
            for t in txns:
                t.category = categorize(t.description)
            all_txns.extend(txns)
        except Exception as e:
            st.sidebar.warning(f"Skipped **{fname}**: {e}")
    return all_txns


def fmt_currency(val: float) -> str:
    return f"${val:,.2f}"


# ---------------------------------------------------------------------------
# Sidebar — Data source
# ---------------------------------------------------------------------------
st.sidebar.title("Budget Bidet 💰")
st.sidebar.markdown("---")

saved_set_names = list(st.session_state.saved_sets.keys())
source_options = ["Upload files", "Load demo (project files)"]
if saved_set_names:
    source_options.append("Saved set")

data_source = st.sidebar.radio("Data source", source_options, index=0)

raw_txns: list[Transaction] = []

if data_source == "Upload files":
    uploaded_files = st.sidebar.file_uploader(
        "Upload statement files",
        accept_multiple_files=True,
        type=["csv", "txt", "CSV"],
        help="Amex, Bilt, BOA, CapitalOne, Chase, Citi, Discover, or USBank exports.",
    )
    if uploaded_files:
        raw_txns = load_uploaded_files(uploaded_files)

        # Save as named set
        with st.sidebar.expander("💾 Save as named set"):
            cols = st.columns([3, 1])
            set_name_input = cols[0].text_input("Name", "v1", label_visibility="collapsed")
            if cols[1].button("Save"):
                st.session_state.saved_sets[set_name_input] = raw_txns
                st.sidebar.success(f"Saved as **{set_name_input}**")

elif data_source == "Load demo (project files)":
    raw_txns = load_demo()

elif data_source == "Saved set":
    selected_set = st.sidebar.selectbox("Choose set", saved_set_names)
    raw_txns = st.session_state.saved_sets[selected_set]
    cols = st.sidebar.columns(2)
    if cols[1].button("🗑️ Delete set", use_container_width=True):
        del st.session_state.saved_sets[selected_set]
        st.rerun()

if not raw_txns:
    st.title("Budget Bidet 💰")
    if data_source == "Saved set":
        st.info("No saved sets yet. Upload files and save them with a name.")
    else:
        st.info(
            "Upload your bank/credit card statements in the sidebar, "
            "or choose **Load demo** to preview with bundled files."
        )
    st.stop()

df_all = txns_to_df(raw_txns)

# ---------------------------------------------------------------------------
# Compute smart date defaults
# ---------------------------------------------------------------------------
min_date = df_all["date"].min().date()
max_date = df_all["date"].max().date()

per_source_min_ts = df_all.groupby("source")["date"].min()  # Timestamps
newest_oldest_source = per_source_min_ts.idxmax()
common_start = per_source_min_ts.max().date()  # newest "oldest date" across all sources
per_source_min = per_source_min_ts.dt.date  # for display only

today = date.today()

# ---------------------------------------------------------------------------
# Sidebar — Date range preset
# ---------------------------------------------------------------------------
st.sidebar.markdown("---")
st.sidebar.subheader("Filters")

preset = st.sidebar.selectbox(
    "Date range",
    [
        "Common period",
        "All time",
        "Last month",
        "Last 3 months",
        "Last 6 months",
        "Last year",
        "2025",
        "Custom",
    ],
    index=0,
    help=(
        "**Common period** starts when the most-recently-started statement begins, "
        f"so all sources have data. Currently: {newest_oldest_source} "
        f"({common_start.strftime('%b %d, %Y')})."
    ),
)

if preset == "Common period":
    start_date, end_date = common_start, max_date

elif preset == "All time":
    start_date, end_date = min_date, max_date

elif preset == "Last month":
    first_this_month = today.replace(day=1)
    end_date = first_this_month - timedelta(days=1)
    start_date = end_date.replace(day=1)

elif preset == "Last 3 months":
    start_date = (pd.Timestamp.today() - pd.DateOffset(months=3)).date()
    end_date = today

elif preset == "Last 6 months":
    start_date = (pd.Timestamp.today() - pd.DateOffset(months=6)).date()
    end_date = today

elif preset == "Last year":
    start_date = date(today.year - 1, 1, 1)
    end_date = date(today.year - 1, 12, 31)

elif preset == "2025":
    start_date, end_date = date(2025, 1, 1), date(2025, 12, 31)

else:  # Custom
    custom_range = st.sidebar.date_input(
        "Custom range",
        value=(common_start, max_date),
        min_value=min_date,
        max_value=max_date,
    )
    if isinstance(custom_range, (list, tuple)) and len(custom_range) == 2:
        start_date, end_date = custom_range
    else:
        start_date, end_date = common_start, max_date

# Show resolved dates as a caption
st.sidebar.caption(
    f"{start_date.strftime('%b %d, %Y')} → {end_date.strftime('%b %d, %Y')}"
)

# ---------------------------------------------------------------------------
# Sidebar — Category filter
# ---------------------------------------------------------------------------
all_categories = sorted(df_all["category"].unique().tolist())
selected_cats = st.sidebar.multiselect(
    "Categories",
    options=all_categories,
    default=all_categories,
)

# ---------------------------------------------------------------------------
# Apply filters
# ---------------------------------------------------------------------------
mask = (
    (df_all["date"].dt.date >= start_date)
    & (df_all["date"].dt.date <= end_date)
    & (df_all["category"].isin(selected_cats))
)
df = df_all[mask].copy()

# ---------------------------------------------------------------------------
# Derived metrics
# ---------------------------------------------------------------------------
df_income = df[df["is_income"]]
df_expense = df[~df["is_income"]]

total_income = df_income["amount"].sum()
total_expenses = df_expense["amount"].sum()
net = total_income - total_expenses
savings_rate = (net / total_income * 100) if total_income > 0 else 0.0

# ---------------------------------------------------------------------------
# Main layout
# ---------------------------------------------------------------------------
st.title("Budget Bidet 💰")

tab1, tab2, tab_income, tab3 = st.tabs(["Overview", "Transactions", "Income", "By Source"])

# ===========================================================================
# Tab 1 — Overview
# ===========================================================================
with tab1:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Income", fmt_currency(total_income))
    c2.metric("Expenses", fmt_currency(total_expenses))
    c3.metric("Net", fmt_currency(net), delta=fmt_currency(net))
    c4.metric("Savings Rate", f"{savings_rate:.1f}%")

    st.markdown("---")

    col_pie, col_bar = st.columns(2)

    with col_pie:
        st.subheader("Expenses by Category")
        cat_totals = (
            df_expense.groupby("category")["amount"]
            .sum()
            .reset_index()
            .sort_values("amount", ascending=False)
        )
        if not cat_totals.empty:
            fig_pie = px.pie(
                cat_totals,
                names="category",
                values="amount",
                hole=0.35,
                color_discrete_sequence=px.colors.qualitative.Set3,
            )
            fig_pie.update_traces(textposition="inside", textinfo="percent+label")
            fig_pie.update_layout(showlegend=False, margin=dict(t=10, b=10, l=10, r=10))
            st.plotly_chart(fig_pie, use_container_width=True)
        else:
            st.info("No expense data in selected range.")

    with col_bar:
        st.subheader("Income vs Expenses by Month")
        df_monthly = df.copy()
        df_monthly["month"] = df_monthly["date"].dt.to_period("M").astype(str)

        monthly = pd.concat([
            df_monthly[df_monthly["is_income"]]
            .groupby("month")["amount"].sum()
            .reset_index()
            .assign(type="Income"),
            df_monthly[~df_monthly["is_income"]]
            .groupby("month")["amount"].sum()
            .reset_index()
            .assign(type="Expenses"),
        ], ignore_index=True)

        if not monthly.empty:
            fig_bar = px.bar(
                monthly,
                x="month",
                y="amount",
                color="type",
                barmode="group",
                color_discrete_map={"Income": "#2ecc71", "Expenses": "#e74c3c"},
                labels={"amount": "Amount ($)", "month": "Month", "type": ""},
            )
            fig_bar.update_layout(margin=dict(t=10, b=10, l=10, r=10))
            st.plotly_chart(fig_bar, use_container_width=True)
        else:
            st.info("No data in selected range.")

    st.markdown("---")

    st.subheader("Top 10 Merchants by Spend")
    top_merchants = (
        df_expense.groupby("description")["amount"]
        .sum()
        .reset_index()
        .sort_values("amount", ascending=False)
        .head(10)
        .rename(columns={"description": "Merchant", "amount": "Total"})
    )
    st.dataframe(
        top_merchants,
        column_config={
            "Total": st.column_config.NumberColumn("Total ($)", format="$%.2f"),
        },
        use_container_width=True,
        hide_index=True,
    )


# ===========================================================================
# Tab 2 — Transactions
# ===========================================================================
with tab2:
    st.subheader("All Transactions")

    col_search, col_cat_filter, col_type = st.columns([3, 2, 1])
    with col_search:
        search_query = st.text_input("Search description", placeholder="e.g. Uber, Amazon…")
    with col_cat_filter:
        cat_filter = st.multiselect(
            "Filter by category",
            options=all_categories,
            default=[],
            placeholder="All categories",
        )
    with col_type:
        tx_type = st.selectbox("Type", ["All", "Expenses", "Income"])

    df_txn = df.copy()
    if search_query:
        df_txn = df_txn[df_txn["description"].str.contains(search_query, case=False, na=False)]
    if cat_filter:
        df_txn = df_txn[df_txn["category"].isin(cat_filter)]
    if tx_type == "Expenses":
        df_txn = df_txn[~df_txn["is_income"]]
    elif tx_type == "Income":
        df_txn = df_txn[df_txn["is_income"]]

    display_df = (
        df_txn[["date", "description", "amount", "category", "source", "is_income"]]
        .sort_values("date", ascending=False)
        .rename(columns={
            "date": "Date",
            "description": "Description",
            "amount": "Amount",
            "category": "Category",
            "source": "Source",
            "is_income": "Income?",
        })
        .reset_index(drop=True)
    )
    display_df["Date"] = display_df["Date"].dt.strftime("%Y-%m-%d")

    st.dataframe(
        display_df,
        column_config={
            "Amount": st.column_config.NumberColumn("Amount ($)", format="$%.2f"),
        },
        use_container_width=True,
        hide_index=True,
    )
    st.caption(f"{len(display_df):,} transactions shown")


# ===========================================================================
# Tab — Income
# ===========================================================================
with tab_income:
    st.subheader("Income")

    col_inc_search, col_inc_source = st.columns([3, 1])
    with col_inc_search:
        inc_search = st.text_input("Search income", placeholder="e.g. Vanguard, Venmo…")
    with col_inc_source:
        inc_sources = sorted(df_income["source"].unique().tolist()) if not df_income.empty else []
        inc_source_filter = st.multiselect(
            "Filter by source",
            options=inc_sources,
            default=[],
            placeholder="All sources",
        )

    df_inc = df_income.copy()
    if inc_search:
        df_inc = df_inc[df_inc["description"].str.contains(inc_search, case=False, na=False)]
    if inc_source_filter:
        df_inc = df_inc[df_inc["source"].isin(inc_source_filter)]

    # Summary metrics
    c1, c2, c3 = st.columns(3)
    c1.metric("Total Income", fmt_currency(df_inc["amount"].sum()))
    c2.metric("# Transactions", f"{len(df_inc):,}")
    c3.metric("Avg per Transaction", fmt_currency(df_inc["amount"].mean()) if not df_inc.empty else "$0.00")

    st.markdown("---")

    # Income by source breakdown
    if not df_inc.empty:
        inc_by_source = (
            df_inc.groupby("source")["amount"]
            .agg(["sum", "count"])
            .reset_index()
            .rename(columns={"source": "Source", "sum": "Total", "count": "# Transactions"})
            .sort_values("Total", ascending=False)
        )
        st.dataframe(
            inc_by_source,
            column_config={
                "Total": st.column_config.NumberColumn("Total ($)", format="$%.2f"),
            },
            use_container_width=True,
            hide_index=True,
        )

        st.markdown("---")

    # Transaction table
    display_inc = (
        df_inc[["date", "description", "amount", "category", "source"]]
        .sort_values("date", ascending=False)
        .rename(columns={
            "date": "Date",
            "description": "Description",
            "amount": "Amount",
            "category": "Category",
            "source": "Source",
        })
        .reset_index(drop=True)
    )
    display_inc["Date"] = display_inc["Date"].dt.strftime("%Y-%m-%d")

    st.dataframe(
        display_inc,
        column_config={
            "Amount": st.column_config.NumberColumn("Amount ($)", format="$%.2f"),
        },
        use_container_width=True,
        hide_index=True,
    )
    st.caption(f"{len(display_inc):,} income transactions shown")


# ===========================================================================
# Tab 3 — By Source
# ===========================================================================
with tab3:
    st.subheader("Expenses by Source")

    sources = sorted(df_expense["source"].unique().tolist())

    if not sources:
        st.info("No expense data available.")
    else:
        source_summary = (
            df_expense.groupby("source")["amount"]
            .agg(["sum", "count"])
            .reset_index()
            .rename(columns={"source": "Source", "sum": "Total", "count": "# Transactions"})
            .sort_values("Total", ascending=False)
        )
        st.dataframe(
            source_summary,
            column_config={
                "Total": st.column_config.NumberColumn("Total ($)", format="$%.2f"),
            },
            use_container_width=True,
            hide_index=True,
        )

        st.markdown("---")

        selected_source = st.selectbox("Drill into source", sources)
        df_src = df_expense[df_expense["source"] == selected_source]

        col_a, col_b = st.columns(2)

        with col_a:
            src_cat = (
                df_src.groupby("category")["amount"]
                .sum()
                .reset_index()
                .sort_values("amount", ascending=False)
            )
            fig_src = px.pie(
                src_cat,
                names="category",
                values="amount",
                title=f"{selected_source} — Category Breakdown",
                hole=0.3,
                color_discrete_sequence=px.colors.qualitative.Pastel,
            )
            fig_src.update_traces(textposition="inside", textinfo="percent+label")
            fig_src.update_layout(showlegend=False)
            st.plotly_chart(fig_src, use_container_width=True)

        with col_b:
            top_src = (
                df_src.groupby("description")["amount"]
                .sum()
                .reset_index()
                .sort_values("amount", ascending=False)
                .head(10)
                .rename(columns={"description": "Merchant", "amount": "Total"})
            )
            st.subheader(f"Top 10 — {selected_source}")
            st.dataframe(
                top_src,
                column_config={
                    "Total": st.column_config.NumberColumn("Total ($)", format="$%.2f"),
                },
                use_container_width=True,
                hide_index=True,
            )
