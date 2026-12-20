import re


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?[\d\s\-\(\)]{10,20}$")

EMAIL_WORDS = ("email", "e-mail", "mail", "почта")
PHONE_WORDS = ("phone", "tel", "mobile", "fax", "телефон")
PII_WORDS = (
    "email", "phone", "fax", "firstname", "lastname", "fullname",
    "address", "birth", "passport", "ssn", "inn", "snils"
)


def to_text(value):
    if value is None:
        return ""
    return str(value).strip()


def looks_like_email(value):
    text = to_text(value)
    return bool(text) and ("@" in text) and bool(EMAIL_RE.match(text) or "@" in text)


def looks_like_phone(value):
    text = to_text(value)
    digits = re.sub(r"\D", "", text)

    if len(digits) < 10 or len(digits) > 15:
        return False

    return bool(PHONE_RE.match(text))


def detect_tags(column_name, values):
    tags = []
    name = column_name.casefold()
    texts = [to_text(value) for value in values if to_text(value)]

    email_by_name = any(word in name for word in EMAIL_WORDS)
    phone_by_name = any(word in name for word in PHONE_WORDS)
    email_by_value = any(looks_like_email(value) for value in texts)
    phone_by_value = any(looks_like_phone(value) for value in texts)

    if email_by_name or email_by_value:
        tags.append("email")

    if phone_by_name or phone_by_value:
        tags.append("phone")

    if tags or any(word in name for word in PII_WORDS):
        tags.append("pii")

    return tags


def calc_stats(values):
    total = len(values)
    empty = 0
    filled = []

    for value in values:
        if value is None or to_text(value) == "":
            empty += 1
        else:
            filled.append(value)

    unique_values = set()

    for value in filled:
        unique_values.add(to_text(value))

    stats = {
        "null_count": empty,
        "unique_count": len(unique_values),
        "min": None,
        "max": None
    }

    numbers = []

    for value in filled:
        try:
            numbers.append(float(value))
        except (TypeError, ValueError):
            numbers = []
            break

    if numbers:
        stats["min"] = min(numbers)
        stats["max"] = max(numbers)
    elif filled:
        texts = sorted(to_text(value) for value in filled)
        stats["min"] = texts[0]
        stats["max"] = texts[-1]

    if total == 0:
        stats["null_count"] = 0

    return stats
