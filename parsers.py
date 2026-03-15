"""
parsers.py — Transaction dataclass, format auto-detection, and 6 statement parsers.

Double-counting strategy:
- BOA bank: include income + direct expenses; exclude credit card payment lines.
- Credit cards: include all charges; exclude payment/credit entries.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from datetime import datetime
from typing import List

import pandas as pd


@dataclass
class Transaction:
    date: datetime
    description: str
    amount: float          # always positive; sign conveyed by is_income
    is_income: bool
    source: str            # "Amex", "Bilt", "BOA", "Chase", "Citi", "Discover"
    category: str = "Other"


# ---------------------------------------------------------------------------
# BOA exclusion keywords
# ---------------------------------------------------------------------------
# Credit card payments (captured from the card statement instead)
BOA_CC_KEYWORDS = [
    "AMERICAN EXPRESS",
    "CHASE CREDIT CRD",
    "CITI CARD ONLINE",
    "DISCOVER DES:E-PAYMENT",
    # Bilt rent flows are kept — they're categorized as Housing/Rent:
    #   WELLS FARGO CARD DES:BILTCRDCRD / BPPYMT = Bilt CC payment (rent)
    #   BILT CARD DES:PMT / HOUSING / COLUMN*BILT = direct rent debit
]

# Inter-account transfers (savings, investment) — not expenses, not income
BOA_TRANSFER_KEYWORDS = [
    "ONLINE BANKING TRANSFER",   # transfers to own savings accounts
    "WEALTHFRONT",               # Wealthfront investment account transfers
]


def _is_boa_excluded(description: str) -> bool:
    desc_upper = description.upper()
    return (
        any(kw.upper() in desc_upper for kw in BOA_CC_KEYWORDS)
        or any(kw.upper() in desc_upper for kw in BOA_TRANSFER_KEYWORDS)
    )


# ---------------------------------------------------------------------------
# US Bank exclusion keywords
# ---------------------------------------------------------------------------
# Credit card payments (captured from the card statement instead)
USBANK_CC_KEYWORDS = [
    "WEB AUTHORIZED PMT AMEX",
    "WEB AUTHORIZED PMT CAPITAL ONE",
    "WEB AUTHORIZED PMT DISCOVER",
    "WEB AUTHORIZED PMT CHASE",
]

# Inter-account transfers (savings, money market) — not expenses, not income
USBANK_TRANSFER_KEYWORDS = [
    "MOBILE BANKING TRANSFER",
]


def _is_usbank_excluded(description: str) -> bool:
    desc_upper = description.upper()
    return (
        any(kw.upper() in desc_upper for kw in USBANK_CC_KEYWORDS)
        or any(kw.upper() in desc_upper for kw in USBANK_TRANSFER_KEYWORDS)
    )


# ---------------------------------------------------------------------------
# Format detection
# ---------------------------------------------------------------------------

def detect_source(content: str) -> str:
    """Return the statement source name based on header inspection."""
    first_line = content.strip().splitlines()[0] if content.strip() else ""
    header = first_line.strip().lower()

    if header.startswith("date,description") and header.endswith(",amount"):
        return "Amex"
    if header.startswith("transaction date,posted date,description,amount"):
        return "Bilt"
    if "trans. date,post date,description,amount,category" in header:
        return "Discover"
    if "status,date,description,debit,credit" in header:
        return "Citi"
    # Chase has many columns; key distinguisher is "type" and "memo" at the end
    if "type,amount,memo" in header or ("category,type,amount" in header):
        return "Chase"
    # Capital One: Transaction Date,Posted Date,Card No.,Description,Category,Debit,Credit
    if "card no." in header and "debit" in header and "credit" in header:
        return "CapitalOne"
    # US Bank CSV: "Date","Transaction","Name","Memo","Amount"
    if header.replace('"', '') in (
        "date,transaction,name,memo,amount",
    ):
        return "USBank"
    # BOA is fixed-width text, not CSV
    return "BOA"


# ---------------------------------------------------------------------------
# Parsers
# ---------------------------------------------------------------------------

def parse_amex(content: str) -> List[Transaction]:
    """Amex CSV: Date,Description,Amount — positive = expense."""
    df = pd.read_csv(io.StringIO(content))
    df.columns = [c.strip() for c in df.columns]
    transactions = []
    for _, row in df.iterrows():
        amount = float(str(row["Amount"]).replace(",", ""))
        # Negative amounts are credits/refunds → skip
        if amount <= 0:
            continue
        date = pd.to_datetime(row["Date"]).to_pydatetime()
        transactions.append(Transaction(
            date=date,
            description=str(row["Description"]).strip(),
            amount=amount,
            is_income=False,
            source="Amex",
        ))
    return transactions


def parse_bilt(content: str) -> List[Transaction]:
    """Bilt CSV: Transaction Date,Posted Date,Description,Amount — positive = expense."""
    df = pd.read_csv(io.StringIO(content))
    df.columns = [c.strip() for c in df.columns]
    transactions = []
    for _, row in df.iterrows():
        amount = float(str(row["Amount"]).replace(",", ""))
        desc = str(row["Description"]).strip()
        # Exclude: negative amounts, Balance Transfer, Bilt Rewards
        if amount <= 0:
            continue
        desc_lower = desc.lower()
        # Rent is always captured from BOA, so exclude both Bilt rent entries:
        #   "bilt rewards"      = housing charge mirror (nets to zero with Payment - Bilt Housing)
        #   "balance transfer"  = rent charge for the billing cycle (captured from BOA instead)
        if "bilt rewards" in desc_lower or "balance transfer" in desc_lower:
            continue
        date = pd.to_datetime(row["Transaction Date"]).to_pydatetime()
        transactions.append(Transaction(
            date=date,
            description=desc,
            amount=amount,
            is_income=False,
            source="Bilt",
        ))
    return transactions


def parse_boa(content: str) -> List[Transaction]:
    """BOA fixed-width text file."""
    # Pattern: date  description  amount  balance
    pattern = re.compile(
        r'^(\d{2}/\d{2}/\d{4})\s{2,}(.*?)\s{2,}(-?[\d,]+\.\d{2})\s{2,}(-?[\d,]+\.\d{2})\s*$'
    )
    transactions = []
    for line in content.splitlines():
        m = pattern.match(line)
        if not m:
            continue
        date_str, desc, amt_str, _balance = m.groups()
        desc = desc.strip()
        amount = float(amt_str.replace(",", ""))

        if _is_boa_excluded(desc):
            continue

        date = datetime.strptime(date_str, "%m/%d/%Y")
        is_income = amount > 0
        transactions.append(Transaction(
            date=date,
            description=desc,
            amount=abs(amount),
            is_income=is_income,
            source="BOA",
        ))
    return transactions


def parse_chase(content: str) -> List[Transaction]:
    """Chase CSV: Transaction Date,Post Date,Description,Category,Type,Amount,Memo
    Type=='Payment' → exclude. Negative amounts = expenses."""
    df = pd.read_csv(io.StringIO(content))
    df.columns = [c.strip() for c in df.columns]
    transactions = []
    for _, row in df.iterrows():
        tx_type = str(row.get("Type", "")).strip()
        if tx_type.lower() == "payment":
            continue
        amount = float(str(row["Amount"]).replace(",", ""))
        if amount >= 0:
            # Positive on Chase = credit/refund → skip
            continue
        date = pd.to_datetime(row["Transaction Date"]).to_pydatetime()
        transactions.append(Transaction(
            date=date,
            description=str(row["Description"]).strip(),
            amount=abs(amount),
            is_income=False,
            source="Chase",
        ))
    return transactions


def parse_citi(content: str) -> List[Transaction]:
    """Citi CSV: Status,Date,Description,Debit,Credit
    Rows with only Credit filled = payment → exclude."""
    df = pd.read_csv(io.StringIO(content))
    df.columns = [c.strip() for c in df.columns]
    transactions = []
    for _, row in df.iterrows():
        debit_raw = str(row.get("Debit", "")).strip()
        credit_raw = str(row.get("Credit", "")).strip()

        # Payment row: Debit is empty/NaN, Credit has value
        debit_missing = debit_raw in ("", "nan", "NaN")
        credit_present = credit_raw not in ("", "nan", "NaN")
        if debit_missing and credit_present:
            continue

        if debit_missing:
            continue  # no charge info

        amount = float(debit_raw.replace(",", ""))
        if amount <= 0:
            continue

        date = pd.to_datetime(row["Date"]).to_pydatetime()
        transactions.append(Transaction(
            date=date,
            description=str(row["Description"]).strip(),
            amount=amount,
            is_income=False,
            source="Citi",
        ))
    return transactions


def parse_discover(content: str) -> List[Transaction]:
    """Discover CSV: Trans. Date,Post Date,Description,Amount,Category
    Negative amounts = payments/credits → exclude."""
    df = pd.read_csv(io.StringIO(content))
    df.columns = [c.strip() for c in df.columns]
    transactions = []
    for _, row in df.iterrows():
        amount = float(str(row["Amount"]).replace(",", ""))
        if amount <= 0:
            continue
        desc = str(row["Description"]).strip()
        date = pd.to_datetime(row["Trans. Date"]).to_pydatetime()
        transactions.append(Transaction(
            date=date,
            description=desc,
            amount=amount,
            is_income=False,
            source="Discover",
        ))
    return transactions


def parse_usbank(content: str) -> List[Transaction]:
    """US Bank CSV: "Date","Transaction","Name","Memo","Amount"
    Negative amounts = debits (expenses). Positive = credits (income).
    Excludes CC payments and inter-account transfers."""
    df = pd.read_csv(io.StringIO(content))
    df.columns = [c.strip() for c in df.columns]
    transactions = []
    for _, row in df.iterrows():
        desc = str(row["Name"]).strip()

        if _is_usbank_excluded(desc):
            continue

        amount = float(str(row["Amount"]).replace(",", ""))
        date = pd.to_datetime(row["Date"]).to_pydatetime()
        is_income = amount > 0
        transactions.append(Transaction(
            date=date,
            description=desc,
            amount=abs(amount),
            is_income=is_income,
            source="USBank",
        ))
    return transactions


def parse_capitalone(content: str) -> List[Transaction]:
    """Capital One CSV: Transaction Date,Posted Date,Card No.,Description,Category,Debit,Credit
    Debit column = charges (expenses). Credit column = payments/refunds (exclude)."""
    df = pd.read_csv(io.StringIO(content))
    df.columns = [c.strip() for c in df.columns]
    transactions = []
    for _, row in df.iterrows():
        debit_raw = str(row.get("Debit", "")).strip()
        credit_raw = str(row.get("Credit", "")).strip()

        # Payment/credit row — skip
        debit_missing = debit_raw in ("", "nan", "NaN")
        credit_present = credit_raw not in ("", "nan", "NaN")
        if debit_missing and credit_present:
            continue

        if debit_missing:
            continue

        amount = float(debit_raw.replace(",", ""))
        if amount <= 0:
            continue

        date = pd.to_datetime(row["Transaction Date"]).to_pydatetime()
        transactions.append(Transaction(
            date=date,
            description=str(row["Description"]).strip(),
            amount=amount,
            is_income=False,
            source="CapitalOne",
        ))
    return transactions


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

PARSERS = {
    "Amex": parse_amex,
    "Bilt": parse_bilt,
    "BOA": parse_boa,
    "Chase": parse_chase,
    "Citi": parse_citi,
    "Discover": parse_discover,
    "USBank": parse_usbank,
    "CapitalOne": parse_capitalone,
}


def parse_file(content: str, filename: str = "") -> List[Transaction]:
    """Auto-detect source and parse."""
    source = detect_source(content)
    parser = PARSERS[source]
    return parser(content)


def load_statements_dir(directory: str) -> List[Transaction]:
    """Load all statement files from a directory (demo mode)."""
    import os
    all_txns: List[Transaction] = []
    for fname in os.listdir(directory):
        fpath = os.path.join(directory, fname)
        if not os.path.isfile(fpath):
            continue
        try:
            with open(fpath, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
            txns = parse_file(content, fname)
            all_txns.extend(txns)
        except Exception as e:
            print(f"Warning: could not parse {fname}: {e}")
    return all_txns
