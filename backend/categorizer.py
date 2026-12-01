"""Categorize bank transactions: your saved rules -> built-in rules -> AI model.

The AI model (txn_classifier) is only asked about debits that no rule matched,
and its free-form labels are mapped onto the app's fixed category list.
"""
import re

# Fixed category list used across the app: (name, colour).
CATEGORIES = [
    ('Food & Dining', '#f97316'),
    ('Groceries', '#22c55e'),
    ('Shopping', '#ec4899'),
    ('Bills & Recharges', '#eab308'),
    ('Rent', '#a855f7'),
    ('Transport & Travel', '#3b82f6'),
    ('Entertainment & Subscriptions', '#ef4444'),
    ('Health', '#14b8a6'),
    ('Personal Care', '#d946ef'),
    ('Loan EMI', '#78716c'),
    ('Credit Card Payment', '#6366f1'),
    ('Investments', '#0ea5e9'),
    ('Friends & Family', '#8b5cf6'),
    ('To a Person', '#a78bfa'),
    ('Cash Withdrawal', '#64748b'),
    ('Income', '#16a34a'),
    ('Other', '#94a3b8'),
]
CATEGORY_NAMES = [name for name, _ in CATEGORIES]
CATEGORY_COLORS = dict(CATEGORIES)

# Built-in rules, checked in order (first match wins). Patterns run against the
# upper-cased description. More specific rules come first, e.g. "SWIGGY INSTAMART"
# must hit Groceries before plain "SWIGGY" hits Food, and "AMAZON PRIME" must hit
# Entertainment before plain "AMAZON" hits Shopping.
_RULES = [
    ('Cash Withdrawal', r'\bATM\b|\bATW\b|\bNWD\b|CASH ?WDL|\bWDL\b|CASH WITHDRAWAL'),
    ('Loan EMI', r'\bEMI\b|\bLOAN\b|BAJAJ ?FIN|HOME ?FIN|TATA CAPITAL|HDB FIN'),
    ('Credit Card Payment', r'CREDIT ?CARD|\bCC ?(BILL|PAYMENT|PMT)\b|\bCRED\b|CRED ?CLUB|CARD ?BILL|CARDS? PAYMENT'),
    ('Investments', r'ZERODHA|GROWW|UPSTOX|ANGEL ?ONE|ANGEL ?BROKING|MUTUAL ?FUND|\bMF\b|\bSIP\b|\bNPS\b|\bPPF\b'
                    r'|INDMONEY|PAYTM ?MONEY|\bICCL\b|NSE ?CLEARING|INDIAN CLEARING|KUVERA|SMALLCASE|DHAN\b|\bFD\b|\bRD\b'),
    ('Rent', r'\bRENT\b|NOBROKER(?!HOOD)|NO ?BROKER(?!HOOD)|NESTAWAY|HOUSING\.COM'),
    ('Groceries', r'ZEPTO|BLINKIT|GROFERS|BIG ?BASKET|\bBBNOW\b|INSTAMART|\bD ?MART\b|AVENUE SUPERMART|JIOMART'
                  r'|MORE RETAIL|SPENCER|RELIANCE (FRESH|SMART|RETAIL)|NATURE ?S BASKET|SUPERMARKET|KIRANA|GROCER'
                  r'|MILKBASKET|COUNTRY ?DELIGHT|LICIOUS|FRESHTOHOME|DUNZO|STAR BAZAAR|SUPER ?MARKET|PROVISION'
                  r'|GENERAL STORE|FRUITS?\b|VEGETABLES?|NAMDHARI|RATNADEEP|HERITAGE FRESH'),
    ('Food & Dining', r'SWIGGY|ZOMATO|EATSURE|DOMINO|PIZZA|MCDONALD|\bKFC\b|BURGER|STARBUCKS|\bCAFE|CAFFE|COFFEE'
                      r'|CHAAYOS|RESTAURANT|BIRYANI|BAKERY|BAKERS|HALDIRAM|BARBEQUE|\bFOODS?\b|DHABA|SUBWAY'
                      r'|DUNKIN|THIRD WAVE|BLUE TOKAI|BEHROUZ|FAASOS|\bBOX8\b|SWEETS|ICE ?CREAM|KITCHEN'
                      r'|\bSWISH\b|TUCK ?SHOP|PANCAKE|DOUGH|\bTEA\b|\bCHAI\b|JUICE|TIFFIN|CANTEEN|DARSHINI'
                      r'|\bMESS\b|IDLI|DOSA|BHAVAN|SAGAR\b.*(HOTEL|REST)|EATERY|DINER|BISTRO|\bBAR\b|BREW|SNACK'
                      r'|\bVEG\b.*\bREST\b|\bREST\b$|PURE VEG|\bDHABA\b|NXTMEAL'),
    ('Entertainment & Subscriptions', r'NETFLIX|HOTSTAR|DISNEY|PRIME ?VIDEO|AMAZON ?PRIME|SPOTIFY|YOUTUBE|GOOGLE ?PLAY'
                                      r'|APPLE\.COM|ITUNES|SONY ?LIV|ZEE5|JIO ?CINEMA|BOOK ?MY ?SHOW|\bPVR\b|\bINOX\b'
                                      r'|CINEPOLIS|STEAM|PLAYSTATION|AUDIBLE|GAANA|WYNK|OPENAI|CHATGPT'
                                      r'|\bDISTRICT\b|MOVIE|CINEMA|THEATRE|PAYTM INSIDER|SKILLBOX'),
    ('Transport & Travel', r'\bUBER\b|\bOLA\b|OLACABS|OLA ?CABS|RAPIDO|IRCTC|REDBUS|MAKEMYTRIP|\bMMT\b|GOIBIBO'
                           r'|CLEARTRIP|YATRA|IXIGO|INDIGO|INTERGLOBE|AIR ?INDIA|AKASA|SPICEJET|VISTARA|\bMETRO\b'
                           r'|FASTAG|\bNETC\b|PETROL|\bFUEL|\bHPCL\b|\bBPCL\b|\bIOCL?\b|INDIAN ?OIL|BHARAT PETROLEUM'
                           r'|HINDUSTAN PETROLEUM|\bSHELL\b|PARKING|BLUSMART|NAMMA ?YATRI|AIRBNB|\bOYO\b|AGODA|BOOKING\.COM'
                           r'|HOSTEL|ZOSTEL|MOUSTACHE|\bRESORTS?\b'),
    ('Bills & Recharges', r'ELECTRICITY|BESCOM|MSEDCL|TATA ?POWER|ADANI ?(ELEC|POWER)|\bBSES\b|\bTNEB\b|TANGEDCO|\bCESC\b'
                          r'|TORRENT ?POWER|UPPCL|\bKSEB\b|\bWATER\b|BWSSB|\bGAS\b|INDANE|MAHANAGAR GAS|\bIGL\b'
                          r'|\bAIRTEL\b|\bJIO\b|VODAFONE|BSNL|ACT ?FIBERNET|ACT ?BROADBAND|HATHWAY|TATA ?PLAY|TATA ?SKY'
                          r'|DISH ?TV|BROADBAND|RECHARGE|POSTPAID|PREPAID|\bBBPS\b|MAINTENANCE|MYGATE|NOBROKERHOOD'
                          r'|INSURANCE|\bLIC\b|POLICYBAZAAR|ACKO|DIGIT INSUR'),
    ('Personal Care', r'SALON|PARLOU?R|\bSPA\b|BARBER|UNISEX|NATURALS|LAKME|GREEN TRENDS|YLG|BODYCRAFT|JAWED HABIB'
                      r'|NYKAA|PURPLLE|MAMAEARTH|SUGAR COSMETICS|COSMETIC|BEAUTY|GROOMING|URBAN ?COMPANY|URBANCLAP'),
    ('Health', r'PHARMACY|PHARMA|APOLLO|MEDPLUS|NETMEDS|PHARMEASY|\b1 ?MG\b|HOSPITAL|CLINIC|DIAGNOSTIC|PATH ?LAB'
               r'|THYROCARE|METROPOLIS|PRACTO|CULT ?FIT|CURE ?FIT|\bGYM\b|FITNESS|HEALTHIFYME|MEDICAL|DENTAL|CHEMIST'
               r'|DR ?AGARWAL|\bEYE\b|OPTICAL|YOGA'),
    ('Shopping', r'AMAZON|\bAMZN|FLIPKART|MYNTRA|\bAJIO\b|MEESHO|TATA ?CLIQ|CROMA|RELIANCE DIGITAL|DECATHLON|IKEA'
                 r'|LIFESTYLE|PANTALOONS|SHOPPERS STOP|WESTSIDE|\bZARA\b|\bH ?& ?M\b|UNIQLO|LENSKART|FIRSTCRY'
                 r'|PEPPERFRY|URBAN ?LADDER|SNAPDEAL|BEWAKOOF|\bMALL\b|TRENT|ZUDIO|\bMAX\b.*FASHION|FASHION'
                 r'|FOOTWEAR|BATA\b|TAILOR|STATIONERY|XEROX|ELECTRONICS|MOBILES'),
    # UPI to a phone-number ID (9876543210@ybl) is almost always a person.
    ('To a Person', r'\b\d{10}@|\bP2P\b|\bP2A\b|TRANSFER TO|\bTRF TO\b|SENT TO'),
]
_COMPILED_RULES = [(cat, re.compile(pattern)) for cat, pattern in _RULES]

# The model's labels drift ("Food", "groceries", "Electricity Bill",
# "telecommunication"...), so normalise and map them onto our categories.
_MODEL_LABEL_MAP = {
    'food': 'Food & Dining', 'restaurant': 'Food & Dining', 'restaurants': 'Food & Dining',
    'dining': 'Food & Dining', 'food_delivery': 'Food & Dining',
    'grocery': 'Groceries', 'groceries': 'Groceries', 'supermarket': 'Groceries',
    'shopping': 'Shopping', 'ecommerce': 'Shopping', 'e_commerce': 'Shopping',
    'clothing': 'Shopping', 'electronics': 'Shopping', 'retail': 'Shopping', 'footwear': 'Shopping',
    'apparel': 'Shopping', 'fashion': 'Shopping',
    'beauty': 'Personal Care', 'cosmetics': 'Personal Care', 'personal_care': 'Personal Care',
    'salon': 'Personal Care', 'grooming': 'Personal Care', 'spa': 'Personal Care',
    'bills': 'Bills & Recharges', 'utilities': 'Bills & Recharges', 'utility': 'Bills & Recharges',
    'electricity': 'Bills & Recharges', 'electricity_bill': 'Bills & Recharges',
    'telecommunication': 'Bills & Recharges', 'telecom': 'Bills & Recharges',
    'mobile_recharge': 'Bills & Recharges', 'recharge': 'Bills & Recharges',
    'internet': 'Bills & Recharges', 'broadband': 'Bills & Recharges', 'insurance': 'Bills & Recharges',
    'rent': 'Rent', 'flat_deposit': 'Rent',
    'travel': 'Transport & Travel', 'transport': 'Transport & Travel',
    'transportation': 'Transport & Travel', 'cab': 'Transport & Travel', 'taxi': 'Transport & Travel',
    'fuel': 'Transport & Travel', 'vehicle_purchase': 'Transport & Travel',
    'entertainment': 'Entertainment & Subscriptions', 'subscription': 'Entertainment & Subscriptions',
    'subscriptions': 'Entertainment & Subscriptions', 'streaming': 'Entertainment & Subscriptions',
    'medical': 'Health', 'healthcare': 'Health', 'health': 'Health',
    'health_fitness': 'Health', 'pharmacy': 'Health', 'fitness': 'Health',
    'loan_emi': 'Loan EMI', 'loan_repayment': 'Loan EMI', 'emi': 'Loan EMI', 'loan': 'Loan EMI',
    'credit_card': 'Credit Card Payment', 'credit_card_payment': 'Credit Card Payment',
    'credit_card_bill_payment': 'Credit Card Payment',
    'investment': 'Investments', 'investments': 'Investments', 'trading': 'Investments',
    'trading_deposit': 'Investments', 'trading_fees': 'Investments', 'mutual_fund': 'Investments',
    'personal_transfer': 'To a Person', 'friends': 'Friends & Family',
    'family': 'Friends & Family', 'transfer': 'To a Person', 'staff_salary': 'To a Person',
    'cash_withdrawal': 'Cash Withdrawal', 'withdrawal': 'Cash Withdrawal', 'atm': 'Cash Withdrawal',
}
# For labels not in the map, look for these words inside the label, in order.
_LABEL_KEYWORDS = [
    ('credit_card', 'Credit Card Payment'), ('loan', 'Loan EMI'), ('emi', 'Loan EMI'),
    ('grocer', 'Groceries'), ('food', 'Food & Dining'), ('restaurant', 'Food & Dining'),
    ('bill', 'Bills & Recharges'), ('electric', 'Bills & Recharges'), ('telecom', 'Bills & Recharges'),
    ('recharge', 'Bills & Recharges'), ('insur', 'Bills & Recharges'),
    ('transport', 'Transport & Travel'), ('travel', 'Transport & Travel'),
    ('entertain', 'Entertainment & Subscriptions'), ('subscri', 'Entertainment & Subscriptions'),
    ('personal', 'Personal Care'), ('beauty', 'Personal Care'), ('salon', 'Personal Care'),
    ('health', 'Health'), ('medic', 'Health'),
    ('invest', 'Investments'), ('trading', 'Investments'),
    ('withdraw', 'Cash Withdrawal'), ('transfer', 'To a Person'),
    ('shop', 'Shopping'), ('footwear', 'Shopping'), ('cloth', 'Shopping'), ('rent', 'Rent'),
]

# The model falls back to these when it doesn't really know (it calls a UPI
# payment to a person or a small shop "credit card" or "payment"). The rules
# already catch the real cases, so these model answers become Other, for review.
_UNTRUSTED_MODEL_CATEGORIES = {'Credit Card Payment', 'Cash Withdrawal', 'Friends & Family', 'To a Person',
                               'Loan EMI', 'Income',
                               'Investments', 'Rent'}
_HONORIFIC = re.compile(r'^(MR|MRS|MS|MISS|DR|SHRI|SRI|SMT|KUMARI)\.?\s+')

_PREFIX_NOISE = re.compile(
    r'^(UPI|POS|NEFT|IMPS|RTGS|ACH|NACH|ECS|BIL|BBPS|MMT|INB|ONL|VPS|IPS|PCD|TPT|DR|CR|D|C)\b[\s/:-]*'
)
_VPA = re.compile(r'[A-Za-z0-9._]+@[A-Za-z]+')
_NOISE_WORDS = {
    'UPI', 'POS', 'NEFT', 'IMPS', 'RTGS', 'ACH', 'NACH', 'ECS', 'BIL', 'BPAY', 'BBPS', 'ONL', 'INB', 'ATW',
    'TRANSFER', 'TRF', 'PAYMENT', 'PAYMENTS', 'PAY', 'PAID', 'FROM', 'THE', 'AND', 'FOR', 'VIA', 'REF',
    'LTD', 'PVT', 'LIMITED', 'PRIVATE', 'BANK', 'DEBIT', 'CREDIT', 'CARD', 'TXN', 'ORDER', 'MONTHLY',
    'YESB', 'ICIC', 'HDFC', 'SBIN', 'UTIB', 'KKBK', 'PUNB', 'BARB', 'IDFB', 'PAYM', 'NULL',
}


def _clean_words(text):
    words = []
    for word in re.split(r'[^A-Z&]+', text.upper()):
        if len(word) < 3 or word in _NOISE_WORDS or re.fullmatch(r'X+', word) or word in words:
            continue
        words.append(word)
    return words


def map_model_label(label):
    """Map one of the model's free-form labels onto an app category."""
    if not label:
        return 'Other'
    key = re.sub(r'[\s\-/&]+', '_', label.strip().lower()).strip('_')
    if key in _MODEL_LABEL_MAP:
        return _MODEL_LABEL_MAP[key]
    for word, category in _LABEL_KEYWORDS:
        if word in key:
            return category
    return 'Other'


def _is_masked(description, match):
    """True when the UPI ID is partly hidden with * (only a short tail is visible)."""
    before = description[max(0, match.start() - 3):match.start()]
    user_part = match.group(0).split('@')[0]
    return '*' in before or len(user_part.strip('.')) < 4


def _is_plain_name(upper):
    """True for a bare payee name like 'RAMESH KUMAR' (no IDs, no bank codes)."""
    return bool(upper) and not re.search(r'\d{4,}|@|/', upper) and len(upper.split()) <= 7 \
        and not _PREFIX_NOISE.match(upper)


_BUSINESS_WORDS = re.compile(
    r'\b(ENTERPRI\w*|TRADERS?|TRADING|STORES?|SHOP\w*|MART|MARKET|LTD|LIMITED|PVT|PRIVATE|LLP|INC|CORP\w*'
    r'|COMPANY|CO|TECHNOLOGIES|TECH|SOLUTIONS|SERVICES?|SYSTEMS|INDUSTRIES|AGENC\w*|CENT(RE|ER)|CLINIC'
    r'|HOSPITAL|HOTEL|CAFE|RESTAURANT|BAKERY|BAKERS|FOODS?|KITCHEN|PHARMA\w*|MEDICALS?|INR|INDIA|BANK'
    r'|PAYMENTS?|RETAIL|BRANDS?|GROUP|ASSOCIATES|MOTORS|ELECTRICALS?|HARDWARE|TEXTILES?|JEWELL\w*|SWEETS'
    r'|PAYEE|UNKNOWN|NULL|ONLINE|DIGITAL|NETWORK|ACADEMY|SCHOOL|COLLEGE|INSTITUTE|TRUST|FOUNDATION|CLUB'
    r'|EXPRESS|COLLECTIO\w*|LUXUR\w*|ICON|STYLE|REST|VEG|NEW|CAFE|STUDIO|BOUTIQUE|SALON|FASHION\w*|MOBILE\w*'
    r'|PHARMACY|DAIRY|BAKES|SWEETS?|TEA|CHAI|JUICE|TECHNO\w*|LOGISTICS|COURIER|EXPORTS?|IMPORTS?|HOUSE|POINT|HUB)\b')


def looks_like_person(description):
    """True for a bare personal name like 'RAMESH KUMAR' or 'Ms Priya S'.

    Used for UPI-app exports, which list only the payee name. Business-looking
    names ('NEW STAR ENTERPRISES', 'ZEPTO MARKETPLACE PRIVATE LIMITED') are excluded.
    """
    upper = re.sub(r'\s+', ' ', (description or '').upper()).strip()
    return _is_plain_name(upper) and not re.search(r'\d', upper) and not _BUSINESS_WORDS.search(upper) \
        and len(upper.split()) <= 7


def merchant_key(description, company_name=None):
    """A short, stable keyword identifying who was paid, used for learned rules.

    Prefers the UPI ID (swiggy@icici, 9876543210@ybl), then the company name the
    model found (if it actually appears in the text), then the first words of
    the description with bank prefixes and reference numbers removed.
    """
    vpa = _VPA.search(description or '')
    if vpa and not _is_masked(description, vpa):
        return vpa.group(0).upper()
    if vpa:
        # The ID is mostly hidden (e.g. "*******47-1@OK"), so the visible scrap isn't
        # unique to this payee: remember them by name instead.
        name = display_merchant(description).upper()
        if name and '@' not in name and not name.isdigit():
            return name
        return vpa.group(0).upper()
    upper = re.sub(r'\s+', ' ', (description or '').upper()).strip()
    if _is_plain_name(upper):
        # UPI-app exports list just the payee: keep the full name ("ARUN K S",
        # not "ARUN"), without Mr/Ms, so "Mr RAMESH KUMAR" == "RAMESH KUMAR".
        return _HONORIFIC.sub('', upper)
    if company_name and company_name.upper() in upper:
        return company_name.upper()
    text = upper
    for _ in range(3):
        text = _PREFIX_NOISE.sub('', text)
    words = _clean_words(text)
    return ' '.join(words[:2]) if words else upper[:30].strip()


def display_merchant(description, company_name=None):
    """A readable name for who was paid, e.g. 'Swiggy' or 'Rahul Sharma'."""
    description = description or ''
    upper = re.sub(r'\s+', ' ', description.upper()).strip()
    if _is_plain_name(upper):
        name = _HONORIFIC.sub('', upper)
        # "Swiggy Ltd" / "Zepto Marketplace Private Limited" -> "Swiggy" / "Zepto Marketplace"
        name = re.sub(r'\b(PVT\.?|PRIVATE)?\s*(LTD\.?|LIMITED)\b|\b(INR|UPI)\b', ' ', name)
        name = re.sub(r'\s+', ' ', name).strip() or upper
        return name.title()
    if company_name:
        return company_name
    # UPI narrations: the name usually sits right before the UPI ID
    # (HDFC: UPI-RAHUL SHARMA-9876543210@ybl-..., SBI: UPI/DR/123/BLINKIT/YESB/blinkit.payu).
    parts = [p.strip() for p in re.split(r'[-/]', description) if p.strip()]
    for i, part in enumerate(parts):
        if '@' in part:
            # Name before the UPI ID (HDFC style), else after it (ICICI/SBI style).
            for candidate in list(reversed(parts[:i])) + parts[i + 1:]:
                words = _clean_words(candidate)
                if words:
                    return ' '.join(words).title()
            return part.split('@')[0].title()
    words = _clean_words(_PREFIX_NOISE.sub('', description.upper()))
    return ' '.join(words[:3]).title() if words else description[:30]


def model_input(description):
    """Rewrite a narration into the short format the model was trained on.

    'UPI-CHAI POINT-chaipoint@ybl-YESB0YBLUPI-Payment' -> 'UPI/chaipoint@/CHAI POINT'
    'POS 416021XXXXXX1234 LIBERTY SHOES'               -> 'POS LIBERTY SHOES'
    """
    description = description or ''
    name = display_merchant(description).upper()
    vpa = _VPA.search(description)
    if vpa:
        return f"UPI/{vpa.group(0).split('@')[0].lower()}@/{name}"
    prefix = _PREFIX_NOISE.match(description.upper())
    prefix = prefix.group(1) if prefix else ''
    return f"{prefix} {name}".strip()


def _match_user_rule(upper, user_rules):
    # A saved keyword can be the raw text's words or the cleaned-up version that
    # merchant_key() produced (e.g. "ANBL BANGALORE" from "ATW-4386...-S1ANBL59-BANGALORE"),
    # so look in both forms of the description.
    texts = (upper, ' '.join(_clean_words(_PREFIX_NOISE.sub('', upper))), merchant_key(upper))
    # Longest keyword first, so "SWIGGY INSTAMART" beats "SWIGGY".
    for keyword, category in sorted(user_rules, key=lambda r: -len(r[0])):
        if not keyword:
            continue
        pattern = r'(?<![A-Z0-9])' + re.escape(keyword.upper()) + r'(?![A-Z0-9])'
        if any(re.search(pattern, text) for text in texts):
            return category
    return None


def match_rules(description, user_rules=()):
    """Return (category, source) from rules only, or (None, None)."""
    upper = (description or '').upper()
    category = _match_user_rule(upper, user_rules)
    if category:
        return category, 'your_rule'
    for category, pattern in _COMPILED_RULES:
        if pattern.search(upper):
            return category, 'rule'
    return None, None


def categorize_rows(rows, user_rules=(), use_model=True):
    """Categorize parsed statement rows in place.

    Each row needs 'description' and 'type' ('expense' or 'income'). Adds
    'category', 'source' (your_rule / rule / ai / credit / none), 'merchant'
    and 'rule_key'.
    """
    model_cache = {}
    model_error = None
    for row in rows:
        description = row['description']
        company = None
        category, source = match_rules(description, user_rules)

        if category is None and row['type'] == 'income':
            category, source = 'Income', 'credit'

        # A payment to someone's name: we can't tell a tea stall from a friend,
        # so file it under "To a Person" and let the user decide.
        if category is None and looks_like_person(description):
            category, source = 'To a Person', 'person'

        if category is None and use_model and model_error is None:
            cleaned = model_input(description)
            if cleaned not in model_cache:
                try:
                    import txn_classifier
                    model_cache[cleaned] = txn_classifier.classify(cleaned)
                except Exception as exc:  # model missing / failed: fall back to Other
                    model_error = str(exc)
                    model_cache[cleaned] = None
            result = model_cache[cleaned]
            if result:
                company = result.get('company_name')
                if company and (str(company).lower() in ('null', 'none', '')
                                or str(company).upper() in ('POS', 'UPI', 'NEFT', 'IMPS')
                                or str(company).upper().replace(' ', '') not in description.upper().replace(' ', '')):
                    company = None
                mapped = map_model_label(result.get('category'))
                if mapped not in _UNTRUSTED_MODEL_CATEGORIES and mapped != 'Other':
                    category, source = mapped, 'ai'

        # Bank narrations (UPI-RAMESH KUMAR-paytmqr..@ptys-...): if the AI had
        # no confident answer and the payee name looks like a person, use To a Person.
        if category is None and row['type'] == 'expense' and looks_like_person(display_merchant(description)):
            category, source = 'To a Person', 'person'

        if category is None:
            category, source = 'Other', 'none'

        # Credits stay Income unless one of your own rules says otherwise.
        if row['type'] == 'income' and source not in ('your_rule',):
            category, source = 'Income', 'credit'

        row['category'] = category
        row['source'] = source
        # UPI narrations carry the payee's own name; prefer it over the model's guess.
        row['merchant'] = display_merchant(description, None if _VPA.search(description) else company)
        row['rule_key'] = merchant_key(description, company)
    return model_error


def same_payee(desc_a, desc_b):
    """Do two descriptions (possibly from different banks/apps) name the same payee?

    'Swiggy Ltd' vs 'UPI-SWIGGY-swiggy@icici-...' -> True (shared word SWIGGY).
    """
    if not desc_a or not desc_b:
        return False
    if merchant_key(desc_a) == merchant_key(desc_b):
        return True
    words_a = set(_clean_words(_HONORIFIC.sub('', desc_a.upper()))) - _COMMON_NAME_WORDS
    words_b = set(_clean_words(_HONORIFIC.sub('', desc_b.upper()))) - _COMMON_NAME_WORDS
    return bool(words_a & words_b)


# Words too common to prove two names are the same payee on their own.
_COMMON_NAME_WORDS = {'KUMAR', 'SINGH', 'SHARMA', 'MOHAMMED', 'MOHAMMAD', 'SYED', 'KHAN', 'RAJ', 'DEVI',
                      'BANGALORE', 'BENGALURU', 'MUMBAI', 'DELHI', 'CHENNAI', 'HYDERABAD', 'PUNE', 'INDIA',
                      'STORE', 'STORES', 'SHOP', 'MART', 'ENTERPRISES', 'TRADERS', 'UNKNOWN'}


def find_cross_file_duplicates(rows):
    """Mark rows that also appear in an earlier file of the same upload.

    Rows need 'file', 'date', 'amount', 'type', 'description'. Matching is
    one-to-one, so two genuine Rs 12 payments on the same day aren't both
    hidden by a single match in the other file. Sets row['duplicate_of'].
    """
    claimed = set()
    for i, row in enumerate(rows):
        for j in range(i):
            other = rows[j]
            if (j in claimed or other['file'] == row['file'] or other.get('duplicate_of') is not None
                    or other['date'] != row['date'] or other['type'] != row['type']
                    or abs(other['amount'] - row['amount']) > 0.005):
                continue
            if same_payee(other['description'], row['description']):
                claimed.add(j)
                row['duplicate_of'] = other['file']
                break
