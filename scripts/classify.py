"""Decide which payees count as political consultants and give each one firm name."""
import re
import pandas as pd
from firms import FIRMS

# Name variants not covered by FIRMS.
EXTRA = {
    r"FALWELL": "The Farwell Group",
    r"BPDC": "BDPC",
    r"GRASSROOTS SOLUTIONS OF NEW ORLEANS": "Grassroots Solutions NOLA",
    r"VICTORIA SHORT": "Victoria Coulon Consulting",
    r"WESTLEY BAYAS|WES BAYAS|CN4.*": "CN4 Partners",
    r"BRYLSKI.*": "The Brylski Company",
    r"RESONANCE CAMPAIGNS?": "Resonance Campaigns",
    r"CHANGE RESEARCH": "Change Research",
    r"CORE CONSULTING": "CORE",
    r"K ?K CONSULTING": "KK Consulting",
}
# A payee whose name reads like a political firm counts as a consultant...
KEYWORDS = re.compile(r"CONSULT|STRATEG|CAMPAIGNS\b|COMMUNICATIONS?\b|PUBLIC RELATIONS|POLITICAL|MARKETING|DIGITAL|RESEARCH|ASSOCIATES|PARTNERS|CREATIVE|SOLUTIONS|NETWORK|AGENCY|PRODUCTIONS?\b|MEDIA")
# ...unless it is a station, platform, printer, party or other vendor.
EXCLUDE = re.compile(
    r"^(W[A-Z]{2,3}|K[A-Z]{2,3})\b|COX (MEDIA|COMMUNICATIONS)|ALPHA MEDIA(?! (AND )?PUBLIC)|CUMULUS|IHEART|TOWNSQUARE|ENTERCOM|AUDACY|LAMAR|FACEBOOK|META\b|GOOGLE|PRINT|(?<!AS)SIGN|SWITCHBOARD|ACTBLUE|WINRED|TRADE ?DESK|ANEDOT|NGP|STAPLES|OFFICE|CAMPAIGN MONITOR|CONSTANT CONTACT|MAILCHIMP|BLACK CAUCUS|LLBC|DEMOCRATIC|NEWSPAPER|TIMES|ADVOCATE|GRAPHICS|SCHOOL|CHURCH|MEDICAL|FOUNDATION|SPECTRUM|CHARTER|COMCAST|SUDDENLINK|SPLASH|NEXSTAR|GRAY|TEGNA|SINCLAIR|HEARST|IMAGE|SHEAR|POLITICAL ACTION|POLITICAL SOCIETY|RAYCOM|UNITED MEDIA|TOWN SQUARE|OUT ?FRONT|APPAREL|LOGO EXPRESS|CHRISTIAN NETWORK|IMAGING|DELTA MEDIA|CONNOISSEUR|INSURANCE|ACCOUNTING|PERFECT PRODUCTIONS|LEGACY MEDIA"
)
KEEP_UPPER = {"LLC", "BDPC", "TJP", "SEC", "LR", "DS", "NCC", "CN4", "DKR", "GPS", "TDRG", "SDT", "ERT", "UZ", "CORE", "LA", "NOLA", "PR", "USA"}


def firm_name(payee_norm):
    """Return the firm a normalized payee name belongs to, or None if it isn't a consultant."""
    if not isinstance(payee_norm, str) or not payee_norm:
        return None
    for firm, pattern in FIRMS.items():
        if re.fullmatch(pattern, payee_norm):
            return firm
    for pattern, firm in EXTRA.items():
        if re.fullmatch(pattern, payee_norm):
            return firm
    if KEYWORDS.search(payee_norm) and not EXCLUDE.search(payee_norm):
        return " ".join(w if w in KEEP_UPPER else w.capitalize() for w in payee_norm.split())
    return None


def load(csv_path):
    """Read the dashboard export and add a `firm` column."""
    d = pd.read_csv(csv_path)
    names = pd.Series(d.payee_norm.dropna().unique())
    lookup = dict(zip(names, names.map(firm_name)))
    d["firm"] = d.payee_norm.map(lookup)
    return d
