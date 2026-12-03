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
    ('Cash Withdrawal', r'\bATM\b|\bATW\b|\bNWD\b|CASH ?WDL|\bWDL\b(?!\s*(TFR|TRANSFER))|CASH WITHDRAWAL'),
    ('Loan EMI', r'\bEMI\b|\bLOAN\b|BAJAJ ?FIN|HOME ?FIN|TATA CAPITAL|HDB FIN'),
    ('Credit Card Payment', r'CREDIT ?CARD|\bCC ?(BILL|PAYMENT|PMT)\b|\bCRED\b|CRED ?CLUB|CARD ?BILL|CARDS? PAYMENT'),
    ('Investments', r'ZERODHA|GROWW|UPSTOX|ANGEL ?ONE|ANGEL ?BROKING|MUTUAL ?FUND|\bMF\b|\bSIP\b|\bNPS\b|\bPPF\b'
                    r'|INDMONEY|PAYTM ?MONEY|\bICCL\b|NSE ?CLEARING|INDIAN CLEARING|KUVERA|SMALLCASE|DHAN\b|\bFD\b|\bRD\b'),
    ('Rent', r'\bRENT\b|NOBROKER(?!HOOD)|NO ?BROKER(?!HOOD)|NESTAWAY|HOUSING\.COM'),
    ('Groceries', r'ZEPTO|BLINKIT|GROFERS|BIG ?BASKET|\bBBNOW\b|INSTAMART|SWIGGYINST|\bD ?MART\b|DMART|AVENUE SUPERMART|JIOMART'
                  r'|MORE RETAIL|SPENCER|RELIANCE (FRESH|SMART|RETAIL)|NATURE ?S BASKET|SUPERMARKET|KIRANA|GROCER'
                  r'|MILKBASKET|COUNTRY ?DELIGHT|LICIOUS|FRESHTOHOME|DUNZO|STAR BAZAAR|SUPER ?MARKET|PROVISION'
                  r'|GENERAL STORE|FRUITS?\b|VEGETABLES?|NAMDHARI|RATNADEEP|HERITAGE FRESH'),
    ('Food & Dining', r'SWIGGY|ZOMATO|EATSURE|DOMINO|PIZZA|MCDONALD|\bKFC\b|BURGER|STARBUCKS|\bCAFE|CAFFE|COFFEE'
                      r'|CHAAYOS|RESTAURANT|BIRYANI|BAKERY|BAKERS|HALDIRAM|BARBEQUE|\bFOODS?\b|DHABA|SUBWAY'
                      r'|DUNKIN|THIRD WAVE|BLUE TOKAI|BEHROUZ|FAASOS|\bBOX8\b|SWEETS|ICE ?CREAM|KITCHEN'
                      r'|\bSWISH\b|TUCK ?SHOP|PANCAKE|DOUGH|\bTEA\b|\bCHAI\b|JUICE|TIFFIN|CANTEEN|DARSHINI'
                      r'|\bMESS\b|IDLI|DOSA|BHAVAN|BISTROBYBL|SAGAR\b.*(HOTEL|REST)|EATERY|DINER|BISTRO|\bBAR\b|BREW|SNACK'
                      r'|\bVEG\b.*\bREST\b|\bREST\b$|PURE VEG|\bDHABA\b|NXTMEAL'),
    ('Entertainment & Subscriptions', r'NETFLIX|HOTSTAR|DISNEY|PRIME ?VIDEO|AMAZON ?PRIME|SPOTIFY|YOUTUBE|GOOGLE ?PLAY'
                                      r'|APPLE\.COM|ITUNES|SONY ?LIV|ZEE5|JIO ?CINEMA|BOOK ?MY ?SHOW|\bPVR\b|\bINOX\b'
                                      r'|CINEPOLIS|STEAM|PLAYSTATION|AUDIBLE|GAANA|WYNK|OPENAI|CHATGPT'
                                      r'|\bDISTRICT\b|MOVIE|CINEMA|THEATRE|PAYTM INSIDER|SKILLBOX'),
    ('Transport & Travel', r'\bUBER\b|\bOLA\b|OLACABS|OLA ?CABS|RAPIDO|IRCTC|REDBUS|MAKEMYTRIP|\bMMT\b|GOIBIBO'
                           r'|CLEARTRIP|YATRA|IXIGO|INDIGO|INTERGLOBE|AIR ?INDIA|AKASA|SPICEJET|VISTARA|\bMETRO\b'
                           r'|FASTAG|\bNETC\b|PETROL|\bFUEL|\bHPCL\b|\bBPCL\b|\bIOCL?\b|INDIAN ?OIL|BHARAT PETROLEUM'
                           r'|HINDUSTAN PETROLEUM|\bSHELL\b|PARKING|BLUSMART|NAMMA ?YATRI|AIRBNB|\bOYO\b|AGODA|BOOKING\.COM'
                           r'|HOSTEL|ZOSTEL|MOUSTACHE|\bRESORTS?\b|PAYTMBUS|TRAVEL1PAY'),
    ('Bills & Recharges', r'ELECTRICITY|BESCOM|MSEDCL|TATA ?POWER|ADANI ?(ELEC|POWER)|\bBSES\b|\bTNEB\b|TANGEDCO|\bCESC\b'
                          r'|TORRENT ?POWER|UPPCL|\bKSEB\b|\bWATER\b|BWSSB|\bGAS\b|INDANE|MAHANAGAR GAS|\bIGL\b'
                          r'|\bAIRTEL\b|\bJIO\b|VODAFONE|\bVI MOBIL|PAYBIL|VIPOS|BSNL|ACT ?FIBERNET|ACT ?BROADBAND|HATHWAY|TATA ?PLAY|TATA ?SKY'
                          r'|DISH ?TV|BROADBAND|RECHARGE|POSTPAID|PREPAID|\bBBPS\b|MAINTENANCE|MYGATE|NOBROKERHOOD'
                          r'|INSURANCE|\bLIC\b|POLICYBAZAAR|ACKO|DIGIT INSUR'),
    ('Personal Care', r'SALON|PARLOU?R|\bSPA\b|BARBER|UNISEX|NATURALS|LAKME|GREEN TRENDS|YLG|BODYCRAFT|JAWED HABIB'
                      r'|NYKAA|PURPLLE|MAMAEARTH|SUGAR COSMETICS|COSMETIC|BEAUTY|GROOMING|URBAN ?COMPANY|URBANCLAP'),
    ('Health', r'PHARMACY|PHARMA|PHARM\b|PHARM|WELLNE|WELLNESS|APOLLO|MEDPLUS|NETMEDS|PHARMEASY|\b1 ?MG\b|HOSPITAL|CLINIC|DIAGNOSTIC|PATH ?LAB'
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

# Short descriptions of each built-in category, given to the AI model so it knows
# what each one means (generic words only; brands are handled by the rules).
CATEGORY_HINTS = {
    'Food & Dining': 'restaurants, cafes, coffee shops, bakeries, sweet shops, snacks, food delivery apps, tiffin, dhaba',
    'Groceries': 'supermarkets, hypermarkets, kirana and provision stores, quick-commerce grocery apps, fruits, vegetables, milk',
    'Shopping': 'clothing, fashion, footwear, electronics, online marketplaces, gifts, home goods, stationery, eyewear',
    'Bills & Recharges': 'electricity, water, gas, mobile prepaid/postpaid recharge, broadband, DTH, insurance premiums, society maintenance',
    'Rent': 'house rent, PG/hostel rent paid monthly, rental platforms',
    'Transport & Travel': 'cabs, auto, bike taxis, metro, bus and train tickets, flights, hotels, hostels, fuel/petrol pumps, tolls, parking',
    'Entertainment & Subscriptions': 'movies, OTT streaming, music apps, events, gaming, app store subscriptions',
    'Health': 'hospitals, clinics, doctors, pharmacies, diagnostic labs, gyms and fitness, eye care',
    'Personal Care': 'salons, spas, barbers, beauty and cosmetics, home beauty services',
    'Loan EMI': 'loan EMIs and repayments',
    'Credit Card Payment': 'paying a credit card bill',
    'Investments': 'stock brokers, mutual funds, SIPs, deposits',
    'Friends & Family': 'money to friends or relatives',
    'To a Person': "payment to an individual's name",
    'Cash Withdrawal': 'ATM cash withdrawals',
    'Other': 'couriers, government fees, anything else',
}

# Categories the model may not assign: the rules recognise the real cases (ATM,
# EMI, card bills, rent platforms, brokers...) far more reliably, and whether a
# person is a friend is the user's call. Such model answers become "Needs review".
_UNTRUSTED_MODEL_CATEGORIES = {'Credit Card Payment', 'Cash Withdrawal', 'Friends & Family', 'To a Person',
                               'Loan EMI', 'Income', 'Investments', 'Rent'}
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
    r'|PHARMACY|DAIRY|BAKES|SWEETS?|TEA|CHAI|JUICE|TECHNO\w*|LOGISTICS|COURIER|EXPORTS?|IMPORTS?|HOUSE|POINT|HUB'
    r'|SHOES?|FOOTWEAR|GARMENTS?|TAILORS?|OPTICALS?|WATCH\w*|GIFTS?|TOYS|BOOKS?|FURNITURE|PAINTS?|MOTORS?|AUTO|CABS?)\b')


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
    structured = _structured_payee(description)
    if structured:
        return _HONORIFIC.sub('', structured.upper())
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


_REFUND = re.compile(r'^UPI/(?:REF|DRC)/', re.IGNORECASE)
_STRUCTURED_PAYEE = [
    # SBI-style UPI: UPI/DR/<ref>/<NAME>/<BANK>/<UPI id>/<note>
    re.compile(r'^UPI/(?:DR|CR|DRC|REF)/\d+/([^/]*[A-Za-z][^/]*)/'),
    # NEFT/IMPS lines like NEFT*ICIC0099999*IN2262...*LARSEN AND TOUB
    re.compile(r'^(?:NEFT|IMPS|RTGS)\*[^*]*\*[^*]*\*([^*]*[A-Za-z][^*]*)$'),
]


def _structured_payee(description):
    if _REFUND.match((description or '').strip()):
        return 'UPI Refund'
    for pattern in _STRUCTURED_PAYEE:
        match = pattern.match((description or '').strip())
        if match:
            name = re.sub(r'\s+', ' ', match.group(1)).strip()
            if re.search(r'[A-Za-z]{2}', name):
                return name
    return None


# UPI IDs of shop QR codes / payment terminals (Paytm, PhonePe "Q..." codes,
# BharatPe, GPay business, Vyapar, Razorpay, PayU...). Paying one of these means
# paying a shop, even when the shop is listed under its owner's name.
_SHOP_UPI_ID = re.compile(
    r'^(PAYTM\.|PAYTMQR|PAYTM-|BHARATPE|Q\d{5,}|GPAY-\d|VYAPAR|PINELAB|EZETAP|MSWIPE|\.?RZP|RAZORPAY|'
    r'YESPAY|IPOS|PAYU|CASHFREE|EASEBUZZ|BHARATQR|PHONEPE\.|MAB\.|STQ|SWIGGY|ZOMATO|BLINKIT|GROFERS)',
    re.IGNORECASE)
_SHOP_NOTE = re.compile(r'BHARATPE|PAY TO .* ME\b|MERCHANT|QR', re.IGNORECASE)
_SBI_UPI = re.compile(r'^UPI/(?:DR|CR|DRC|REF)/\d+/([^/]*)/([A-Z0-9]{4})/([^/]*)/?(.*)$', re.IGNORECASE)


def _id_is_own_name(handle, payee):
    """A personal UPI ID usually starts with the person's name ("aniketmore" for
    "Aniket S"). Only counts when the payee itself looks like a person's name."""
    first = re.sub(r'[^A-Z]', '', (payee or '').split(' ')[0].upper())
    return (len(first) >= 4 and handle.upper().startswith(first[:5])
            and looks_like_person((payee or '').upper()))


def upi_parts(description):
    """Split a UPI narration into payee, bank, UPI ID and note, and judge whether
    the UPI ID is a shop's QR code ('shop') or a person's own ID ('person').

    'UPI/DR/629887184656/VODAFON E/HSBC/viposvf@hs/Sent'
      -> {'payee': 'VODAFON E', 'bank': 'HSBC', 'upi_id': 'viposvf@hs', 'note': 'Sent', 'kind': None}
    """
    text = (description or '').strip()
    parts = {'payee': display_merchant(text), 'bank': '', 'upi_id': '', 'note': '', 'kind': None}
    m = _SBI_UPI.match(re.sub(r'\s*/\s*', '/', text))      # "Anilkuma/ YESB/..." -> "Anilkuma/YESB/..."
    if m:
        parts.update(bank=m.group(2), upi_id=m.group(3).strip(), note=m.group(4).strip())
    else:
        vpa = _VPA.search(text)
        if vpa:
            parts['upi_id'] = vpa.group(0)
    handle = parts['upi_id'].split('@')[0].strip('*').strip()
    if handle and (_SHOP_UPI_ID.match(handle) or _SHOP_NOTE.search(text)):
        parts['kind'] = 'shop'
    elif re.fullmatch(r'\d{10}', handle):
        parts['kind'] = 'person'            # a phone number used as a UPI ID
    elif _id_is_own_name(handle, parts['payee']):
        parts['kind'] = 'person'            # e.g. "abhishekm1" for payee "Abhishek"
    elif _SHOP_NOTE.search(text):
        parts['kind'] = 'shop'
    return parts


def display_merchant(description, company_name=None):
    """A readable name for who was paid, e.g. 'Swiggy' or 'Rahul Sharma'."""
    description = description or ''
    structured = _structured_payee(description)
    if structured:
        return _HONORIFIC.sub('', structured.upper()).title()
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


def _match_user_rule(upper, user_rules):
    # A saved keyword can be the raw text's words or the cleaned-up version that
    # merchant_key() produced (e.g. "ANBL BANGALORE" from "ATW-4386...-S1ANBL59-BANGALORE"),
    # so look in both forms of the description.
    texts = (upper, ' '.join(_clean_words(_PREFIX_NOISE.sub('', upper))), merchant_key(upper))
    # Longest keyword first, so "SWIGGY INSTAMART" beats "SWIGGY".
    ordered = sorted(user_rules, key=lambda r: -len(r[0] or ''))
    for keyword, category in ordered:
        if not keyword:
            continue
        pattern = r'(?<![A-Z0-9])' + re.escape(keyword.upper()) + r'(?![A-Z0-9])'
        if any(re.search(pattern, text) for text in texts):
            return category
    # Different banks shorten names differently: SBI keeps 8 letters ("NEW DOLP"),
    # HDFC 20 ("NEW DOLPHIN ENTERPRI"). Treat them as the same payee when one name
    # starts with the other (letters only, at least 6 of them in common).
    payee = re.sub(r'[^A-Z0-9]', '', texts[2])
    if len(payee) >= 6 and '@' not in texts[2]:
        for keyword, category in ordered:
            saved = re.sub(r'[^A-Z0-9]', '', (keyword or '').upper())
            if len(saved) >= 6 and '@' not in (keyword or '') and (saved.startswith(payee) or payee.startswith(saved)):
                return category
    return None


def match_rules(description, user_rules=()):
    """Return (category, source) from rules only, or (None, None)."""
    upper = (description or '').upper()
    category = _match_user_rule(upper, user_rules)
    if category:
        return category, 'your_rule'
    # Banks wrap long text and split names ("VODAFON" + "E"), so brand rules also
    # look at the payee name with the spaces removed.
    squashed = re.sub(r'\s+', '', display_merchant(description).upper())
    for category, pattern in _COMPILED_RULES:
        if pattern.search(upper) or pattern.search(squashed):
            return category, 'rule'
    return None, None


def model_categories(extra=()):
    """[(name, description)] the AI model picks from: the built-in categories, then
    the user's own (extra = [(name, description)], e.g. "Pets": "pet food & vet")."""
    builtin = [(name, CATEGORY_HINTS.get(name, '')) for name in CATEGORY_NAMES if name != 'Income']
    known = {name.lower() for name, _ in builtin} | {'income'}
    return builtin + [(name, hint or '') for name, hint in extra if name.lower() not in known]


def categorize_rows(rows, user_rules=(), use_model=True, categories=None):
    """Categorize parsed statement rows in place.

    Each row needs 'description' and 'type' ('expense' or 'income'). Adds
    'category', 'source' (your_rule / rule / person / ai / credit / none),
    'merchant' and 'rule_key'. `categories` is what the AI model may choose
    from (default: the built-in ones); see model_categories().
    """
    categories = categories or model_categories()
    model_cache = {}
    model_error = None
    for row in rows:
        description = row['description']
        category, source = match_rules(description, user_rules)

        if category is None and row['type'] == 'income':
            category, source = 'Income', 'credit'

        parts = upi_parts(description)
        payee = parts['payee']
        is_shop = parts['kind'] == 'shop'

        # A payment to someone's name: we can't tell a tea stall from a friend,
        # so file it under "To a Person" and let the user decide. Not when the UPI
        # ID shows it was a shop's QR code: the AI gets to judge those.
        if category is None and not is_shop and looks_like_person(description):
            category, source = 'To a Person', 'person'

        # Same for a bank narration whose payee is clearly a person (a full name,
        # or a phone number as the UPI ID): don't let the AI guess for people.
        if (category is None and row['type'] == 'expense' and not is_shop
                and (parts['kind'] == 'person' or (len(payee.split()) >= 2 and looks_like_person(payee)))):
            category, source = 'To a Person', 'person'

        if category is None and use_model and model_error is None:
            # The model reads the bank's own text, the payee, the UPI ID, whether it
            # was a shop's QR code, and the amount.
            cleaned = re.sub(r'\s+', ' ', description).strip()[:200]
            context = []
            if parts['upi_id']:
                context.append(f"UPI ID: {parts['upi_id']}")
            if is_shop:
                context.append("paid at a shop's QR code")
            if row.get('amount'):
                context.append(f"amount: Rs {row['amount']:,.0f}")
            context = ' | '.join(context)
            cache_key = (cleaned, context)
            if cache_key not in model_cache:
                try:
                    import txn_classifier
                    model_cache[cache_key] = txn_classifier.classify(cleaned, payee, categories, context)
                except Exception as exc:  # model missing / failed: fall back to "Needs review"
                    model_error = str(exc)
                    model_cache[cache_key] = None
            guess = model_cache[cache_key]
            if guess == 'To a Person' and row['type'] == 'expense':
                category, source = 'To a Person', 'person'      # the model thinks it's a person's name
            elif guess and guess not in _UNTRUSTED_MODEL_CATEGORIES and guess != 'Other':
                category, source = guess, 'ai'

        # Bank narrations (UPI-RAMESH KUMAR-paytmqr..@ptys-...): if the AI had
        # no confident answer and the payee name looks like a person, use To a Person.
        if (category is None and row['type'] == 'expense' and not is_shop
                and looks_like_person(display_merchant(description))):
            category, source = 'To a Person', 'person'

        if category is None:
            category, source = 'Other', 'none'

        # Credits stay Income unless one of your own rules says otherwise.
        if row['type'] == 'income' and source not in ('your_rule',):
            category, source = 'Income', 'credit'

        row['category'] = category
        row['source'] = source
        row['merchant'] = display_merchant(description)
        row['rule_key'] = merchant_key(description)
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
