#!/usr/bin/env python3
"""
Synthetic dataset generator for the BSP DSP design-sprint prototypes (W1-W8, C1, M1).

Reads the data model in refs/dsp_data_model.json (built from refs/spec.py by
refs/build.py) and writes one consistent synthetic dataset:

  <out>/csv/<Entity>.csv          one file per entity, columns in data-model order
  <out>/dsp_synthetic_data.json   every table in one bundle, native JSON types

Synthetic data only: fictional institutions prefixed "Sample", invented values,
headlines and text. No real BSFI data (Readiness Pack section 8).

The scenario seeds S1-S8 from the data model are hard-wired. Everything else
comes from a seeded random generator, so a given --seed always gives the same
files. Every row is checked against the data model (required fields, types,
enums, foreign keys, id prefixes, nothing dated after "now") before writing.

Placeholder rules this script had to choose (each is a gap to confirm with BSP):
  * An indicator applies to a bank when the bank's proportionality tier is at
    or above the indicator's min_proportionality_tier.
  * Threshold status: higher_is_worse breaches at >= breach and is on watch at
    >= watch; lower_is_worse is the mirror; two_sided uses the upper band only.
  * Rule of the day: the most specific approved rule in force on the compute
    date (institution > peer group > type > sub sector > all).
  * Net risk = 4x4 matrix of inherent risk x quality of risk management.
    Activity net = worst in-scope cell. Overall net = materiality-weighted mean
    of activity nets. Institutional support = mean of the four components.
    Means round to the nearest rating, ties toward the better rating.
    Composite = 4x4 matrix of overall net risk x institutional support.
  * CAPITAL_HEADROOM = CET1 - 8.5% (6% minimum + 2.5% conservation buffer).
  * LATE_SUBMISSION_DAYS comes from the monthly report's own submission dates.
  * Report sets: FRP quarterly (due +30 days), MPR monthly (due +15 days),
    WDR weekly deposits for full-tier banks (due the following Monday).

Usage:
  python3 synthetic/generate.py
  python3 synthetic/generate.py --seed 7 --out /tmp/dsp
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_MODEL = HERE.parent / "refs" / "dsp_data_model.json"
DEFAULT_OUT = HERE / "output"

rng = random.Random()


# =============================================================== helpers
def d2s(d):
    return d.isoformat() if d else None


def dt2s(t):
    return t.strftime("%Y-%m-%dT%H:%M") if t else None


def at(d, h=9, m=0):
    return datetime(d.year, d.month, d.day, h, m)


def month_end(y, m):
    return date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def rand_dt(a, b):
    if b <= a:
        return a.replace(second=0, microsecond=0)
    t = a + timedelta(seconds=rng.uniform(0, (b - a).total_seconds()))
    return t.replace(second=0, microsecond=0)


def rand_date(a, b):
    return a + timedelta(days=rng.randint(0, max(0, (b - a).days)))


def quarter_of(d):
    return f"{d.year}Q{(d.month - 1) // 3 + 1}"


def period_label(freq, d):
    if freq == "quarterly":
        return quarter_of(d)
    if freq == "semiannual":
        return f"{d.year}H{1 if d.month <= 6 else 2}"
    if freq == "monthly":
        return f"{d.year}M{d.month:02d}"
    if freq == "weekly":
        y, w, _ = d.isocalendar()
        return f"{y}W{w:02d}"
    return d.isoformat()


def round_tie_better(x):
    """Scores run 1 (best) upward; a .5 tie goes to the better (lower) score."""
    return math.ceil(x - 0.5)


def fmt_value(v, unit):
    if unit == "%":
        return f"{v * 100:.1f}%"
    if unit == "pp":
        return f"{v * 100:.1f} pp"
    if unit == "days":
        return f"{int(v)} days"
    if unit == "count":
        return f"{int(v)}"
    return f"{v:g}"


def pick(seq):
    return seq[rng.randrange(len(seq))]


# =============================================================== reference data
ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX"]

USERS = [
    # id, display name, role, department code, line reviewer, can approve overrides
    ("USR-LSANTOS", "Lara Santos", "account_officer", "FSD5", "USR-TVILLANUEVA", False),
    ("USR-RGARCIA", "Ramon Garcia", "account_officer", "FSD2", "USR-ALIM", False),
    ("USR-JBAUTISTA", "Joy Bautista", "account_officer", "FSD8", "USR-EFLORES", False),
    ("USR-MDELACRUZ", "Miguel Dela Cruz", "examiner", "FSD5", "USR-IMENDOZA", False),
    ("USR-NLOPEZ", "Nina Lopez", "examiner", "FSD2", "USR-ALIM", False),
    ("USR-KTAN", "Karl Tan", "examiner", "FSD8", "USR-EFLORES", False),
    ("USR-IMENDOZA", "Isabel Mendoza", "examiner_in_charge", "FSD5", "USR-TVILLANUEVA", False),
    ("USR-TVILLANUEVA", "Teresa Villanueva", "division_chief", "FSD5", "USR-DIRECTOR5", True),
    ("USR-ALIM", "Andres Lim", "division_chief", "FSD2", "USR-DIRECTOR5", True),
    ("USR-EFLORES", "Elena Flores", "division_chief", "FSD8", "USR-DIRECTOR5", True),
    ("USR-DIRECTOR5", "Carmen Aquino", "director", "FSD5", "USR-MSALVADOR", True),
    ("USR-PREYES", "Paolo Reyes", "dsa_analyst", "DSA", None, False),
    ("USR-GCRUZ", "Grace Cruz", "dsa_analyst", "DSA", "USR-PREYES", False),
    ("USR-RNAVARRO", "Rosa Navarro", "risk_specialist", "FSSO", None, False),
    ("USR-BOCAMPO", "Benjamin Ocampo", "risk_specialist", "FSSO", None, False),
    ("USR-DSORIANO", "Diana Soriano", "risk_specialist", "FSSO", None, False),
    ("USR-FPASCUAL", "Felipe Pascual", "risk_specialist", "FSSO", None, False),
    ("USR-VRAMOS", "Victor Ramos", "enforcement_officer", "FSSO", None, False),
    ("USR-MSALVADOR", "Monica Salvador", "senior_executive", "FSSO", None, False),
    ("USR-KDIZON", "Kevin Dizon", "platform_champion", "FSD5", "USR-TVILLANUEVA", False),
    ("USR-NCASTRO", "Nora Castro", "config_admin", "FSSO", None, False),
    ("USR-SAFRTWG", "SAFr TWG (approver account)", "senior_executive", "FSSO", None, False),
]
PERSONA = {"account_officer": "Persona 01", "examiner": "Persona 02", "examiner_in_charge": "Persona 03",
           "division_chief": "Persona 04", "director": "Persona 05", "dsa_analyst": "Persona 06",
           "risk_specialist": "Persona 07", "enforcement_officer": "Persona 08", "senior_executive": "Persona 09"}
SME_BY_AREA = {"credit": "USR-RNAVARRO", "liquidity": "USR-BOCAMPO", "capital": "USR-DSORIANO",
               "earnings": "USR-FPASCUAL", "compliance": "USR-VRAMOS"}
DEPT_BY_SS = {"I": "DEP-FSD2", "II": "DEP-FSD5", "III": "DEP-FSD8"}
AO_BY_DEPT = {"DEP-FSD2": "USR-RGARCIA", "DEP-FSD5": "USR-LSANTOS", "DEP-FSD8": "USR-JBAUTISTA"}
CHIEF_BY_DEPT = {"DEP-FSD2": "USR-ALIM", "DEP-FSD5": "USR-TVILLANUEVA", "DEP-FSD8": "USR-EFLORES"}
EXAMINERS_BY_DEPT = {"DEP-FSD2": ["USR-NLOPEZ"], "DEP-FSD5": ["USR-MDELACRUZ", "USR-IMENDOZA"], "DEP-FSD8": ["USR-KTAN"]}
DIRECTOR = "USR-DIRECTOR5"

SS_BY_TYPE = {"universal_commercial_bank": "I", "digital_bank": "I", "thrift_bank": "II",
              "rural_bank": "III", "cooperative_bank": "III"}
PEER_BY_TYPE = {"universal_commercial_bank": "PGR-UKB", "thrift_bank": "PGR-THRIFT", "rural_bank": "PGR-RURAL",
                "cooperative_bank": "PGR-COOP", "digital_bank": "PGR-DIGITAL"}
PEER_GROUPS = [
    ("PGR-UKB", "Universal and commercial banks", "All universal and commercial banks, Sub Sector I"),
    ("PGR-THRIFT", "Thrift banks", "All thrift banks, Sub Sector II"),
    ("PGR-RURAL", "Rural banks", "All rural banks, Sub Sector III"),
    ("PGR-COOP", "Cooperative banks", "All cooperative banks, Sub Sector III"),
    ("PGR-DIGITAL", "Digital banks", "All digital banks, Sub Sector I"),
]
GROUPS = [
    ("GRP-ORIENT", "Sample Orient Financial Group", 1, True),
    ("GRP-HARBOR", "Sample Harbor Financial Group", 3, False),
    ("GRP-PACIFIC", "Sample Pacific Banking Group", 11, False),
]
INSTITUTIONS = [
    # num, name, short, type, size band, tier, channel, group, assets PHP bn, risk profile (0 sound .. 1 weak)
    (1, "Sample Orient Bank", "SOB", "universal_commercial_bank", "large", "full", "api", "GRP-ORIENT", 1850.0, 0.0),
    (2, "Sample Commercial Bank", "SCB", "universal_commercial_bank", "large", "full", "api", None, 920.0, 0.25),
    (3, "Sample Harbor Bank", "SHB", "universal_commercial_bank", "large", "full", "api", "GRP-HARBOR", 640.0, 0.2),
    (4, "Sample Highland Cooperative Bank", "SHCB", "cooperative_bank", "micro", "light", "manual_upload", None, 4.2, 0.35),
    (5, "Sample Harbor Digital Bank", "SHDB", "digital_bank", "medium", "standard", "api", "GRP-HARBOR", 38.0, 0.3),
    (6, "Sample Orient Digital Bank", "SODB", "digital_bank", "small", "standard", "api", "GRP-ORIENT", 21.5, 0.25),
    (7, "Sample Thrift Bank — Review Fixture", "STB", "thrift_bank", "small", "standard", "xml_upload", None, 18.4, 0.35),
    (8, "Sample Thrift Bank", "STB", "thrift_bank", "medium", "standard", "xml_upload", None, 64.0, 0.3),
    (9, "Sample Savings Bank", "SSB", "thrift_bank", "medium", "standard", "xml_upload", None, 52.3, 0.3),
    (10, "Sample Orient Savings Bank", "SOSB", "thrift_bank", "medium", "standard", "api", "GRP-ORIENT", 96.0, 0.15),
    (11, "Sample Pacific Thrift Bank", "SPTB", "thrift_bank", "small", "standard", "xml_upload", "GRP-PACIFIC", 27.8, 0.55),
    (12, "Sample Valley Rural Bank", "SVRB", "rural_bank", "small", "standard", "xml_upload", None, 9.6, 0.3),
    (13, "Sample Coastal Rural Bank", "SCRB", "rural_bank", "small", "standard", "xml_upload", None, 7.1, 0.4),
    (14, "Sample Pacific Rural Bank", "SPRB", "rural_bank", "micro", "light", "manual_upload", "GRP-PACIFIC", 3.3, 0.35),
    (15, "Sample Cooperative Bank", "SCOB", "cooperative_bank", "small", "standard", "xml_upload", None, 6.8, 0.4),
    (16, "Sample Mountain Rural Bank", "SMRB", "rural_bank", "micro", "light", "manual_upload", None, 2.4, 0.3),
    (17, "Sample Lakeside Rural Bank", "SLRB", "rural_bank", "micro", "light", "email", None, 1.9, 0.35),
    (18, "Sample Riverside Rural Bank", "SRRB", "rural_bank", "micro", "light", "manual_upload", None, 2.9, 0.45),
    (19, "Sample Barrio Rural Bank", "SBRB", "rural_bank", "micro", "light", "email", None, 0.8, 0.3),
    (20, "Sample Farmers Cooperative Bank", "SFCB", "cooperative_bank", "micro", "light", "manual_upload", None, 1.6, 0.35),
]
TIER_RANK = {"light": 0, "standard": 1, "full": 2}

DEFS = {
    "NPL_RATIO": ("Non-performing loans divided by gross loans", "npl_amount / gross_loans"),
    "LLR_NPL": ("Allowance for credit losses on loans divided by non-performing loans", "loan_loss_reserve / npl_amount"),
    "STAGE2_SHARE": ("Gross loans classified in stage 2 divided by gross loans", "stage2_loans / gross_loans"),
    "STAGE2_MIGRATION": ("Loans that moved from stage 1 into stage 2 during the quarter, as a share of opening gross loans", "stage1_to_stage2_flow / gross_loans_opening"),
    "EARLY_ARREARS": ("Loans 30 to 89 days past due divided by gross loans", "dpd_30_89 / gross_loans"),
    "LOAN_GROWTH_YOY": ("Change in gross loans against the same period a year earlier", "gross_loans / gross_loans_lag4q - 1"),
    "TOP20_BORROWERS": ("Exposure to the 20 largest borrowers divided by gross loans", "top20_borrower_exposure / gross_loans"),
    "RESTRUCTURED_SHARE": ("Restructured loans divided by gross loans", "restructured_loans / gross_loans"),
    "LIQ_ASSETS_DEPOSITS": ("Cash, reserves and liquid securities divided by total deposits", "liquid_assets / total_deposits"),
    "LDR": ("Gross loans divided by total deposits", "gross_loans / total_deposits"),
    "LCR": ("Stock of high-quality liquid assets divided by net cash outflows over 30 days", "hqla / net_cash_outflows_30d"),
    "NSFR": ("Available stable funding divided by required stable funding", "available_stable_funding / required_stable_funding"),
    "DEPOSIT_CONC_TOP20": ("Deposits of the 20 largest depositors divided by total deposits", "top20_depositor_balance / total_deposits"),
    "DEPOSIT_TREND_WOW": ("Change in total deposits against the previous week", "total_deposits / total_deposits_lag1w - 1"),
    "WHOLESALE_FUNDING": ("Interbank borrowings and other wholesale funding divided by total liabilities", "(interbank_borrowings + wholesale_funding) / total_liabilities"),
    "RESERVE_DEFICIENCY": ("Number of days in the month the reserve position fell below the requirement", "count(days where reserve_position < reserve_requirement)"),
    "CAR": ("Total qualifying capital divided by total risk-weighted assets", "qualifying_capital / total_rwa"),
    "CET1": ("Common equity tier 1 capital divided by total risk-weighted assets", "cet1_capital / total_rwa"),
    "CAPITAL_HEADROOM": ("CET1 ratio minus the CET1 minimum and the capital conservation buffer", "cet1_ratio - (cet1_minimum + conservation_buffer)"),
    "LEVERAGE": ("Tier 1 capital divided by the total exposure measure", "tier1_capital / total_exposure_measure"),
    "RWA_VS_CAPITAL_GROWTH": ("Year-on-year growth in risk-weighted assets minus year-on-year growth in qualifying capital", "(total_rwa / total_rwa_lag4q - 1) - (qualifying_capital / qualifying_capital_lag4q - 1)"),
    "STRESSED_CAR": ("Capital adequacy ratio after applying the supervisory stress scenario", "stressed_qualifying_capital / stressed_rwa"),
    "ROA": ("Annualised net income divided by average total assets", "net_income_annualised / avg_total_assets"),
    "ROE": ("Annualised net income divided by average equity", "net_income_annualised / avg_equity"),
    "NIM": ("Annualised net interest income divided by average earning assets", "net_interest_income_annualised / avg_earning_assets"),
    "COST_INCOME": ("Operating expenses divided by operating income", "operating_expenses / operating_income"),
    "NONRECURRING_SHARE": ("Non-recurring income divided by total operating income", "nonrecurring_income / operating_income"),
    "CREDIT_COST_PPOP": ("Provisions for credit losses divided by pre-provision operating profit", "credit_provisions / pre_provision_profit"),
    "LATE_SUBMISSION_DAYS": ("Days between the deadline and receipt of the latest monthly prudential report; zero if on time", "max(0, submitted_date - due_date)"),
}
DERIVED = {"CET1", "CAPITAL_HEADROOM", "STRESSED_CAR", "ROE"}
REPORT_FOR_FREQ = {"quarterly": "FRP", "semiannual": "FRP", "monthly": "MPR", "weekly": "WDR"}

# Significant activities: (code, name, materiality, risk profile)
SA_CATALOGUE = {
    "universal_commercial_bank": [("CORP", "Corporate lending", 4, "lending"), ("RET", "Retail lending", 3, "lending"),
                                  ("SME", "SME lending", 3, "lending"), ("TRY", "Treasury and investments", 3, "treasury"),
                                  ("DEP", "Deposits and payments", 3, "deposits"), ("TF", "Trade finance", 2, "trade")],
    "thrift_bank": [("RET", "Retail lending", 4, "lending"), ("SME", "SME lending", 3, "lending"),
                    ("TRY", "Treasury", 2, "treasury"), ("DEP", "Deposits and payments", 3, "deposits")],
    "rural_bank": [("AGRI", "Agricultural lending", 4, "lending"), ("DEP", "Deposits and payments", 2, "deposits"),
                   ("MF", "Microfinance", 3, "lending")],
    "cooperative_bank": [("MEM", "Member lending", 4, "lending"), ("DEP", "Deposits", 2, "deposits"),
                         ("AGRI", "Agricultural lending", 3, "lending")],
    "digital_bank": [("DCL", "Digital consumer lending", 4, "digital_lending"), ("PAY", "Payments and e-wallet", 4, "payments"),
                     ("DEP", "Deposits", 3, "deposits"), ("TRY", "Treasury", 2, "treasury")],
}
PILOT_SA = [  # INS-0001 seeded at pilot size: 36 activities x 5 risk types = 180 cells (CS 30)
    ("CORP1", "Corporate lending: large corporates", 4, "lending"), ("CORP2", "Corporate lending: middle market", 3, "lending"),
    ("CORP3", "Corporate lending: project finance", 3, "lending"), ("CORP4", "Corporate lending: real estate developers", 3, "lending"),
    ("RET1", "Retail lending: housing", 3, "lending"), ("RET2", "Retail lending: auto", 2, "lending"),
    ("RET3", "Retail lending: credit cards", 3, "lending"), ("RET4", "Retail lending: personal loans", 2, "lending"),
    ("RET5", "Retail lending: salary loans", 2, "lending"), ("SME1", "SME lending: small enterprises", 2, "lending"),
    ("SME2", "SME lending: medium enterprises", 3, "lending"), ("SME3", "SME lending: agribusiness", 2, "lending"),
    ("SME4", "SME lending: supply-chain finance", 2, "lending"), ("TRY1", "Treasury: fixed income trading", 3, "treasury"),
    ("TRY2", "Treasury: foreign exchange", 3, "treasury"), ("TRY3", "Treasury: liquidity management", 4, "treasury"),
    ("TRY4", "Treasury: derivatives", 2, "treasury"), ("DEP1", "Deposits: retail", 4, "deposits"),
    ("DEP2", "Deposits: corporate", 3, "deposits"), ("PAY1", "Payments: cash management", 3, "payments"),
    ("PAY2", "Payments: remittances", 3, "payments"), ("PAY3", "Payments: digital channels", 3, "payments"),
    ("PAY4", "Payments: card acquiring", 2, "payments"), ("TF1", "Trade finance: letters of credit", 2, "trade"),
    ("TF2", "Trade finance: export finance", 2, "trade"), ("TF3", "Trade finance: import finance", 2, "trade"),
    ("TRU1", "Trust", 2, "trust"), ("TRU2", "Wealth management", 2, "trust"), ("TRU3", "Investment management", 2, "trust"),
    ("OTH1", "Bancassurance distribution", 1, "trust"), ("OTH2", "Leasing", 1, "lending"),
    ("OTH3", "Overseas branches", 2, "lending"), ("OTH4", "Capital markets underwriting", 2, "treasury"),
    ("OTH5", "Custody", 1, "trust"), ("MF1", "Microfinance", 1, "lending"), ("AGRI1", "Agrarian reform lending", 1, "lending"),
]
SA_DESC = {"lending": "Loans to {seg} customers, mainly secured", "treasury": "Investment portfolio and liquidity management",
           "deposits": "Savings, current and time deposits and payment services", "trade": "Import and export finance for corporate clients",
           "trust": "Fiduciary and wealth services", "digital_lending": "Unsecured consumer loans originated through the app",
           "payments": "E-wallet, transfers and bill payments"}
RISK_TYPES = ["credit", "market", "operational", "conduct", "money_laundering"]
RT_CODE = {"credit": "CR", "market": "MK", "operational": "OP", "conduct": "CD", "money_laundering": "ML"}
RT_NAME = {"credit": "credit", "market": "market", "operational": "operational", "conduct": "conduct", "money_laundering": "money laundering"}
PROFILE = {  # base inherent score 1-4 per risk type
    "lending": (3, 1, 2, 2, 1), "treasury": (2, 3, 2, 1, 1), "deposits": (1, 1, 2, 2, 3), "trade": (2, 2, 2, 1, 3),
    "trust": (1, 2, 2, 3, 2), "digital_lending": (3, 1, 3, 3, 2), "payments": (1, 1, 3, 2, 3),
}
INH = ["low", "moderate", "above_average", "high"]
QRM = ["strong", "acceptable", "needs_improvement", "weak"]
SUPPORT = QRM
COMPOSITE = ["strong", "adequate", "needs_improvement", "weak", "critical"]
NET_MATRIX = [[0, 0, 1, 1], [0, 1, 1, 2], [1, 2, 2, 3], [2, 3, 3, 3]]          # [inherent][qrm] -> net
COMPOSITE_MATRIX = [[0, 0, 1, 2], [1, 1, 2, 3], [1, 2, 3, 3], [2, 3, 3, 4]]    # [net][support] -> composite

FINDING_TEMPLATES = {  # (title, description, committed action)
    "credit": [
        ("Weak monitoring of restructured loans", "Restructured loans were not re-graded for two quarters after restructuring", "Re-grade all restructured loans and report monthly"),
        ("Collateral valuations out of date", "Appraisals for a sample of secured loans were more than three years old", "Re-appraise collateral for all loans above PHP 5 million"),
        ("Concentration limit exceeded without board approval", "Exposure to the largest borrower group exceeded the internal limit for two months", "Bring exposure within limit and report breaches to the board"),
        ("Loan grading not aligned with arrears", "Loans more than 90 days past due were still graded as performing in the sample", "Align loan grading with days past due and re-run provisioning"),
    ],
    "market": [
        ("Treasury limits not independently monitored", "Front office monitored its own trading limits", "Move limit monitoring to the risk management unit"),
        ("Interest rate risk model not validated", "The repricing gap model has not been validated since 2023", "Commission an independent model validation"),
    ],
    "operational": [
        ("Gaps in branch cash controls", "Dual control over vault cash was not enforced in two sampled branches", "Enforce dual control and add branch spot checks"),
        ("Incomplete IT access reviews", "User access to the core banking system was not reviewed in 2025", "Complete a full access review and set a quarterly cycle"),
        ("Business continuity plan not tested", "No full test of the business continuity plan in the last 12 months", "Run a full business continuity test and report results"),
    ],
    "conduct": [
        ("Fees not disclosed clearly", "Loan fee schedules given to borrowers left out processing fees", "Revise disclosure statements and refund undisclosed fees"),
        ("Complaints handling backlog", "Customer complaints stayed open beyond the 15-day service standard", "Clear the backlog and report complaint ageing monthly"),
    ],
    "money_laundering": [
        ("Customer due diligence gaps", "Beneficial owner information was missing for a sample of corporate accounts", "Complete beneficial owner records for all corporate accounts"),
        ("Late suspicious transaction reviews", "Transaction monitoring alerts were reviewed after the internal deadline", "Add reviewers and report alert ageing to the compliance committee"),
    ],
}
RFI_ITEMS = ["Board and committee minutes, {y}", "Loan-level list of restructured accounts, {q}", "Latest internal audit reports",
             "IT user access review records, {y}", "AML transaction monitoring alert log, {y}", "Top 20 borrower exposure schedule, {q}",
             "Collateral appraisal register", "Business continuity test results", "Complaints register, {y}"]
NEWS_POSITIVE = {
    "credit": ["{n} reports steady loan growth in the third quarter", "{n} expands lending to small farmers", "{n} launches housing loan promo"],
    "operational": ["{n} launches new mobile banking app", "{n} completes core banking upgrade", "{n} opens new branch in provincial capital"],
    "conduct": ["{n} wins customer service award", "{n} rolls out financial literacy drive", "{n} cuts fees on small transfers"],
    "market": ["{n} issues peso bonds to fund expansion", "{n} posts higher trading income"],
    "money_laundering": ["{n} strengthens customer onboarding checks", "{n} joins industry anti-scam campaign"],
}
NEWS_NEGATIVE = {
    "credit": ["{n} hit by rising defaults among farm borrowers", "Borrowers of {n} seek loan restructuring after typhoon",
               "Analysts flag asset quality pressure at {n}", "{n} exposure to troubled developer questioned"],
    "operational": ["{n} customers report failed online transfers", "{n} suffers system outage for second day",
                    "Service disruption hits {n} branches", "{n} apologises for delayed fund transfers"],
    "conduct": ["Complaints rise over {n} loan collection practices", "{n} customers question hidden fees",
                "Consumer group criticises {n} insurance sales", "{n} faces complaints over account closures"],
    "money_laundering": ["{n} accounts linked to online scam proceeds", "Investigators look at transfers through {n}",
                         "{n} freezes accounts tied to scam ring", "{n} reviews onboarding after scam reports"],
}
TICKLER_TEXT = {
    "board_and_management": ["Board approved revised credit policy", "New chief risk officer appointed; fit and proper papers requested",
                             "Two independent directors' terms end in March 2027", "Board approved the 2027 business plan"],
    "strategy": ["Bank plans to open three branches in 2027", "Bank exploring partnership with a payments provider",
                 "Management targets 20% loan growth next year", "Bank to exit auto loans by mid-2027"],
    "market_event": ["Typhoon damage in the bank's main lending area", "Policy rate cut expected to compress margins",
                     "Peso weakness may affect FX-linked borrowers"],
    "news": ["Local press reported long queues at two branches", "Social media complaints about app outages",
             "News report on a large borrower's financial difficulty"],
    "regulatory_interaction": ["Exit meeting held on examination findings", "Bank submitted response to letter of findings",
                               "Quarterly prudential meeting held with the CFO", "Bank asked for extension on a CAP deadline"],
    "other": ["Bank changed external auditor", "Bank moved head office to new premises"],
}
IDEA_ACCOUNTS = ["Other assets", "Due from other banks", "Accrued interest receivable", "Sundry credits", "Bills payable",
                 "Investment in debt securities", "Other liabilities"]
VALIDATION_RULES = [  # (rule, severity, field, message)
    ("GEN-XSD-02", "error", "File", "File fails schema validation"),
    ("GEN-DATE-01", "error", "Header", "Reference date does not match the reporting period"),
    ("BS-TOTAL-01", "error", "Schedule 2, line 14", "Total loans differ from sum of segments by {p}%"),
    ("IS-NII-02", "warning", "Schedule 4, line 3", "Net interest income differs from interest income less interest expense"),
    ("LQ-HQLA-01", "warning", "Schedule L1, line 8", "Level 2 HQLA cap applied in the calculation"),
    ("CA-RWA-04", "warning", "Schedule C2, line 31", "Credit RWA fell more than 20% against the prior period"),
    ("DP-TOP20-01", "warning", "Schedule D3, line 2", "Top 20 depositor list missing account identifiers"),
]
DECISION_REASONS = {
    "dismiss": ["One-off item explained by the bank; no supervisory concern", "Reclassification between accounts confirmed; no change in risk",
                "Movement reversed in the following period; no action needed"],
    "log_event": ["Logged in the tickler; revisit at the next quarterly review", "Noted; consistent with what the bank told us at the last meeting"],
    "enhanced_monitoring": ["Monthly monitoring until the indicator is back within range", "Monitor against the bank's capital plan each month"],
    "request_to_bank": ["Asked the bank for an explanation and supporting data", "Requested the loan-level data behind the movement"],
    "deep_dive": ["Deep dive by the risk specialist on the drivers of the movement", "Deep dive on portfolio quality ahead of the next examination"],
    "propose_examination": ["Drivers need onsite testing; proposed a targeted examination"],
    "escalate_to_rmod": ["Repeated issue; escalated to RMOD for enforcement review"],
}


# =============================================================== dataset container
class Dataset:
    def __init__(self, model):
        self.model = model
        self.fields = {en: [f["field"] for f in e["fields"]] for en, e in model["entities"].items()}
        self.pk = {en: next(f["field"] for f in e["fields"] if f["key"] == "PK") for en, e in model["entities"].items()}
        self.rows = {en: [] for en in self.fields}
        self.index = {en: {} for en in self.fields}

    def add(self, entity, **kw):
        unknown = set(kw) - set(self.fields[entity])
        if unknown:
            raise KeyError(f"{entity}: unknown fields {sorted(unknown)}")
        row = {f: kw.get(f) for f in self.fields[entity]}
        pk = row[self.pk[entity]]
        if pk in self.index[entity]:
            raise ValueError(f"{entity}: duplicate id {pk}")
        self.rows[entity].append(row)
        self.index[entity][pk] = row
        return row

    def get(self, entity, pk):
        return self.index[entity].get(pk)


# =============================================================== generator
class Generator:
    def __init__(self, model):
        self.model = model
        self.ds = Dataset(model)
        self.as_of = date.fromisoformat(model["as_of"])
        self.now = at(self.as_of, 9, 0)            # prototype "now": Monday 14 Dec 2026, 09:00
        self.ind = {i["code"]: i for i in model["indicator_catalogue"]}
        self.counters = Counter()
        self.quarters = self._quarter_ends(date(2023, 12, 31), 12)
        self.months = [month_end(2023 + (10 + k - 1) // 12, (10 + k - 1) % 12 + 1) for k in range(38)]  # 2023-10 .. 2026-11
        last_friday = self.as_of - timedelta(days=(self.as_of.weekday() - 4) % 7)
        self.weeks = [last_friday - timedelta(weeks=k) for k in range(51, -1, -1)]
        self.inst = {}
        self.rules = defaultdict(list)
        self.subs = {}            # (num, report, period_end) -> Submission row
        self.sub_t = {}           # submission_id -> dict of datetimes
        self.vals = defaultdict(list)  # (num, code) -> [(row, computed_at, period_end)]
        self.latest = {}          # (num, code) -> latest IndicatorValue row
        self.activities = defaultdict(list)
        self.sig_acts = defaultdict(list)
        self.audit = []

    # ------------------------------------------------------------ utils
    def nid(self, prefix, width):
        self.counters[prefix] += 1
        return f"{prefix}-{self.counters[prefix]:0{width}d}"

    @staticmethod
    def _quarter_ends(first, n):
        out, y, q = [], first.year, (first.month - 1) // 3 + 1
        for _ in range(n):
            out.append(month_end(y, q * 3))
            q += 1
            if q == 5:
                y, q = y + 1, 1
        return out

    def grid(self, freq):
        if freq == "quarterly":
            return self.quarters
        if freq == "semiannual":
            return [d for d in self.quarters if d.month in (6, 12)]
        if freq == "monthly":
            return self.months
        if freq == "weekly":
            return self.weeks
        raise ValueError(freq)

    def applies(self, ind, inst):
        return TIER_RANK[inst["tier"]] >= TIER_RANK[ind["min_proportionality_tier"]]

    def log(self, when, actor, action, obj_type, obj_id, version=None, before=None, after=None, reason=None, actor_type=None):
        self.audit.append(dict(when=when, actor_type=actor_type or ("user" if actor else "system"), actor=actor, action=action,
                               obj_type=obj_type, obj_id=obj_id, version=version, before=before, after=after, reason=reason))

    # ------------------------------------------------------------ build steps
    def run(self):
        self.build_org()
        self.build_config()
        self.build_submissions()
        self.build_values()
        self.build_peer_stats()
        self.build_impact()
        self.build_news()
        self.build_activities()
        self.build_sig_activities()
        self.build_exam_work()
        self.build_signals()
        self.build_tickler()
        self.build_rams()
        self.build_overrides()
        self.build_reviews()
        self.build_ai_summaries()
        self.finish_institutions()
        self.build_audit()
        return self.ds

    # ---- Configuration: departments, users, groups, peer groups, institutions
    def build_org(self):
        ds = self.ds
        for i in range(1, 10):
            ds.add("Department", department_id=f"DEP-FSD{i}", code=f"FSD{i}", name=f"Financial Supervision Department {ROMAN[i - 1]}",
                   sub_sector=["I", "II", "III"][(i - 1) // 3], is_srep_live=(i == 5))
        ds.add("Department", department_id="DEP-DSA", code="DSA", name="Department of Supervisory Analytics", sub_sector=None, is_srep_live=False)
        ds.add("Department", department_id="DEP-FSSO", code="FSSO", name="Financial Supervision Sector Office", sub_sector=None, is_srep_live=False)

        seen = set()
        for uid, name, role, dept, sup, appr in USERS:
            persona = PERSONA.get(role) if role not in seen and uid != "USR-SAFRTWG" else None
            seen.add(role)
            ds.add("User", user_id=uid, display_name=name, role=role, department_id=f"DEP-{dept}", persona_ref=persona,
                   supervisor_user_id=sup, can_approve_overrides=appr)

        for pid, name, definition in PEER_GROUPS:
            ds.add("PeerGroup", peer_group_id=pid, name=name, definition=definition, owner_user_id="USR-PREYES", version=1)

        for gid, name, lead, dsib in GROUPS:
            ds.add("FinancialGroup", group_id=gid, name=name, lead_institution_id=f"INS-{lead:04d}", is_dsib=dsib)

        for num, name, short, typ, band, tier, chan, grp, assets, r in INSTITUTIONS:
            ss = SS_BY_TYPE[typ]
            dept = DEPT_BY_SS[ss]
            iid = f"INS-{num:04d}"
            self.inst[num] = dict(num=num, id=iid, name=name, short=short, type=typ, ss=ss, dept=dept, tier=tier, band=band,
                                  group=grp, assets=assets, r=r, peer=PEER_BY_TYPE[typ], ao=AO_BY_DEPT[dept],
                                  chief=CHIEF_BY_DEPT[dept], examiners=EXAMINERS_BY_DEPT[dept])
            ds.add("Institution", institution_id=iid, name=name, short_name=short, institution_type=typ, sub_sector=ss,
                   department_id=dept, group_id=grp, total_assets_php_bn=assets, asset_size_band=band, proportionality_tier=tier,
                   peer_group_id=PEER_BY_TYPE[typ], account_officer_user_id=AO_BY_DEPT[dept], reporting_channel=chan,
                   srep_site_exists=(dept == "DEP-FSD5" or rng.random() < 0.4), next_exam_quarter=None)

    # ---- Configuration: indicator library and threshold rules
    def build_config(self):
        ds = self.ds
        for code, ind in self.ind.items():
            definition, formula = DEFS[code]
            owner = "FSD (compliance monitoring)" if ind["source_system"] == "Compliance monitoring" else "DSA"
            latency = {"yes": 1, "partly": 3}.get(ind["availability"])
            ds.add("IndicatorDefinition", indicator_id=f"IND-{code}-v1", code=code, name=ind["name"], risk_area=ind["risk_area"],
                   definition=definition, formula=formula, unit=ind["unit"], frequency=ind["frequency"], direction=ind["direction"],
                   nature=ind["nature"], source_system=ind["source_system"], data_owner=owner, is_core=ind["is_core"],
                   min_proportionality_tier=ind["min_proportionality_tier"], availability=ind["availability"],
                   latency_target_days=latency, version=1, effective_from="2023-01-01", effective_to=None, status="approved",
                   approved_by_user_id="USR-SAFRTWG")
            self.log(datetime(2022, 12, 12, 10, 0), "USR-NCASTRO", "configure", "IndicatorDefinition", f"IND-{code}-v1", 1,
                     after={"status": "approved"})
        ind = self.ind["NPL_RATIO"]
        ds.add("IndicatorDefinition", indicator_id="IND-NPL_RATIO-v2", code="NPL_RATIO", name=ind["name"], risk_area="credit",
               definition="Non-performing loans, including restructured loans past due, divided by gross loans",
               formula="(npl_amount + restructured_past_due) / gross_loans", unit="%", frequency="quarterly",
               direction="higher_is_worse", nature="lagging", source_system="SAFr QIT", data_owner="DSA", is_core=True,
               min_proportionality_tier="light", availability="partly", latency_target_days=1, version=2,
               effective_from="2027-01-01", effective_to=None, status="draft", approved_by_user_id=None)
        self.log(datetime(2026, 11, 26, 14, 0), "USR-PREYES", "create", "IndicatorDefinition", "IND-NPL_RATIO-v2", 2, after={"status": "draft"})

        def rule(tid, code, scope, scope_value, watch, breach, eff, status="approved", version=1, rationale=None, approved=True):
            ind = self.ind[code]
            row = ds.add("ThresholdRule", threshold_id=tid, indicator_id=f"IND-{code}-v1", scope=scope, scope_value=scope_value,
                         watch_value=watch, breach_value=breach, action_on_breach=ind["action_on_breach"],
                         decide_within_days=5 if (ind["is_core"] or ind["action_on_breach"] == "request_to_bank") else 10,
                         set_by_user_id=SME_BY_AREA[ind["risk_area"]], approved_by_user_id="USR-SAFRTWG" if approved else None,
                         version=version, effective_from=eff, effective_to=None, status=status,
                         rationale=rationale or "Illustrative placeholder for synthetic data; not a BSP threshold")
            self.rules[code].append(row)
            eff_d = date.fromisoformat(eff)
            set_at = at(min(eff_d - timedelta(days=21), self.as_of - timedelta(days=13)), 10)
            self.log(set_at, row["set_by_user_id"], "configure", "ThresholdRule", tid, version,
                     after={"watch_value": watch, "breach_value": breach, "status": "draft"})
            if approved:
                self.log(set_at + timedelta(days=14), "USR-SAFRTWG", "approve", "ThresholdRule", tid, version,
                         before={"status": "in_approval"}, after={"status": "approved"})
            return row

        for code, ind in self.ind.items():
            rule(f"THR-{code}-ALL-v1", code, "all", None, ind["watch_value"], ind["breach_value"], "2023-01-01")
        for ss, (w, b) in {"I": (0.045, 0.055), "II": (0.055, 0.065), "III": (0.07, 0.085)}.items():
            rule(f"THR-NPL_RATIO-SS{['I', 'II', 'III'].index(ss) + 1}-v1", "NPL_RATIO",
                 "sub_sector", ss, w, b, "2026-07-01", rationale="Aligned to peer 75th percentile (illustrative)")
        rule("THR-CAR-ALL-v2", "CAR", "all", None, 0.13, 0.11, "2027-01-01", status="in_approval", version=2,
             rationale="Proposed: earlier warning on capital (illustrative)", approved=False)

    def rule_for(self, code, inst, d):
        spec = {"institution": 5, "peer_group": 4, "institution_type": 3, "sub_sector": 2, "all": 1}
        best = None
        for r in self.rules[code]:
            if r["status"] != "approved" or date.fromisoformat(r["effective_from"]) > d:
                continue
            if r["effective_to"] and date.fromisoformat(r["effective_to"]) < d:
                continue
            sc, sv = r["scope"], r["scope_value"]
            ok = (sc == "all" or (sc == "sub_sector" and sv == inst["ss"]) or (sc == "institution_type" and sv == inst["type"])
                  or (sc == "peer_group" and sv == inst["peer"]) or (sc == "institution" and sv == inst["id"]))
            if ok and (best is None or (spec[sc], r["version"]) > (spec[best["scope"]], best["version"])):
                best = r
        return best

    @staticmethod
    def status_of(ind, v, rule):
        if rule is None:
            return "no_threshold"
        w, b = rule["watch_value"], rule["breach_value"]
        if ind["direction"] == "lower_is_worse":
            return "breach" if v <= b else "watch" if v <= w else "within_range"
        return "breach" if v >= b else "watch" if v >= w else "within_range"

    # ---- DSA lane: submissions and validation issues
    def build_submissions(self):
        latest_m = self.months[-1]
        for num, inst in self.inst.items():
            calm = num in (1, 7)
            for q in self.quarters:
                self.make_submission(inst, "FRP", q, at(q + timedelta(days=30), 23, 59), late_prob=0 if calm else 0.02)
            for m in self.months:
                label = period_label("monthly", m)
                if num == 2 and label == "2026M11":
                    continue                      # S4: November report not yet in
                late = 0 if (calm or m == latest_m or (num == 2 and label in ("2026M08", "2026M09"))) else 0.03 + 0.05 * inst["r"]
                self.make_submission(inst, "MPR", m, at(m + timedelta(days=15), 23, 59), late_prob=late)
            if inst["tier"] == "full":
                for w in self.weeks:
                    self.make_submission(inst, "WDR", w, at(w + timedelta(days=3), 12, 0), late_prob=0)

    def make_submission(self, inst, report, pend, due, late_prob=0.0):
        num = inst["num"]
        freq = {"FRP": "quarterly", "MPR": "monthly", "WDR": "weekly"}[report]
        label = period_label(freq, pend)
        sid = f"SUB-{num:04d}-{label}-{report}"
        rounds = 0 if rng.random() < 0.9 else rng.choice([1, 1, 2])
        status = "accepted_with_warnings" if rng.random() < 0.15 else "accepted"
        issues = []
        # submission time
        if report == "WDR":
            submitted = rand_dt(at(pend, 17), at(pend + timedelta(days=1), 12))
        elif due > self.now - timedelta(days=2):
            submitted = rand_dt(at(pend + timedelta(days=1), 9), at(self.as_of - timedelta(days=2), 15))
        elif rng.random() < late_prob:
            submitted = due + timedelta(days=rng.randint(1, 7), hours=rng.randint(9, 16) - 23, minutes=-59)
        else:
            submitted = rand_dt(due - timedelta(days=12), due - timedelta(hours=8))
        validated = submitted + timedelta(minutes=rng.randint(1, 3))
        published = at((submitted + timedelta(days=1)).date(), 9)

        special = (num, report, label)
        if special == (7, "FRP", "2026Q3"):          # S1: corrected FRP resubmitted 9 Dec, IDEA flags other assets
            submitted, rounds, status = datetime(2026, 12, 9, 15, 40), 1, "accepted_with_warnings"
            validated, published = datetime(2026, 12, 9, 15, 41), datetime(2026, 12, 10, 9, 0)
            issues = [("BS-TOTAL-01", "error", "Schedule 2, line 14", "Total loans differ from sum of segments by 0.4%", dt2s(submitted)),
                      ("BS-OTHA-03", "warning", "Schedule 1, line 22 (Other assets)", "Other assets up 214% quarter on quarter; explanation requested", None)]
        elif special == (2, "MPR", "2026M10"):        # S4: report 5 days late
            submitted, rounds, status = datetime(2026, 11, 20, 10, 15), 0, "accepted"
            validated, published = submitted + timedelta(minutes=2), datetime(2026, 11, 21, 9, 0)
        elif special == (15, "MPR", "2026M11"):       # S5: falling liquidity, signal on 8 Dec
            submitted, validated, published = datetime(2026, 12, 5, 11, 0), datetime(2026, 12, 5, 11, 2), datetime(2026, 12, 6, 9, 0)
        elif special == (13, "MPR", "2026M11"):       # rejected, awaiting resubmission
            submitted = datetime(2026, 12, 10, 14, 0)
            validated, published, status, rounds = submitted + timedelta(minutes=2), None, "rejected", 0
            issues = [("GEN-XSD-02", "error", "File", "File fails schema validation", None),
                      ("GEN-DATE-01", "error", "Header", "Reference date does not match the reporting period", None)]
        elif special == (18, "MPR", "2026M11"):       # still validating this morning
            submitted, validated, published, status, rounds = datetime(2026, 12, 14, 8, 30), None, None, "validating", 0
        elif special == (8, "MPR", "2026M11"):        # S2: IDEA ran on this one
            submitted, validated, published = datetime(2026, 12, 11, 16, 20), datetime(2026, 12, 11, 16, 22), datetime(2026, 12, 12, 9, 0)

        if not issues:
            for _ in range(rounds):
                r = pick([v for v in VALIDATION_RULES if v[1] == "error"])
                issues.append((r[0], r[1], r[2], r[3].format(p=round(rng.uniform(0.2, 3.0), 1)), dt2s(submitted)))
            if status == "accepted_with_warnings":
                for r in rng.sample([v for v in VALIDATION_RULES if v[1] == "warning"], rng.choice([1, 1, 2])):
                    issues.append((r[0], r[1], r[2], r[3], None))
        row = self.ds.add("Submission", submission_id=sid, institution_id=inst["id"], report_type=report, reference_period=d2s(pend),
                          channel=self.ds.get("Institution", inst["id"])["reporting_channel"], due_at=dt2s(due),
                          submitted_at=dt2s(submitted), validated_at=dt2s(validated), published_at=dt2s(published),
                          status=status, correction_rounds=rounds, version=rounds + 1)
        for rule_code, sev, field_ref, msg, resolved in issues:
            self.ds.add("ValidationIssue", validation_id=self.nid("VAL", 6), submission_id=sid, rule_code=rule_code, severity=sev,
                        field_ref=field_ref, message=msg, resolved_at=resolved)
        self.subs[(num, report, pend)] = row
        self.sub_t[sid] = dict(submitted=submitted, due=due, published=published)

    # ---- DSA lane: indicator values
    @staticmethod
    def good_bad(ind):
        lo, hi, w, b = ind["range_low"], ind["range_high"], ind["watch_value"], ind["breach_value"]
        if ind["direction"] == "higher_is_worse":
            return lo + 0.5 * (w - lo), b + 0.15 * (hi - b)
        if ind["direction"] == "lower_is_worse":
            return w + 0.45 * (hi - w), b - 0.15 * (b - lo)
        return w * 0.6, b + 0.15 * (hi - b)

    def gen_series(self, ind, r, n, monthly, stressed=False):
        lo, hi = ind["range_low"], ind["range_high"]
        good, bad = self.good_bad(ind)
        base = good + r * (bad - good) * 0.7
        # a stressed indicator drifts toward its breach level over the history
        end = base + (rng.uniform(0.45, 0.95) if stressed else rng.uniform(-0.25, 0.3)) * (bad - good)
        sd = 0.035 * (hi - lo) * (0.6 + r) * (0.6 if monthly else 1.0)
        x, out = base, []
        for t in range(n):
            m = base + (end - base) * t / max(1, n - 1)
            x = m + 0.6 * (x - m) + rng.gauss(0, sd)
            out.append(clamp(x, lo, hi))
        return out

    def build_values(self):
        script = {  # scenario values by (institution, indicator) -> {period label: value}
            (7, "NPL_RATIO"): {"2025Q3": 0.044, "2025Q4": 0.046, "2026Q1": 0.052, "2026Q2": 0.061, "2026Q3": 0.068},
            (7, "CAR"): {"2026Q2": 0.141, "2026Q3": 0.142},
            (7, "LCR"): {"2026M09": 1.31, "2026M10": 1.30, "2026M11": 1.28},
            (7, "ROA"): {"2026Q2": 0.007, "2026Q3": 0.006},
            (7, "STAGE2_SHARE"): {"2025Q4": 0.165, "2026Q1": 0.18, "2026Q2": 0.205, "2026Q3": 0.21},
            (7, "LOAN_GROWTH_YOY"): {"2025Q4": 0.09, "2026Q1": 0.11, "2026Q2": 0.135, "2026Q3": 0.14},
            (7, "TOP20_BORROWERS"): {"2026Q2": 0.37, "2026Q3": 0.38},
            (15, "LIQ_ASSETS_DEPOSITS"): {"2026M03": 0.31, "2026M04": 0.30, "2026M05": 0.29, "2026M06": 0.28, "2026M07": 0.265,
                                          "2026M08": 0.25, "2026M09": 0.235, "2026M10": 0.215, "2026M11": 0.19},
        }
        scripted = set()
        for num, inst in self.inst.items():
            r = inst["r"]
            series = {}
            eligible = [c for c, i in self.ind.items() if self.applies(i, inst) and c not in DERIVED
                        and c not in ("RESERVE_DEFICIENCY", "LATE_SUBMISSION_DAYS", "DEPOSIT_TREND_WOW")]
            stressed = set(rng.sample(eligible, min(len(eligible), 1 + round(4 * r))))
            for code, ind in self.ind.items():
                if not self.applies(ind, inst) or code in DERIVED:
                    continue
                g = self.grid(ind["frequency"])
                if code == "RESERVE_DEFICIENCY":
                    p = 0.0 if num == 1 else 0.015 + 0.06 * r
                    vals = [0 if rng.random() >= p else pick([1, 1, 2, 2, 3, 4]) for _ in g]
                elif code == "LATE_SUBMISSION_DAYS":
                    vals = []
                    for d in g:
                        sub = self.subs.get((num, "MPR", d))
                        t = self.sub_t[sub["submission_id"]] if sub else None
                        vals.append(max(0, (t["submitted"].date() - t["due"].date()).days) if t else 0)
                elif code == "DEPOSIT_TREND_WOW":
                    vals = [clamp(rng.gauss(0.002 - 0.004 * r, 0.008), ind["range_low"], ind["range_high"]) for _ in g]
                else:
                    vals = self.gen_series(ind, r, len(g), ind["frequency"] in ("monthly", "weekly"), code in stressed)
                s = dict(zip(g, vals))
                for label, v in script.get((num, code), {}).items():
                    d = next(d for d in g if period_label(ind["frequency"], d) == label)
                    s[d] = v
                    scripted.add((num, code, d))
                series[code] = s
            # derived capital and earnings indicators keep the ratios coherent
            cet1_gap, stress_drop, eq_mult = rng.uniform(0.015, 0.03), rng.uniform(0.025, 0.045), rng.uniform(7, 10)
            car = series.get("CAR", {})
            for code in sorted(DERIVED):
                ind = self.ind[code]
                if not self.applies(ind, inst):
                    continue
                lo, hi = ind["range_low"], ind["range_high"]
                s = {}
                for d in self.grid(ind["frequency"]):
                    if code == "CET1":
                        v = car[d] - cet1_gap + rng.gauss(0, 0.002)
                    elif code == "CAPITAL_HEADROOM":
                        v = car[d] - cet1_gap - 0.085 + rng.gauss(0, 0.002)
                    elif code == "STRESSED_CAR":
                        v = car[d] - stress_drop + rng.gauss(0, 0.004)
                    else:
                        v = series["ROA"][d] * eq_mult + rng.gauss(0, 0.005)
                    s[d] = clamp(v, lo, hi)
                series[code] = s

            for code, s in series.items():
                ind = self.ind[code]
                freq, unit = ind["frequency"], ind["unit"]
                report = REPORT_FOR_FREQ[freq]
                for d in sorted(s):
                    sub = self.subs.get((num, report, d))
                    if not sub or not sub["published_at"]:
                        continue
                    computed = datetime.fromisoformat(sub["published_at"]) + timedelta(minutes=5)
                    rule = self.rule_for(code, inst, computed.date())
                    v = s[d]
                    if (num, code, d) not in scripted and num in (1, 7) and code != "LATE_SUBMISSION_DAYS":
                        v = self.calm(ind, v, rule, allow_watch=(num == 7))
                    v = int(round(v)) if unit in ("count", "days") else round(v, 4)
                    label = period_label(freq, d)
                    row = self.ds.add("IndicatorValue", value_id=f"IV-{num:04d}-{code}-{label}", institution_id=inst["id"],
                                      indicator_id=f"IND-{code}-v1", reference_period=d2s(d), value=v,
                                      submission_id=sub["submission_id"], source_system=ind["source_system"],
                                      computed_at=dt2s(computed), threshold_id=rule["threshold_id"] if rule else None,
                                      threshold_status=self.status_of(ind, v, rule))
                    self.vals[(num, code)].append((row, computed, d))
                    self.latest[(num, code)] = row

    def calm(self, ind, v, rule, allow_watch):
        """Pull a value back inside the band the scenario needs (S6 all within range, S1 no unscripted breach)."""
        st = self.status_of(ind, v, rule)
        if st == "breach" or (st == "watch" and not allow_watch):
            lo, hi, w, b = ind["range_low"], ind["range_high"], rule["watch_value"], rule["breach_value"]
            lower = ind["direction"] == "lower_is_worse"
            if allow_watch:
                v = b + (w - b) * rng.uniform(0.3, 0.8) if lower else w + (b - w) * rng.uniform(0.2, 0.7)
            else:
                v = w + (hi - w) * rng.uniform(0.1, 0.4) if lower else w - (w - lo) * rng.uniform(0.1, 0.4)
            if ind["unit"] in ("count", "days"):
                v = math.ceil(v) if lower else math.floor(v)
        return v

    def build_peer_stats(self):
        buckets = defaultdict(list)
        for (num, code), items in self.vals.items():
            for row, _, d in items:
                buckets[(self.inst[num]["peer"], code, d)].append(row["value"])
        for (peer, code, d), vs in sorted(buckets.items()):
            vs = sorted(vs)
            if len(vs) >= 2:
                q = statistics.quantiles(vs, n=4, method="inclusive")
                p25, med, p75 = q[0], q[1], q[2]
            else:
                p25 = med = p75 = vs[0]
            label = period_label(self.ind[code]["frequency"], d)
            self.ds.add("PeerStatistic", peer_stat_id=f"PST-{peer[4:]}-{code}-{label}", peer_group_id=peer,
                        indicator_id=f"IND-{code}-v1", reference_period=d2s(d), median=round(med, 4), p25=round(p25, 4),
                        p75=round(p75, 4), n_institutions=len(vs))

    def build_impact(self):
        base = {"large": (2.6, 3.2), "medium": (1.8, 2.3), "small": (1.2, 1.8), "micro": (0.8, 1.2)}
        fixed = {1: (3.0, 3.0, 2.5, 2.5), 7: (2.0, 1.5, 1.0, 1.5)}

        def rating(avg):
            return "low" if avg < 1.25 else "medium" if avg < 2.25 else "high" if avg < 3.0 else "very_high"

        for num, inst in self.inst.items():
            for year, pub in ((2025, datetime(2025, 12, 10, 9, 0)), (2026, datetime(2026, 12, 12, 9, 0))):
                if num in fixed:
                    scores = fixed[num]
                else:
                    lo, hi = base[inst["band"]]
                    scores = tuple(round(clamp(rng.uniform(lo, hi) + rng.gauss(0, 0.3), 0.5, 4.0) * 2) / 2 for _ in range(4))
                iid = f"IMP-{num:04d}-{year}"
                self.ds.add("ImpactRating", impact_rating_id=iid, institution_id=inst["id"], rating=rating(sum(scores) / 4),
                            size_score=scores[0], interconnectedness_score=scores[1], substitutability_score=scores[2],
                            complexity_score=scores[3], calculated_by_user_id="USR-PREYES", approved_by_user_id=None,
                            published_at=dt2s(pub), effective_from=d2s(pub.date()))
                self.log(pub, "USR-PREYES", "publish", "ImpactRating", iid, after={"rating": rating(sum(scores) / 4)})

    # ---- Signals layer: SFI Pulse news
    def build_news(self):
        items = []
        channels = ["online_news", "social_media", "tv", "radio"]
        for num, inst in self.inst.items():
            for _ in range(rng.randint(6, 9) if num == 1 else rng.randint(4, 7)):
                rt = pick(list(NEWS_POSITIVE))
                items.append(dict(num=num, when=rand_dt(datetime(2026, 6, 1, 6), datetime(2026, 12, 13, 20)), channel=pick(channels),
                                  headline=pick(NEWS_POSITIVE[rt]).format(n=inst["name"]), risk_type=rt,
                                  sentiment=round(rng.uniform(-0.15, 0.8), 2), cluster=None))
        # negative clusters that SFI Pulse turns into signals
        s1 = ["Sample Thrift Bank — Review Fixture to close branches in two provinces", "Customers worry as Sample Thrift Bank — Review Fixture shuts rural branches",
              "Sample Thrift Bank — Review Fixture branch closures spark local complaints", "Local officials raise concerns over Sample Thrift Bank — Review Fixture branch exits"]
        for k, (h, m) in enumerate(((8, 30), (10, 15), (13, 40), (19, 5))):
            items.append(dict(num=7, when=datetime(2026, 12, 10, h, m), channel=channels[k], headline=s1[k], risk_type="operational",
                              sentiment=round(rng.uniform(-0.75, -0.5), 2), cluster="S1"))
        s3 = ["Sample Savings Bank customers report delayed ATM withdrawals", "Posts claim Sample Savings Bank is limiting withdrawals",
              "Sample Savings Bank says systems upgrade behind ATM delays", "Long queues seen at Sample Savings Bank branches"]
        for k, t in enumerate((datetime(2026, 12, 10, 18, 20), datetime(2026, 12, 10, 21, 45), datetime(2026, 12, 11, 9, 10), datetime(2026, 12, 11, 14, 30))):
            items.append(dict(num=9, when=t, channel=["social_media", "social_media", "online_news", "tv"][k], headline=s3[k],
                              risk_type="operational", sentiment=round(rng.uniform(-0.8, -0.45), 2), cluster="S3"))
        self.news_clusters = {"S1": 7, "S3": 9}
        for k, num in enumerate(rng.sample([2, 4, 5, 6, 8, 10, 12, 13, 14, 16, 17, 18, 20], 4)):
            rt = pick(list(NEWS_NEGATIVE))
            start = rand_dt(datetime(2026, 4, 1, 7), datetime(2026, 11, 20, 7))
            heads = rng.sample(NEWS_NEGATIVE[rt], rng.choice([3, 4]))
            for h in heads:
                items.append(dict(num=num, when=rand_dt(start, start + timedelta(days=2)), channel=pick(channels),
                                  headline=h.format(n=self.inst[num]["name"]), risk_type=rt,
                                  sentiment=round(rng.uniform(-0.85, -0.4), 2), cluster=f"G{k}"))
            self.news_clusters[f"G{k}"] = num
        items.sort(key=lambda x: x["when"])
        self.news_by_cluster = defaultdict(list)
        for it in items:
            nid = self.nid("NEWS", 5)
            self.ds.add("NewsItem", news_id=nid, institution_id=self.inst[it["num"]]["id"], published_at=dt2s(it["when"]),
                        channel=it["channel"], headline=it["headline"], risk_type=it["risk_type"], sentiment_score=it["sentiment"])
            if it["cluster"]:
                self.news_by_cluster[it["cluster"]].append((nid, it))

    # ---- Supervisory record: activities (ROAM replacement)
    def add_activity(self, inst, year, code, **kw):
        base = f"ACT-{inst['num']:04d}-{year}-{code}"
        aid, k = base, 2
        while self.ds.get("SupervisoryActivity", aid):
            aid, k = f"{base}{k}", k + 1
        row = self.ds.add("SupervisoryActivity", activity_id=aid, institution_id=inst["id"], **kw)
        self.activities[inst["num"]].append(row)
        return row

    def build_activities(self):
        focus = {"universal_commercial_bank": "credit risk management", "thrift_bank": "SME and retail credit",
                 "rural_bank": "agricultural lending", "cooperative_bank": "member lending", "digital_bank": "IT and fraud risk"}
        self.past_exam = {}
        for num, inst in self.inst.items():
            ex = inst["examiners"]
            lead = ex[0]
            full = inst["tier"] == "full"
            # last completed examination
            if num == 7:
                start, end = date(2026, 5, 4), date(2026, 6, 19)
            elif num == 11:
                start, end = date(2025, 9, 8), date(2025, 10, 24)
            else:
                year = 2026 if (num == 1 or (inst["tier"] != "light" and rng.random() < 0.5)) else 2025
                start = rand_date(date(year, 2, 2), date(year, 6 if year == 2026 else 9, 28))
                start -= timedelta(days=start.weekday())
                end = start + timedelta(weeks=rng.randint(5, 8)) - timedelta(days=3)
            typ = "onsite_examination_full" if full else "onsite_examination_targeted"
            title = f"Full-scope examination {start.year}" if full else (
                "Targeted examination: SME credit and branch controls" if num == 7 else f"Targeted examination: {focus[inst['type']]}")
            self.past_exam[num] = self.add_activity(inst, start.year, "EX", activity_type=typ, title=title, planned_quarter=quarter_of(start),
                                                    start_date=d2s(start), end_date=d2s(end), status="completed", lead_user_id=lead,
                                                    team_user_ids=list(ex), origin_decision_id=None)
            # next planned examination
            if num == 7:
                q, title, typ = "2027Q2", "Targeted examination: SME credit", "onsite_examination_targeted"
            else:
                q = pick(["2027Q1", "2027Q2"]) if start.year == 2025 else pick(["2027Q2", "2027Q3", "2027Q4"])
                title = f"Full-scope examination {q[:4]}" if full else f"Targeted examination: {focus[inst['type']]}"
            self.add_activity(inst, int(q[:4]), "EX", activity_type=typ, title=title, planned_quarter=q, start_date=None, end_date=None,
                              status="planned", lead_user_id=lead, team_user_ids=list(ex), origin_decision_id=None)
            # continuing offsite review
            self.add_activity(inst, 2026, "OFF", activity_type="offsite_review", title="Continuing offsite review 2026", planned_quarter="2026Q1",
                              start_date="2026-01-05", end_date=None, status="in_progress", lead_user_id=inst["ao"],
                              team_user_ids=[inst["ao"]], origin_decision_id=None)
            if inst["tier"] == "light":
                self.add_activity(inst, 2026, "RAR", activity_type="semestral_rar", title="Semestral RAR, second half 2026",
                                  planned_quarter="2026Q4", start_date="2026-11-16", end_date=None, status="in_progress",
                                  lead_user_id=inst["ao"], team_user_ids=[inst["ao"]], origin_decision_id=None)
        for num in (8, 12, 13):
            inst = self.inst[num]
            self.add_activity(inst, 2026, "TH", activity_type="thematic_review", title="Thematic review: restructured loans",
                              planned_quarter="2026Q4", start_date="2026-10-05", end_date=None, status="in_progress",
                              lead_user_id=inst["examiners"][0], team_user_ids=list(inst["examiners"]), origin_decision_id=None)
        inst = self.inst[5]
        self.add_activity(inst, 2026, "LIC", activity_type="licensing_application", title="Licensing application: expanded digital lending product",
                          planned_quarter="2026Q4", start_date="2026-11-03", end_date=None, status="in_review",
                          lead_user_id=inst["ao"], team_user_ids=[inst["ao"]], origin_decision_id=None)

    def build_sig_activities(self):
        seg = {"universal_commercial_bank": "corporate and retail", "thrift_bank": "retail and SME", "rural_bank": "farming and rural",
               "cooperative_bank": "member", "digital_bank": "consumer"}
        for num, inst in self.inst.items():
            if num == 1:
                cat = PILOT_SA
            else:
                cat = SA_CATALOGUE[inst["type"]]
                if inst["tier"] == "light":
                    cat = cat[:2]
            for code, name, mat, prof in cat:
                desc = "Working-capital loans to SMEs in Luzon" if (num == 7 and code == "SME") else SA_DESC[prof].format(seg=seg[inst["type"]])
                row = self.ds.add("SignificantActivity", sig_activity_id=f"SA-{num:04d}-{code}", institution_id=inst["id"], name=name,
                                  materiality=mat, description=desc)
                self.sig_acts[num].append((row, prof))

    # ---- Supervisory record: requests, evidence, findings, decisions, corrective actions
    def add_rfi(self, inst, activity_id, item, by, sent, due, status, received=None, channel="email"):
        rid = self.nid("RFI", 5)
        self.ds.add("InformationRequest", rfi_id=rid, institution_id=inst["id"], activity_id=activity_id, item=item,
                    requested_by_user_id=by, sent_at=dt2s(sent), due_at=d2s(due), received_at=dt2s(received), status=status,
                    channel=channel)
        return rid

    def add_evidence(self, inst, rfi_id, etype, title, received, by):
        eid = self.nid("EVD", 5)
        self.ds.add("EvidenceItem", evidence_id=eid, institution_id=inst["id"], rfi_id=rfi_id, evidence_type=etype,
                    title=f"{title} (synthetic)", received_at=dt2s(received), uploaded_by_user_id=by,
                    file_ref=f"placeholder://{eid.lower()}.pdf")
        return eid

    def build_exam_work(self):
        ds = self.ds
        self.findings = defaultdict(list)
        sev_pool = ["low"] * 2 + ["medium"] * 5 + ["high"] * 3 + ["critical"] * 1
        caps = []
        for num, inst in self.inst.items():
            act = self.past_exam[num]
            start, end = date.fromisoformat(act["start_date"]), date.fromisoformat(act["end_date"])
            lead = act["lead_user_id"]
            # pre-examination requests, all answered
            rfi_ev = []
            for item in rng.sample(RFI_ITEMS, 3):
                sent = at(start - timedelta(days=28), 10)
                due = start - timedelta(days=10)
                rec = at(due + timedelta(days=rng.randint(-5, 3)), rng.randint(9, 16))
                rid = self.add_rfi(inst, act["activity_id"], item.format(y=start.year - 1, q=quarter_of(start - timedelta(days=90))),
                                   lead, sent, due, "received", rec, pick(["email", "portal"]))
                for _ in range(rng.choice([1, 2])):
                    rfi_ev.append(self.add_evidence(inst, rid, pick(["document", "data_extract"]), item.split(",")[0], rec, lead))
            # findings
            if num == 7:
                plan = [("SME", "credit", "high", ("Weak monitoring of restructured SME loans", "Restructured loans not re-graded for 2 quarters",
                                                    "Re-grade all restructured SME loans and report monthly"), date(2026, 6, 15)),
                        ("SME", "credit", "high", ("Credit concentration in two provinces not reported to the board",
                                                    "SME exposures concentrated in two provinces were not reported to the board risk committee",
                                                    "Report provincial concentration to the board quarterly and set limits"), date(2026, 6, 10)),
                        ("RET", "operational", "medium", FINDING_TEMPLATES["operational"][0], date(2026, 6, 4))]
            else:
                n = {"full": 4, "standard": 3, "light": 2}[inst["tier"]]
                plan = []
                for _ in range(n):
                    sa, prof = rng.choices(self.sig_acts[num], weights=[r["materiality"] for r, _ in self.sig_acts[num]])[0]
                    rt = rng.choices(RISK_TYPES, weights=PROFILE[prof])[0]
                    plan.append((sa["sig_activity_id"].split("-")[-1], rt, pick(sev_pool), pick(FINDING_TEMPLATES[rt]),
                                 rand_date(start + timedelta(days=5), end)))
            exam_findings = []
            for sa_code, rt, sev, (title, desc, action), ident in plan:
                fid = self.nid("FND", 5)
                produced = self.add_evidence(inst, None, pick(["interview_note", "test_result"]), f"Working paper: {title}", at(ident, 16), lead)
                ev = [produced] + rng.sample(rfi_ev, 1)
                row = ds.add("Finding", finding_id=fid, institution_id=inst["id"], activity_id=act["activity_id"], risk_type=rt,
                             sig_activity_id=f"SA-{num:04d}-{sa_code}", title=title, description=desc, severity=sev, status="final",
                             evidence_ids=ev, identified_by_user_id=pick(act["team_user_ids"]), identified_at=d2s(ident),
                             version=rng.choice([1, 2]))
                self.findings[num].append(row)
                exam_findings.append((row, action))
                self.log(at(ident, 17), row["identified_by_user_id"], "create", "Finding", fid, 1)
            # decisions
            approved = at(end + timedelta(days=rng.randint(21, 35)), 14)
            issued = at(approved.date() + timedelta(days=rng.randint(3, 7)), 10)
            if num == 7:
                approved, issued = datetime(2026, 7, 20, 14, 0), datetime(2026, 7, 25, 10, 0)
            full = act["activity_type"] == "onsite_examination_full"
            doc = ds.add("SupervisoryDecision", sup_decision_id=self.nid("SDC", 5), institution_id=inst["id"],
                         decision_type="roe_transmittal" if full else "letter_of_findings",
                         title=f"Report of examination transmittal, {start.year}" if full else f"Letter of findings: {act['title'].lower()}",
                         rationale="Follows findings " + ", ".join(f["finding_id"] for f, _ in exam_findings),
                         finding_ids=[f["finding_id"] for f, _ in exam_findings], proposed_by_user_id=lead, approved_by_user_id=DIRECTOR,
                         approved_at=dt2s(approved), issued_at=dt2s(issued),
                         issue_channel="hard_copy_letter" if full else pick(["portal", "email"]), status="issued")
            directives = []
            if num == 7:
                f1, f2, f3 = [f for f, _ in exam_findings]
                directives.append(([f1, f2], "Directive to strengthen SME credit monitoring"))
                directives.append(([f3], "Directive to tighten branch cash controls"))
            else:
                serious = [f for f, _ in exam_findings if f["severity"] in ("high", "critical")]
                if serious and (num == 11 or any(f["severity"] == "critical" for f in serious) or rng.random() < 0.5):
                    directives.append((serious, f"Directive to remediate {serious[0]['title'].lower()}"))
            fdec = {}
            for fs, title in directives:
                drow = ds.add("SupervisoryDecision", sup_decision_id=self.nid("SDC", 5), institution_id=inst["id"], decision_type="directive",
                              title=title, rationale="Follows findings " + " and ".join(f["finding_id"] for f in fs),
                              finding_ids=[f["finding_id"] for f in fs], proposed_by_user_id=lead, approved_by_user_id=DIRECTOR,
                              approved_at=dt2s(approved), issued_at=dt2s(issued + timedelta(hours=2)), issue_channel="hard_copy_letter",
                              status="outstanding")
                for f in fs:
                    fdec[f["finding_id"]] = drow
            for drow in [doc] + list({id(v): v for v in fdec.values()}.values()):
                self.log(approved, DIRECTOR, "approve", "SupervisoryDecision", drow["sup_decision_id"], 1,
                         before={"status": "in_approval"}, after={"status": "approved"})
                self.log(datetime.fromisoformat(drow["issued_at"]), lead, "publish", "SupervisoryDecision", drow["sup_decision_id"], 1,
                         after={"status": drow["status"], "issue_channel": drow["issue_channel"]})
            s1_targets = {0: date(2026, 12, 31), 1: date(2027, 3, 31), 2: date(2027, 2, 26)}
            for k, (f, action) in enumerate(exam_findings):
                dec = fdec.get(f["finding_id"], doc)
                target = s1_targets[k] if num == 7 else issued.date() + timedelta(days=rng.randint(90, 200))
                caps.append(dict(inst=inst, finding=f, decision=dec, action=action, target=target, issued=issued))

        # offsite findings (no activity); S8 seeds the W5 review queue
        for num, status, when in ((11, "under_review", date(2026, 11, 24)), (11, "draft", date(2026, 12, 8)),
                                  (2, "final", date(2026, 8, 12)), (13, "final", date(2026, 9, 3)), (18, "final", date(2026, 10, 14))):
            inst = self.inst[num]
            sa, prof = self.sig_acts[num][0]
            rt = "credit"
            title, desc, _ = FINDING_TEMPLATES[rt][0] if num == 11 else pick(FINDING_TEMPLATES[rt])
            fid = self.nid("FND", 5)
            row = ds.add("Finding", finding_id=fid, institution_id=inst["id"], activity_id=None, risk_type=rt,
                         sig_activity_id=sa["sig_activity_id"], title=title + (" (offsite)" if num == 11 else ""), description=desc,
                         severity="high" if num == 11 else pick(["medium", "high"]), status=status, evidence_ids=[],
                         identified_by_user_id=inst["ao"], identified_at=d2s(when), version=1)
            self.findings[num].append(row)
            self.log(at(when, 15), inst["ao"], "create", "Finding", fid, 1)
            if status == "under_review":
                self.log(at(when, 16), inst["ao"], "submit_for_review", "Finding", fid, 1, before={"status": "draft"}, after={"status": "under_review"})

        # corrective action statuses: about 15% overdue overall, S8 has two overdue and one claimed closed
        past = [c for c in caps if c["target"] < self.as_of and c["inst"]["num"] not in (7, 11)]
        n_overdue = max(0, round(0.15 * len(caps)) - 2)
        overdue_set = {id(c) for c in rng.sample(past, min(n_overdue, len(past)))}
        s8 = [c for c in caps if c["inst"]["num"] == 11]
        for k, c in enumerate(caps):
            num = c["inst"]["num"]
            if num == 7:
                c["status"] = "in_progress"
            elif num == 11:
                c["status"] = ["overdue", "overdue", "claimed_closed"][s8.index(c) % 3]
            elif id(c) in overdue_set:
                c["status"] = "overdue"
            elif c["target"] < self.as_of:
                c["status"] = "validated_closed" if rng.random() < 0.85 else "claimed_closed"
            else:
                c["status"] = rng.choices(["in_progress", "open", "claimed_closed", "validated_closed"], [6, 2, 1, 1])[0]
        for c in caps:
            inst, f, st = c["inst"], c["finding"], c["status"]
            cid = self.nid("CAP", 5)
            closure, vby, vat = [], None, None
            last = rand_dt(c["issued"] + timedelta(days=7), min(self.now - timedelta(hours=2), at(c["target"], 17)))
            if st in ("claimed_closed", "validated_closed"):
                claimed = rand_dt(c["issued"] + timedelta(days=30), min(self.now - timedelta(days=3), at(c["target"] + timedelta(days=10), 17)))
                closure = [self.add_evidence(inst, None, "bank_response", f"Bank closure report: {f['title']}", claimed, inst["ao"])]
                last = claimed
                if st == "validated_closed":
                    vby, vat = inst["ao"], rand_dt(claimed + timedelta(days=2), min(self.now - timedelta(hours=1), claimed + timedelta(days=30)))
                    self.log(vat, vby, "approve", "CorrectiveAction", cid, after={"status": "validated_closed"})
                else:
                    self.log(claimed, inst["ao"], "update", "CorrectiveAction", cid, before={"status": "in_progress"}, after={"status": "claimed_closed"})
            if num == 7 and c["target"] == date(2026, 12, 31):
                last = datetime(2026, 11, 30, 9, 0)
            self.ds.add("CorrectiveAction", cap_item_id=cid, institution_id=inst["id"], sup_decision_id=c["decision"]["sup_decision_id"],
                        finding_id=f["finding_id"], action=c["action"], target_date=d2s(c["target"]), status=st,
                        last_update_at=dt2s(last), closure_evidence_ids=closure, validated_by_user_id=vby, validated_at=dt2s(vat))
            c["cap_status"] = st
        # roll statuses back up to findings and decisions
        by_dec = defaultdict(list)
        for c in caps:
            by_dec[c["decision"]["sup_decision_id"]].append(c["cap_status"])
            c["finding"]["status"] = "closed" if c["cap_status"] == "validated_closed" else "communicated"
        for did, statuses in by_dec.items():
            row = ds.get("SupervisoryDecision", did)
            if all(s == "validated_closed" for s in statuses):
                row["status"] = "closed"
            elif row["decision_type"] != "directive":
                row["status"] = "issued"
        self.caps = caps
        # decisions still in the W6 approval queue
        ds.add("SupervisoryDecision", sup_decision_id=self.nid("SDC", 5), institution_id="INS-0011", decision_type="enhanced_monitoring_notice",
               title="Enhanced monitoring notice: restructured loans", rationale="Overdue corrective actions and rising restructured loans",
               finding_ids=[f["finding_id"] for f in self.findings[11] if f["status"] == "communicated"][:2],
               proposed_by_user_id="USR-LSANTOS", approved_by_user_id=None, approved_at=None, issued_at=None, issue_channel=None,
               status="in_approval")
        ds.add("SupervisoryDecision", sup_decision_id=self.nid("SDC", 5), institution_id="INS-0002", decision_type="sanction",
               title="Monetary penalty for late prudential reports", rationale="Repeated late submission of monthly prudential reports in 2026",
               finding_ids=[], proposed_by_user_id="USR-VRAMOS", approved_by_user_id=None, approved_at=None, issued_at=None,
               issue_channel=None, status="draft")
        # pre-examination requests for examinations planned next quarter
        for num, acts in self.activities.items():
            for a in acts:
                if a["status"] == "planned" and a["planned_quarter"] == "2027Q1":
                    inst = self.inst[num]
                    for item in rng.sample(RFI_ITEMS, 2):
                        sent = rand_dt(datetime(2026, 12, 1, 9), datetime(2026, 12, 11, 16))
                        if rng.random() < 0.4:
                            self.add_rfi(inst, a["activity_id"], item.format(y=2026, q="2026Q3"), a["lead_user_id"], None, date(2027, 1, 8), "draft")
                        else:
                            self.add_rfi(inst, a["activity_id"], item.format(y=2026, q="2026Q3"), a["lead_user_id"], sent,
                                         sent.date() + timedelta(days=21), "sent")

    # ---- Signals and the escalation register
    def build_signals(self):
        cands = []
        cutoff = datetime(2025, 7, 1)
        s1_entries = {("NPL_RATIO", self.quarters[-1]), ("STAGE2_SHARE", self.quarters[-2]), ("LOAN_GROWTH_YOY", self.quarters[-2])}
        for (num, code), items in self.vals.items():
            if num == 1:
                continue
            ind = self.ind[code]
            prev = None
            for row, comp, d in items:
                st = row["threshold_status"]
                if st == "breach" and prev != "breach" and comp >= cutoff and (num != 7 or (code, d) in s1_entries):
                    cands.append(self.threshold_signal(num, ind, row, comp, d))
                prev = st
        # scenario timing and statuses
        for s in cands:
            key = (s["num"], s["code"], s["period"])
            if key == (7, "NPL_RATIO", self.quarters[-1]):
                s.update(detected=datetime(2026, 12, 11, 7, 0), force="new")
            elif s["num"] == 7:
                s["force"] = "decided"
                s["decision"] = ("deep_dive", "Stage 2 rise concentrated in the SME book; deep dive on SME staging ahead of the 2027 examination") \
                    if s["code"] == "STAGE2_SHARE" else ("enhanced_monitoring", "Growth driven by new SME lending targets; monitor quarterly against the capital plan")
            elif key == (2, "LATE_SUBMISSION_DAYS", date(2026, 10, 31)):
                s["force"] = "escalated"
            elif key == (15, "LIQ_ASSETS_DEPOSITS", date(2026, 11, 30)):
                s.update(detected=datetime(2026, 12, 8, 7, 0), force="in_review")
        for need in ((2, "LATE_SUBMISSION_DAYS"), (15, "LIQ_ASSETS_DEPOSITS"), (7, "NPL_RATIO")):
            if not any(s["num"] == need[0] and s["code"] == need[1] and s.get("force") for s in cands):
                raise RuntimeError(f"scenario signal missing for {need}")

        # IDEA atypical movements
        idea_banks = [(7, "FRP", self.quarters[-1], "Other assets", 3.4, datetime(2026, 12, 13, 7, 0), "new"),
                      (8, "MPR", self.months[-1], "Due from other banks", 3.1, datetime(2026, 12, 13, 7, 0), "new")]
        for num in rng.sample([2, 3, 5, 6, 10, 12, 13, 15, 16, 20], 8):
            report, pend = pick([("MPR", self.months[-1])] * 3 + [("FRP", self.quarters[-1]), ("MPR", self.months[-2])])
            pub = self.subs.get((num, report, pend), {}).get("published_at")
            if not pub:
                continue
            det = at((datetime.fromisoformat(pub) + timedelta(days=rng.randint(1, 3))).date(), 7)
            if det > self.now:
                continue                                  # IDEA has not run on this report yet
            idea_banks.append((num, report, pend, pick(IDEA_ACCOUNTS), round(rng.uniform(2.8, 4.5), 1), det, None))
        for num, report, pend, account, z, det, force in idea_banks:
            sub = self.subs[(num, report, pend)]
            move = round(rng.uniform(60, 240)) if num != 7 else 214
            cands.append(dict(num=num, source="idea", type="atypical_movement", code=None, period=pend, title=f"Atypical movement in {account}",
                              detail=f"{account} moved {move}% against the previous period (z-score {z})", severity="medium",
                              value_id=None, threshold_id=None, news_ids=None, submission_id=sub["submission_id"],
                              payload={"account": account, "zscore": z, "report": report, "period": period_label(
                                  "quarterly" if report == "FRP" else "monthly", pend)},
                              detected=det, decide_by=det.date() + timedelta(days=5), force=force,
                              source_label="IDEA", source_date=pend))
        # SFI Pulse negative-news clusters
        for cluster, num in self.news_clusters.items():
            news = self.news_by_cluster[cluster]
            last = max(it["when"] for _, it in news)
            det = {"S1": datetime(2026, 12, 12, 7, 0), "S3": datetime(2026, 12, 12, 7, 0)}.get(cluster) or at(last.date() + timedelta(days=1), 7)
            avg = sum(it["sentiment"] for _, it in news) / len(news)
            topic = {"S1": "branch closures", "S3": "withdrawal delays"}.get(cluster, news[0][1]["risk_type"].replace("_", " "))
            cands.append(dict(num=num, source="sfi_pulse", type="negative_news", code=None, period=last.date(),
                              title=f"SFI Pulse: {len(news)} negative news items on {topic}", detail=news[0][1]["headline"],
                              severity="high" if avg < -0.65 else "medium", value_id=None, threshold_id=None,
                              news_ids=[n for n, _ in news], submission_id=None, payload={"avg_sentiment": round(avg, 2), "items": len(news)},
                              detected=det, decide_by=det.date() + timedelta(days=5),
                              force={"S1": "new", "S3": "in_review"}.get(cluster), source_label="SFI Pulse", source_date=last.date()))
        # manual signals raised by supervisors
        for num, title in zip(rng.sample([3, 5, 10, 12, 16, 20], 4),
                              ["Bank disclosed resignation of two independent directors", "Bank reported a fraud loss in a provincial branch",
                               "Bank notified planned merger talks with another bank", "Bank's external auditor flagged a going-concern review of a large borrower"]):
            det = rand_dt(datetime(2026, 10, 15, 9), datetime(2026, 12, 11, 17))
            cands.append(dict(num=num, source="supervisor_manual", type="other", code=None, period=det.date(), title=title,
                              detail="Raised by the account officer from a call with the bank", severity=pick(["low", "medium"]),
                              value_id=None, threshold_id=None, news_ids=None, submission_id=None, payload=None, detected=det,
                              decide_by=det.date() + timedelta(days=5), force=None, source_label="Supervisor", source_date=det.date()))

        cands.sort(key=lambda s: (s["detected"], s["num"]))
        self.assign_statuses(cands)
        self.signals = []
        for s in cands:
            status = s["status"]
            inst = self.inst[s["num"]]
            sid = self.nid("SIG", 5)
            row = self.ds.add("Signal", signal_id=sid, institution_id=inst["id"], source=s["source"], signal_type=s["type"], title=s["title"],
                              detail=s["detail"], severity=s["severity"], indicator_value_id=s["value_id"], threshold_id=s["threshold_id"],
                              news_ids=s["news_ids"], submission_id=s["submission_id"], source_payload=s["payload"],
                              detected_at=dt2s(s["detected"]), status=status, assigned_to_user_id=inst["ao"], decide_by=d2s(s["decide_by"]))
            s["row"] = row
            self.signals.append(s)
            self.log(s["detected"], None, "create", "Signal", sid, 1, after={"status": "new"}, actor_type="system")
            if status in ("decided", "escalated"):
                self.decide(s)
            elif status == "in_review":
                self.log(rand_dt(s["detected"] + timedelta(hours=1), self.now - timedelta(minutes=30)), inst["ao"], "update", "Signal",
                         sid, 1, before={"status": "new"}, after={"status": "in_review"})

    def threshold_signal(self, num, ind, row, comp, d):
        code = ind["code"]
        rule = self.ds.get("ThresholdRule", row["threshold_id"])
        v, b, w = row["value"], rule["breach_value"], rule["watch_value"]
        over = abs(v - b) / max(abs(b - w), 1e-9)
        scope = f"Sub Sector {rule['scope_value']}" if rule["scope"] == "sub_sector" else "all-bank"
        label = period_label(ind["frequency"], d)
        sev = "critical" if over > 1.5 else "high" if (ind["is_core"] or over > 0.5) else "medium"
        src, typ = "threshold", "threshold_breach"
        title = f"{ind['name']} {'below' if ind['direction'] == 'lower_is_worse' else 'above'} threshold"
        detail = f"{fmt_value(v, ind['unit'])} against {fmt_value(b, ind['unit'])} ({scope} rule v{rule['version']})"
        sub_id = None
        if code == "LATE_SUBMISSION_DAYS":
            src, typ, title = "compliance_monitoring", "late_submission", "Prudential report late"
            detail = f"Monthly prudential report for {label} received {v} days after the deadline"
            sev, sub_id = "high", row["submission_id"]
        elif code == "RESERVE_DEFICIENCY":
            src, typ, title, sev = "compliance_monitoring", "reserve_deficiency", "Reserve deficiency", "medium"
            detail = f"{v} reserve deficiency days in {label}"
        det = at(comp.date() + timedelta(days=1), 7)
        return dict(num=num, source=src, type=typ, code=code, period=d, title=title, detail=detail, severity=sev,
                    value_id=row["value_id"], threshold_id=rule["threshold_id"], news_ids=None, submission_id=sub_id,
                    payload=None, detected=det, decide_by=det.date() + timedelta(days=rule["decide_within_days"] or 5),
                    action=rule["action_on_breach"], source_label=ind["source_system"], source_date=d)

    @staticmethod
    def assign_statuses(cands):
        """Volumes target: about 40% decided, 25% in review, 25% new, 10% escalated.
        Scenario signals keep their status; the newest of the rest are still open."""
        n = len(cands)
        quota = {"new": round(0.25 * n), "in_review": round(0.25 * n), "escalated": round(0.10 * n)}
        for s in cands:
            if s.get("force"):
                s["status"] = s["force"]
                if s["force"] in quota:
                    quota[s["force"]] -= 1
        rest = sorted((s for s in cands if not s.get("force")), key=lambda s: s["detected"], reverse=True)
        k = 0
        for status in ("new", "in_review"):
            for s in rest[k:k + max(0, quota[status])]:
                s["status"] = status
            k += max(0, quota[status])
        closed = rest[k:]
        esc = {id(s) for s in rng.sample(closed, min(len(closed), max(0, quota["escalated"])))}
        for s in closed:
            s["status"] = "escalated" if id(s) in esc else "decided"

    def decide(self, s):
        row, inst = s["row"], self.inst[s["num"]]
        status = row["status"]
        if status == "escalated":
            dtype, by = "escalate_to_rmod", inst["chief"]
            reason = pick(DECISION_REASONS[dtype])
            if s["num"] == 2:
                reason = "Monthly report 5 days late after earlier late filings; referred to RMOD for enforcement review"
        elif "decision" in s:
            (dtype, reason), by = s["decision"], inst["ao"]
        else:
            by = inst["ao"]
            if s["source"] == "threshold":
                act = s["action"]
                dtype = rng.choices([act, "dismiss", "log_event"], [7, 2, 1])[0]
                if act == "deep_dive" and s["detected"] > datetime(2026, 6, 1) and rng.random() < 0.3:
                    dtype = "propose_examination"
            elif s["source"] == "idea":
                dtype = rng.choices(["dismiss", "request_to_bank", "log_event"], [5, 3, 2])[0]
            elif s["source"] == "sfi_pulse":
                dtype = rng.choices(["log_event", "enhanced_monitoring", "dismiss"], [5, 3, 2])[0]
            elif s["source"] == "compliance_monitoring":
                dtype = rng.choices(["request_to_bank", "log_event"], [6, 4])[0]
            else:
                dtype = "log_event"
            reason = pick(DECISION_REASONS[dtype])
        window = max(1, (date.fromisoformat(row["decide_by"]) - s["detected"].date()).days + 2)
        decided = rand_dt(s["detected"] + timedelta(hours=3), min(self.now - timedelta(hours=1), s["detected"] + timedelta(days=window)))
        follow = None
        if dtype in ("enhanced_monitoring", "request_to_bank", "deep_dive"):
            follow = decided.date() + timedelta(days=rng.randint(30, 60))
        did = self.nid("DEC", 5)
        activity_id = tickler_id = None
        if dtype == "propose_examination":
            q = quarter_of(max(decided.date() + timedelta(days=150), date(2027, 1, 1)))
            a = self.add_activity(inst, int(q[:4]), "EX", activity_type="onsite_examination_targeted",
                                  title=f"Targeted examination: {self.ind[s['code']]['risk_area']} risk", planned_quarter=q, start_date=None,
                                  end_date=None, status="planned", lead_user_id=inst["examiners"][0], team_user_ids=list(inst["examiners"]),
                                  origin_decision_id=did)
            activity_id = a["activity_id"]
            self.log(decided + timedelta(minutes=2), by, "create", "SupervisoryActivity", activity_id, after={"status": "planned"})
        elif dtype == "log_event":
            tickler_id = self.nid("TIC", 5)
            self.ds.add("TicklerEntry", entry_id=tickler_id, institution_id=inst["id"], entry_date=d2s(decided.date()),
                        category="news" if s["source"] == "sfi_pulse" else "other", text=f"Logged from signal: {row['title']}",
                        author_user_id=by, source_ref=row["signal_id"])
        elif dtype == "request_to_bank":
            sent = decided + timedelta(days=1)
            due = sent.date() + timedelta(days=10)
            if due < self.as_of:
                if rng.random() < 0.75:
                    rec = rand_dt(sent + timedelta(days=3), min(self.now - timedelta(hours=2), at(due + timedelta(days=5), 17)))
                    rid = self.add_rfi(inst, None, f"Explanation and supporting data: {row['title'].lower()}", by, sent, due, "received", rec)
                    self.add_evidence(inst, rid, "bank_response", f"Bank explanation: {row['title']}", rec, by)
                else:
                    self.add_rfi(inst, None, f"Explanation and supporting data: {row['title'].lower()}", by, sent, due, "overdue")
            else:
                self.add_rfi(inst, None, f"Explanation and supporting data: {row['title'].lower()}", by, sent, due,
                             "partially_received" if rng.random() < 0.3 else "sent")
        self.ds.add("SignalDecision", decision_id=did, signal_id=row["signal_id"], decision_type=dtype, reason=reason, decided_by_user_id=by,
                    decided_at=dt2s(decided), follow_up_due=d2s(follow), activity_id=activity_id, tickler_entry_id=tickler_id)
        self.log(decided, by, "decide", "Signal", row["signal_id"], 1, before={"status": "new"}, after={"status": status, "decision": dtype},
                 reason=reason)

    # ---- Tickler (account officer's diary)
    def build_tickler(self):
        for num, inst in self.inst.items():
            entries = []
            if num == 7:
                entries = [(date(2026, 12, 10), "board_and_management", "Board approved new SME lending targets"),
                           (date(2026, 12, 3), "news", "Branch closures announced in two provinces")]
            for _ in range(rng.randint(6, 8)):
                cat = rng.choices(list(TICKLER_TEXT), [3, 2, 2, 1, 3, 1])[0]
                entries.append((rand_date(date(2026, 1, 5), date(2026, 11, 30)), cat, pick(TICKLER_TEXT[cat])))
            for d, cat, text in sorted(entries):
                tid = self.nid("TIC", 5)
                self.ds.add("TicklerEntry", entry_id=tid, institution_id=inst["id"], entry_date=d2s(d), category=cat, text=text,
                            author_user_id=inst["ao"], source_ref=None)
                if d >= date(2026, 10, 1):
                    self.log(at(d, 16, 30), inst["ao"], "create", "TicklerEntry", tid, after={"category": cat})

    # ---- RAM: risk assessments, cells, institutional support
    def support_score(self, row):
        if not row:
            return 2
        ind = self.ind[row["indicator_id"][4:].rsplit("-v", 1)[0]]
        st, v, w = row["threshold_status"], row["value"], ind["watch_value"]
        if st == "breach":
            return 4
        if st == "watch":
            return 3
        strong = v >= w * 1.1 if ind["direction"] == "lower_is_worse" else v <= w * 0.8
        return 1 if strong else 2

    def build_rams(self):
        ds = self.ds
        statuses = {1: "approved", 7: "draft", 11: "in_review"}
        self.rams = {}
        for num, inst in self.inst.items():
            r = inst["r"]
            status = statuses.get(num) or rng.choices(["draft", "in_review", "approved", "final"], [35, 25, 30, 10])[0]
            version = 3 if num == 7 else (rng.randint(1, 3) if status == "draft" else rng.randint(2, 4))
            exam_year = date.fromisoformat(self.past_exam[num]["start_date"]).year
            atype = ("semestral_rar" if inst["tier"] == "light" else "continuing_offsite" if num == 7
                     else "onsite_examination" if exam_year == 2026 else "continuing_offsite")
            ram_id = f"RAM-{num:04d}-2026"
            submitted = approved = None
            if status != "draft":
                submitted = rand_dt(datetime(2026, 10, 1, 9), datetime(2026, 12, 10, 17))
                if num == 11:
                    submitted = datetime(2026, 12, 12, 16, 0)
            if status in ("approved", "final"):
                approved = rand_dt(submitted + timedelta(days=1), min(self.now - timedelta(hours=1), submitted + timedelta(days=12)))
            prepared = inst["ao"]
            # cells
            npl, stg2 = self.latest.get((num, "NPL_RATIO")), self.latest.get((num, "STAGE2_SHARE"))
            act_net = []
            s1 = {"RET": ("moderate", "low", "moderate"), "SME": ("high", "low", "moderate"),
                  "TRY": ("low", "moderate", "low"), "DEP": ("low", "low", "moderate")}
            for sa, prof in self.sig_acts[num]:
                sa_code = sa["sig_activity_id"].split("-")[-1]
                nets = []
                for k, rt in enumerate(RISK_TYPES):
                    cid = f"CELL-{num:04d}-{sa_code}-{RT_CODE[rt]}"
                    in_scope = not (inst["tier"] == "light" and rt in ("market", "conduct"))
                    inh = qrm = net = None
                    links = []
                    if not in_scope:
                        rationale = "Out of scope this cycle under the light proportionality tier"
                    elif status == "draft" and num != 7 and rng.random() < 0.25:
                        rationale = "Not yet assessed this cycle"
                    else:
                        if num == 7:
                            target = s1[sa_code][k] if k < 3 else "low"
                            i_s, q_s = INH.index(target), 1
                        else:
                            i_s = int(clamp(PROFILE[prof][k] - 1 + round(rng.gauss(0, 0.6) + r - 0.3), 0, 3))
                            q_s = int(clamp(round(0.6 + 2 * r + rng.gauss(0, 0.6)), 0, 3))
                        inh, qrm = INH[i_s], QRM[q_s]
                        n_s = NET_MATRIX[i_s][q_s]
                        net = INH[n_s]
                        nets.append(n_s)
                        rationale = f"{inh.replace('_', ' ').capitalize()} inherent {RT_NAME[rt]} risk in {sa['name'].lower()}; risk management {qrm.replace('_', ' ')}"
                        if rt == "credit" and prof in ("lending", "digital_lending") and npl:
                            links = [npl["value_id"]] + ([stg2["value_id"]] if stg2 else [])
                            rationale += f"; NPL ratio {fmt_value(npl['value'], '%')}" + (f", stage 2 {fmt_value(stg2['value'], '%')}" if stg2 else "")
                        if num == 7 and sa_code == "SME" and rt == "credit":
                            rationale = "Stage 2 share 21% and rising; concentration in two provinces"
                    fnd = [f["finding_id"] for f in self.findings[num] if f["sig_activity_id"] == sa["sig_activity_id"] and f["risk_type"] == rt]
                    upd = datetime(2026, 12, 11, 17, 5) if num == 7 else (submitted or self.now) - timedelta(hours=rng.randint(2, 200))
                    ds.add("RAMCell", cell_id=cid, ram_id=ram_id, sig_activity_id=sa["sig_activity_id"], risk_type=rt, inherent_risk=inh,
                           risk_management=qrm, net_risk=net, rationale=rationale + ("." if not rationale.endswith(".") else ""),
                           linked_value_ids=links, linked_finding_ids=fnd, is_in_scope_this_cycle=in_scope,
                           updated_by_user_id=prepared, updated_at=dt2s(upd))
                    if num == 7 and net:
                        self.log(upd - timedelta(minutes=rng.randint(0, 600)), prepared, "update", "RAMCell", cid, version,
                                 after={"inherent_risk": inh, "risk_management": qrm, "net_risk": net})
                if nets:
                    act_net.append((max(nets), sa["materiality"]))
            overall = None
            if act_net:
                overall = round_tie_better(sum((n + 1) * m for n, m in act_net) / sum(m for _, m in act_net)) - 1
            # institutional support
            sup_scores = []
            liq_code = "LCR" if (num, "LCR") in self.latest else "LIQ_ASSETS_DEPOSITS"
            for comp, code, label in (("capital", "CAR", "CAP"), ("liquidity", liq_code, "LIQ"), ("earnings", "ROA", "EARN"), ("governance", None, "GOV")):
                if code:
                    vrow = self.latest.get((num, code))
                    sc = self.support_score(vrow)
                    ind = self.ind[code]
                    rat = f"{ind['name']} {fmt_value(vrow['value'], ind['unit'])}, {vrow['threshold_status'].replace('_', ' ')}"
                    rat += "; comfortable margin above the watch level" if sc == 1 else ""
                    links = [vrow["value_id"]]
                else:
                    sc = 1 if num in (1, 7) else int(clamp(round(1.5 + 2 * r + rng.gauss(0, 0.5)), 1, 4))
                    rat = {1: "Experienced board; independent risk and audit functions", 2: "Board oversight adequate; some committee gaps",
                           3: "Board relies heavily on management; weak challenge", 4: "Significant governance weaknesses"}[sc]
                    links = []
                if num == 7 and comp == "capital":
                    rat = "CAR 14.2%, well above buffer; stable trend"
                sup_scores.append(sc)
                ds.add("SupportAssessment", support_id=f"SUP-{num:04d}-2026-{label}", ram_id=ram_id, component=comp,
                       rating=SUPPORT[sc - 1], rationale=rat, linked_value_ids=links)
            support = round_tie_better(sum(sup_scores) / 4) - 1
            composite = COMPOSITE[COMPOSITE_MATRIX[overall][support]] if overall is not None else None
            row = ds.add("RiskAssessment", ram_id=ram_id, institution_id=inst["id"], cycle="2026", assessment_type=atype, status=status,
                         version=version, prepared_by_user_id=prepared, overall_net_risk=INH[overall] if overall is not None else None,
                         institutional_support=SUPPORT[support], composite_calculated=composite, composite_final=composite,
                         impact_rating_id=f"IMP-{num:04d}-2026", submitted_for_review_at=dt2s(submitted), approved_at=dt2s(approved))
            final_at = min(approved + timedelta(hours=20), self.now - timedelta(minutes=10)) if status == "final" else None
            self.rams[num] = dict(row=row, submitted=submitted, approved=approved, final=final_at)
            if submitted:
                self.log(submitted, prepared, "submit_for_review", "RiskAssessment", ram_id, version, before={"status": "draft"},
                         after={"status": "in_review"})
            if approved:
                self.log(approved, inst["chief"], "approve", "RiskAssessment", ram_id, version, before={"status": "in_review"},
                         after={"status": "approved"})
            if status == "final":
                self.log(final_at, DIRECTOR, "approve", "RiskAssessment", ram_id, version,
                         before={"status": "approved"}, after={"status": "final"})

    def build_overrides(self):
        ds = self.ds
        self.overrides = []
        # S8: pending override waiting for Teresa
        ram = self.rams[11]["row"]
        cells = [c for c in ds.rows["RAMCell"] if c["ram_id"] == ram["ram_id"] and c["risk_type"] == "credit" and c["net_risk"] in INH[:3]]
        cell = cells[0]
        sigs = [s["row"]["signal_id"] for s in self.signals if s["num"] == 11][:2]
        fnds = [f["finding_id"] for f in self.findings[11] if f["activity_id"] is None][:1]
        self.add_override(ram, "ram_cell", cell["cell_id"], cell["net_risk"], "SAFr QIT, 30 Sep 2026", INH[INH.index(cell["net_risk"]) + 1],
                          "Restructured loans rising faster than the stage 2 share shows; the ratio-based rating understates the risk",
                          sigs + fnds, "USR-LSANTOS", datetime(2026, 12, 12, 15, 30), "USR-TVILLANUEVA", "pending", None, None)
        # history on other RAMs
        pool = [n for n, v in self.rams.items() if v["row"]["status"] in ("approved", "final") and n not in (1, 7, 11)]
        kinds = ["ram_cell"] * 5 + ["support_component"] * 2 + ["composite"]
        for num, kind in zip(rng.sample(pool, min(len(pool), len(kinds))), kinds):
            info = self.rams[num]
            ram = info["row"]
            inst = self.inst[num]
            proposed_at = info["submitted"] - timedelta(hours=rng.randint(4, 30))
            decided = rand_dt(info["submitted"] + timedelta(hours=1), info["approved"] - timedelta(minutes=30))
            status = "approved" if rng.random() < 0.7 else "rejected"
            if kind == "ram_cell":
                cands = [c for c in ds.rows["RAMCell"] if c["ram_id"] == ram["ram_id"] and c["net_risk"] in INH[:3]]
                if not cands:
                    continue
                c = pick(cands)
                target, base, prop = c["cell_id"], c["net_risk"], INH[INH.index(c["net_risk"]) + 1]
                src, reason = "SAFr QIT, 30 Sep 2026", "Exposure growth since the reporting date not yet in the ratios"
            elif kind == "support_component":
                s = pick([s for s in ds.rows["SupportAssessment"] if s["ram_id"] == ram["ram_id"]])
                target, base = s["support_id"], s["rating"]
                prop = SUPPORT[min(3, SUPPORT.index(base) + 1)] if base != "weak" else "needs_improvement"
                src, reason = f"Calculated from {s['component']} indicators, 30 Sep 2026", "Indicators lag a known change in the bank's position"
            else:
                if not ram["composite_calculated"]:
                    continue
                target, base = ram["ram_id"], ram["composite_calculated"]
                prop = COMPOSITE[min(3, COMPOSITE.index(base) + 1)]
                src, reason = f"Calculated composite, RAM v{ram['version']}", "Governance concerns from the examination not reflected in the calculation"
                if status == "approved":
                    ram["composite_final"] = prop
            comment = "Agreed; evidence supports the overlay" if status == "approved" else "Evidence does not support a change; keep the calculated rating"
            ev = [s["row"]["signal_id"] for s in self.signals if s["num"] == num][:1] + [f["finding_id"] for f in self.findings[num]][:1]
            self.add_override(ram, kind, target, base, src, prop, reason, ev, inst["ao"], proposed_at, inst["chief"], status, decided, comment)

    def add_override(self, ram, kind, target, base, src, prop, reason, ev, by, when, approver, status, decided, comment):
        oid = self.nid("OVR", 4)
        self.ds.add("Override", override_id=oid, ram_id=ram["ram_id"], target_type=kind, target_id=target, baseline_rating=base,
                    baseline_source=src, proposed_rating=prop, reason=reason, evidence_refs=ev, proposed_by_user_id=by,
                    proposed_at=dt2s(when), approver_user_id=approver, approval_status=status, decided_at=dt2s(decided),
                    approver_comment=comment)
        self.overrides.append(dict(id=oid, ram=ram, by=by, when=when, approver=approver, status=status, decided=decided))
        self.log(when, by, "override", "Override", oid, 1, before={"rating": base}, after={"rating": prop}, reason=reason)
        if decided:
            self.log(decided, approver, "approve" if status == "approved" else "reject", "Override", oid, 1,
                     before={"approval_status": "pending"}, after={"approval_status": status}, reason=comment)

    # ---- Review and approval routes
    def build_reviews(self):
        tasks = []

        def task(obj_type, obj_id, ver, step, reviewer, status, assigned, completed=None, comment=None):
            tasks.append(dict(object_type=obj_type, object_id=obj_id, object_version=ver, step=step, reviewer_user_id=reviewer, status=status,
                              assigned=assigned, due=assigned + timedelta(days=3), completed=completed, comment=comment))

        for num, info in self.rams.items():
            ram, inst = info["row"], self.inst[num]
            if ram["status"] == "in_review":
                task("risk_assessment", ram["ram_id"], ram["version"], "division_chief", inst["chief"], "pending", info["submitted"])
            elif ram["status"] in ("approved", "final"):
                task("risk_assessment", ram["ram_id"], ram["version"], "division_chief", inst["chief"], "approved", info["submitted"], info["approved"])
                if ram["status"] == "final":
                    task("risk_assessment", ram["ram_id"], ram["version"], "director", DIRECTOR, "approved", info["approved"],
                         info["final"])
        for o in self.overrides:
            task("override", o["id"], o["ram"]["version"], "division_chief", o["approver"], o["status"], o["when"], o["decided"])
        for num, fs in self.findings.items():
            for f in fs:
                if f["status"] == "under_review":
                    task("finding", f["finding_id"], f["version"], "division_chief", self.inst[num]["chief"], "pending",
                         at(date.fromisoformat(f["identified_at"]), 16))
        for d in self.ds.rows["SupervisoryDecision"]:
            if d["approved_at"]:
                appr = datetime.fromisoformat(d["approved_at"])
                task("supervisory_decision", d["sup_decision_id"], 1, "director", DIRECTOR, "approved", appr - timedelta(days=4), appr)
            elif d["status"] == "in_approval":
                task("supervisory_decision", d["sup_decision_id"], 1, "director", DIRECTOR, "pending", datetime(2026, 12, 10, 11, 0))
        for num, act in self.past_exam.items():
            if act["start_date"] >= "2026-01-01":
                end = at(date.fromisoformat(act["end_date"]) + timedelta(days=10), 10)
                task("report_of_examination", act["activity_id"], 1, "director", DIRECTOR, "approved", end, end + timedelta(days=6))
        for r in self.ds.rows["ThresholdRule"]:
            if r["scope"] == "sub_sector":
                task("threshold_rule", r["threshold_id"], r["version"], "safr_twg", "USR-SAFRTWG", "approved",
                     datetime(2026, 6, 16, 10, 0), datetime(2026, 6, 24, 15, 0))
            elif r["status"] == "in_approval":
                task("threshold_rule", r["threshold_id"], r["version"], "safr_twg", "USR-SAFRTWG", "pending", datetime(2026, 12, 1, 10, 0))
        task("indicator_definition", "IND-NPL_RATIO-v2", 2, "dsa_owner", "USR-PREYES", "pending", datetime(2026, 11, 26, 14, 30))
        tasks.sort(key=lambda t: t["assigned"])
        for t in tasks:
            rid = self.nid("REV", 5)
            self.ds.add("ReviewTask", review_id=rid, object_type=t["object_type"], object_id=t["object_id"], object_version=t["object_version"],
                        step=t["step"], reviewer_user_id=t["reviewer_user_id"], status=t["status"], assigned_at=dt2s(t["assigned"]),
                        due_at=dt2s(t["due"]), completed_at=dt2s(t["completed"]), comment=t["comment"])

    # ---- AI-drafted weekly summaries (W8)
    def build_ai_summaries(self):
        # W50 is this morning's batch (S1-S5 banks); W49 is last week's, already reviewed
        self.ai_week(date(2026, 12, 7), date(2026, 12, 13), datetime(2026, 12, 14, 7, 10), "W50",
                     {7: "draft_unreviewed", 8: "draft_unreviewed", 9: "approved", 15: "edited_and_approved"}, "rejected", 5)
        self.ai_week(date(2026, 11, 30), date(2026, 12, 6), datetime(2026, 12, 7, 7, 10), "W49", {}, None, 4)

    def ai_week(self, start, end, gen, wk, plan, default_status, limit):
        week = [s for s in self.signals if start <= s["detected"].date() <= end]
        by_inst = defaultdict(list)
        for s in week:
            by_inst[s["num"]].append(s)
        order = list(plan) + [n for n in sorted(by_inst) if n not in plan]
        chosen = [n for n in order if n in by_inst][:limit]
        for j, num in enumerate(chosen):
            inst = self.inst[num]
            status = plan.get(num) or default_status or ["approved", "edited_and_approved", "approved", "rejected"][j % 4]
            sid = f"AIS-{num:04d}-2026{wk}"
            top = by_inst[num][0]
            step = {"threshold": "Enhanced monitoring on {a}; confirm with the account officer",
                    "idea": "Ask the bank to explain the movement before the next quarterly review",
                    "sfi_pulse": "Log the news in the tickler and check branch-level deposit flows",
                    "compliance_monitoring": "Follow up the late report with the bank's compliance officer",
                    "supervisor_manual": "Discuss at the next prudential meeting"}[top["source"]]
            step = step.format(a=self.ind[top["code"]]["risk_area"] if top.get("code") else "the flagged area")
            reviewed = by = reason = edited = None
            if status != "draft_unreviewed":
                by, reviewed = inst["ao"], at(gen.date(), 8, rng.randint(15, 55))
            if status == "rejected":
                reason = "Summary overstates the issue; the bank already explained the movement"
            if status == "edited_and_approved":
                edited = ("Liquid assets to deposits fell for a third quarter and is now below the threshold. Request a funding plan from the bank this week."
                          if num == 15 else f"{top['row']['title']}. Keep under review; no action beyond the recorded decision.")
            self.ds.add("AISummary", summary_id=sid, institution_id=inst["id"], period_start=d2s(start), period_end=d2s(end),
                        generated_at=dt2s(gen), model_id="sandbox-llm (name TBC)", prompt_version="w8-v0.3", suggested_next_step=step,
                        status=status, reviewed_by_user_id=by, reviewed_at=dt2s(reviewed), review_reason=reason, edited_text=edited)
            self.log(gen, None, "generate", "AISummary", sid, 1, after={"status": "draft_unreviewed"}, actor_type="ai")
            if reviewed:
                self.log(reviewed, by, "reject" if status == "rejected" else "approve", "AISummary", sid, 1,
                         before={"status": "draft_unreviewed"}, after={"status": status}, reason=reason)
            for k, s in enumerate(by_inst[num], 1):
                self.ds.add("AISummaryItem", item_id=f"AISI-{num:04d}-{wk}-{k}", summary_id=sid, order=k,
                            text=f"{s['row']['title']} ({s['row']['detail']})", signal_id=s["row"]["signal_id"],
                            source_label=s["source_label"], source_date=d2s(s["source_date"]))

    def finish_institutions(self):
        for num, inst in self.inst.items():
            planned = sorted(a["planned_quarter"] for a in self.activities[num]
                             if a["status"] == "planned" and a["activity_type"].startswith("onsite_examination"))
            self.ds.get("Institution", inst["id"])["next_exam_quarter"] = planned[0] if planned else None

    def build_audit(self):
        for e in sorted(self.audit, key=lambda e: e["when"]):
            if e["when"] > self.now:
                continue
            self.ds.add("AuditEvent", event_id=self.nid("AUD", 7), occurred_at=e["when"].strftime("%Y-%m-%dT%H:%M:%S"),
                        actor_type=e["actor_type"], actor_user_id=e["actor"], action=e["action"], object_type=e["obj_type"],
                        object_id=e["obj_id"], object_version=e["version"], before=e["before"], after=e["after"], reason=e["reason"])


# =============================================================== validation
POLY = {  # polymorphic references: value -> entity
    "risk_assessment": "RiskAssessment", "override": "Override", "finding": "Finding", "report_of_examination": "SupervisoryActivity",
    "supervisory_decision": "SupervisoryDecision", "threshold_rule": "ThresholdRule", "indicator_definition": "IndicatorDefinition",
}


def validate(model, ds, now):
    errs = []
    enums = {k: set(v["values"]) for k, v in model["enums"].items()}
    ents = model["entities"]
    by_prefix = {e["id_prefix"]: en for en, e in ents.items()}

    def exists(entity, v):
        return v in ds.index[entity]

    def by_id(v):
        en = by_prefix.get(v.split("-")[0])
        return en if en and exists(en, v) else None

    for en, e in ents.items():
        prefix = e["id_prefix"] + "-"
        for row in ds.rows[en]:
            rid = row[ds.pk[en]]
            for f in e["fields"]:
                name, typ, key, req, ref = f["field"], f["type"], f["key"], f["required"], f["ref"]
                v = row.get(name)
                where = f"{en}[{rid}].{name}"
                if v is None or v == "" or v == []:
                    if req:
                        errs.append(f"{where}: required")
                    continue
                ok = {"string": isinstance(v, str), "text": isinstance(v, str), "enum": isinstance(v, str),
                      "int": isinstance(v, int) and not isinstance(v, bool),
                      "decimal": isinstance(v, (int, float)) and not isinstance(v, bool),
                      "bool": isinstance(v, bool), "json": isinstance(v, (dict, list)), "id_list": isinstance(v, list),
                      "date": isinstance(v, str), "datetime": isinstance(v, str)}[typ]
                if not ok:
                    errs.append(f"{where}: {v!r} is not {typ}")
                    continue
                try:
                    if typ == "date":
                        date.fromisoformat(v)
                    if typ == "datetime":
                        t = datetime.fromisoformat(v)
                        if t > now and "due" not in name:
                            errs.append(f"{where}: {v} is after prototype now")
                except ValueError:
                    errs.append(f"{where}: bad {typ} {v!r}")
                if key == "PK" and not v.startswith(prefix):
                    errs.append(f"{where}: id does not use prefix {prefix}")
                if ref.startswith("enum:") and v not in enums[ref[5:]]:
                    errs.append(f"{where}: {v!r} not in enum {ref[5:]}")
                if key == "FK" and not exists(ref.split(".")[0], v):
                    errs.append(f"{where}: {v} not found in {ref}")
                if typ == "id_list":
                    for x in v:
                        if ref and not exists(ref.split(".")[0], x):
                            errs.append(f"{where}: {x} not found in {ref}")
                        elif not ref and not by_id(x):
                            errs.append(f"{where}: {x} matches no entity")
    for o in ds.rows["Override"]:
        tgt = {"ram_cell": "RAMCell", "support_component": "SupportAssessment", "composite": "RiskAssessment"}[o["target_type"]]
        if not exists(tgt, o["target_id"]):
            errs.append(f"Override[{o['override_id']}].target_id: {o['target_id']} not in {tgt}")
    for t in ds.rows["ReviewTask"]:
        if not exists(POLY[t["object_type"]], t["object_id"]):
            errs.append(f"ReviewTask[{t['review_id']}].object_id: {t['object_id']} not in {POLY[t['object_type']]}")
    for a in ds.rows["AuditEvent"]:
        if a["object_type"] not in ents or not exists(a["object_type"], a["object_id"]):
            errs.append(f"AuditEvent[{a['event_id']}]: {a['object_type']} {a['object_id']} not found")
    for t in ds.rows["TicklerEntry"]:
        if t["source_ref"] and not by_id(t["source_ref"]):
            errs.append(f"TicklerEntry[{t['entry_id']}].source_ref: {t['source_ref']} matches no entity")
    return errs


# =============================================================== output
def csv_cell(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, list):
        return ";".join(v)
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, float):
        return f"{v:.6f}".rstrip("0").rstrip(".")
    return str(v)


def write_outputs(model, ds, out, seed):
    (out / "csv").mkdir(parents=True, exist_ok=True)
    for en, rows in ds.rows.items():
        with open(out / "csv" / f"{en}.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(ds.fields[en])
            for r in rows:
                w.writerow([csv_cell(r[f]) for f in ds.fields[en]])
    bundle = {
        "meta": {"model": model["model"], "model_version": model["version"], "as_of": model["as_of"], "seed": seed,
                 "generated_by": "synthetic/generate.py", "note": "Synthetic data only. Fictional institutions; invented values and text.",
                 "row_counts": {en: len(rows) for en, rows in ds.rows.items()}},
        "model": {  # metadata the prototype shows next to the data: layers, systems of record, screens, scenarios, gaps
            "layers": model["layers"], "components": model["components"],
            "entities": {en: {k: e[k] for k in ("layer", "purpose", "system_of_record", "id_prefix", "used_by")} for en, e in model["entities"].items()},
            "scenario_seeds": model["scenario_seeds"], "gaps_for_bsp": model["gaps_for_bsp"], "volumes": model["volumes"],
        },
        "tables": ds.rows,
    }
    (out / "dsp_synthetic_data.json").write_text(json.dumps(bundle, indent=1, ensure_ascii=False), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--model", type=Path, default=DEFAULT_MODEL, help="data model JSON (default: refs/dsp_data_model.json)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output folder (default: synthetic/output)")
    ap.add_argument("--seed", type=int, default=20261214, help="random seed; same seed, same dataset")
    args = ap.parse_args()

    rng.seed(args.seed)
    model = json.loads(args.model.read_text(encoding="utf-8"))
    gen = Generator(model)
    ds = gen.run()

    errors = validate(model, ds, gen.now)
    if errors:
        print(f"VALIDATION FAILED: {len(errors)} problems")
        print("\n".join(errors[:60]))
        sys.exit(1)
    write_outputs(model, ds, args.out, args.seed)

    est = {en: e["est_rows"] for en, e in model["entities"].items()}
    print(f"dataset ok: {sum(len(r) for r in ds.rows.values())} rows in {len(ds.rows)} tables, as of {model['as_of']}, seed {args.seed}")
    for en, rows in ds.rows.items():
        print(f"  {en:<22}{len(rows):>6}   target {est[en]}")
    sig = Counter(r["status"] for r in ds.rows["Signal"])
    n = len(ds.rows["Signal"])
    print("  signal status mix: " + ", ".join(f"{k} {v / n:.0%}" for k, v in sig.most_common()))
    cap = Counter(r["status"] for r in ds.rows["CorrectiveAction"])
    print(f"  CAP overdue: {cap['overdue'] / max(1, len(ds.rows['CorrectiveAction'])):.0%}")
    print(f"written: {args.out / 'csv'}/  and  {args.out / 'dsp_synthetic_data.json'}")


if __name__ == "__main__":
    main()
