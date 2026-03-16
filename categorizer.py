"""
categorizer.py — Merchant keyword rules → spending category.
"""

from __future__ import annotations
import re


# Order matters: first match wins.
# Each entry: (category_name, [regex_patterns_case_insensitive])
RULES: list[tuple[str, list[str]]] = [
    ("Income", [
        r"blackrock.*payroll",
        r"zelle payment from",
        r"nysttaxrfd",            # NY state tax refund
        r"irs treas.*tax ref",    # Federal tax refund
        r"tax ref",
        r"interest paid",         # USBank interest
        r"vanguard sell",         # Vanguard investment liquidation
    ]),
    ("Housing/Rent", [
        r"bilt.*housing",         # BOA: BILT CARD DES:HOUSING
        r"biltcrdcrd",            # BOA: WELLS FARGO CARD DES:BILTCRDCRD
        r"bilt card des:pmt",     # BOA: BILT CARD DES:PMT
        r"bppymt",                # BOA: WELLS FARGO CARD DES:BPPYMT (Bilt bill pay)
        r"column\*bilt",          # BOA: COLUMN*BILT TECH DES:BILT RENT
        r"bilt rent",             # general Bilt rent descriptor
        r"bedford housing",
        r"weidner",               # Weidner Apartments
    ]),
    ("Family (BD)", [
        r"\bBD$",                 # All Bangladesh merchants (end with BD)
    ]),
    ("Dining", [
        r"tst\*",
        r"blackrockra",
        r"domino",
        r"nandos",
        r"popeyes",
        r"mcdonald",
        r"chipotle",
        r"five guys",
        r"chick.fil",
        r"subway",
        r"dunkin",
        r"starbucks",
        r"rasa",
        r"nabilas",
        r"restaurant",
        r"kitchen",
        r"grill",
        r"bistro",
        r"cafe",
        r"diner",
        r"eatery",
        r"sushi",
        r"pizza",
        r"burger",
        r"tacos",
        r"thai",
        r"chinese",
        r"indian",
        r"turkish",
        r"italian",
        r"french",
        r"bbq",
        r"barfly",
        r"barcelona",
        r"centro",
        r"fillmore",
        r"hai hai",
        r"holy land(?!.*brand)",  # Holy Land restaurant (not grocery brand)
        r"lil debs",
        r"mojo coffee",
        r"mortimers",
        r"nawabi",
        r"peninsula.*cu",         # Peninsula Malaysian Cuisine
        r"ray js",
        r"skinner",
        r"stray dog",
        r"yellowbird",
        r"zakia",
        r"armory hospitality",
        r"f and b sheraton",
        r"frgmnt coffee",
        r"honour coffee",
        r"sq \*local",
        r"sq \*maya",
        r"sq \*moto",
        r"sq \*pasta",
        r"xiang",
        r"return brewing",
        r"minneapple",
        r"nayax vending",
        r"\bpub\b",
        r"oasis",
        r"hot pot",
        r"coffee",
        r"deli",
        r"brewing",
    ]),
    ("Food Delivery", [
        r"uber.*eats",
        r"ubereats",
        r"doordash",
        r"grubhub",
        r"seamless",
        r"caviar",
    ]),
    ("Groceries", [
        r"costco",
        r"whole foods",
        r"wholefds",
        r"met fresh",
        r"331 quincy",
        r"trader joe",
        r"shoprite",
        r"stop.*shop",
        r"kroger",
        r"safeway",
        r"aldi",
        r"market",
        r"grocery",
    ]),
    ("Transportation", [
        r"nyct",
        r"mta",
        r"blink moto",
        r"citibike",
        r"metro.*card",
    ]),
    ("Rideshare", [
        r"\buber\b(?!.*eats)",  # uber but not uber eats
        r"lyft",
    ]),
    ("Subscriptions", [
        r"apple\.com/bill",
        r"apple\.com\*bill",
        r"apl.?pay.*apple",
        r"bloomberg",
        r"soundcloud",
        r"splice",
        r"newyorker",
        r"new yorker",
        r"onlyfans",
        r"netflix",
        r"hulu",
        r"spotify",
        r"amazon prime",
        r"prime video",
        r"disney",
        r"hbo",
        r"paramount",
        r"peacock",
        r"bumble",
    ]),
    ("Entertainment", [
        r"film forum",
        r"todaytix",
        r"warsaw",
        r"house of yes",
        r"basilica",
        r"playstation",
        r"ticketmaster",
        r"stubhub",
        r"eventbrite",
        r"amctheatre",
        r"regal",
        r"theater",
        r"theatre",
        r"concert",
        r"nightclub",
        r"lounge",
    ]),
    ("Utilities", [
        r"con ed",
        r"coned",
        r"cecony",
        r"ngrid",
        r"national grid",
        r"consolidated edison",
        r"pseg",
        r"electric",
        r"gas.*utility",
    ]),
    ("Phone", [
        r"tmobile",
        r"t-mobile",
        r"t mobile",
        r"verizon",
        r"at&t",
        r"att wireless",
    ]),
    ("Internet/Cable", [
        r"optimum",
        r"altice",
        r"spectrum",
        r"comcast",
        r"xfinity",
        r"cablevision",
    ]),
    ("Fitness", [
        r"bedfordclubny",
        r"bedford club",
        r"equinox",
        r"planet fitness",
        r"crunch",
        r"blink fitness",
        r"gym",
        r"yoga",
        r"peloton",
        r"life ?time",            # Life Time Fitness
        r"ltf\*",                 # LTF* Life Time
        r"ltfitness",
    ]),
    ("Shopping", [
        r"wayfair",
        r"amazon(?!.*prime)",
        r"amzn",
        r"target",
        r"walmart",
        r"best buy",
        r"home depot",
        r"ikea",
        r"zara",
        r"h&m",
        r"uniqlo",
        r"nordstrom",
        r"bloomingdale",
        r"macys",
        r"gap",
        r"old navy",
        r"suit supply",
        r"liquor",
        r"wine",
        r"tobacco",
        r"walgreens",
        r"cvs",
        r"little india",
        r"holy land brand",       # Holy Land grocery brand
    ]),
    ("Travel", [
        r"emirates",
        r"amtrak",
        r"delta",
        r"united air",
        r"american air",
        r"jetblue",
        r"southwest",
        r"spirit air",
        r"frontier",
        r"airbnb",
        r"hotel",
        r"marriott",
        r"hilton",
        r"hyatt",
        r"expedia",
        r"booking\.com",
        r"priceline",
        r"sheraton",
    ]),
    ("ATM/Cash", [
        r"atm",
        r"withdrwl",
        r"withdrawal",
        r"prdse rdgs",
        r"tom kim rdgs",
        r"eft withdrwl",
        r"bal inq",
    ]),
    ("Transfers/Family", [
        r"zelle payment to",
        r"zelle instant pmt",
        r"venmo",
        r"wire type:intl",
        r"paypal.*inst xfer",
        r"cash app",
        r"western union",
        r"wise inc",
        r"wise.*id:trn",
    ]),
    ("Fees", [
        r"wire transfer fee",
        r"atm fee",
        r"overdraft fee",
        r"monthly fee",
        r"annual fee",
        r"foreign transaction fee",
        r"maintenance fee",
    ]),
    ("PayPal", [
        r"paypal",
    ]),
    ("Gas", [
        r"exxon",
        r"speedway",
        r"marathon",
        r"circle.?k",
        r"ck holiday",
        r"bp#",
        r"shell",
        r"chevron",
        r"sunoco",
    ]),
    ("Insurance", [
        r"progressive ins",
        r"homeowners insur",
        r"ameritas",
        r"geico",
        r"state farm",
        r"allstate",
    ]),
    ("Auto", [
        r"car wash",
    ]),
    ("Services", [
        r"movers",
        r"moving",
        r"usps",
        r"garment",
        r"nrbyevents",
        r"central lock",
        r"all seasons",
    ]),
    ("Health/Personal Care", [
        r"face foundrie",
        r"blvd.*face",
    ]),
]

# Pre-compile all patterns
_COMPILED: list[tuple[str, list[re.Pattern]]] = [
    (cat, [re.compile(p, re.IGNORECASE) for p in patterns])
    for cat, patterns in RULES
]


def categorize(description: str) -> str:
    """Return the category for a transaction description."""
    for category, patterns in _COMPILED:
        for pat in patterns:
            if pat.search(description):
                return category
    return "Other"
