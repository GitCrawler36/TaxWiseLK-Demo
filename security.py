"""Privacy controls used by the web app before invoking an AI provider."""

import re
import unicodedata

EMAIL = re.compile(r"[\w.!#$%&'*+/=?^\x60{|}~-]+\s*@\s*(?:[\w-]+\.)+[\w-]+")
PHONE = re.compile(
    r"(?<!\d)(?:(?:\+\s*94|0094|94)[ .()\-]*(?:\(0\)[ .()\-]*)?|0[ .()\-]*)"
    r"(?:\d[ .()\-]*){8}\d(?!\d)"
)
NIC = re.compile(r"(?<!\d)(?:\d{12}|\d{9}\s*[vx])(?![a-z0-9])", re.IGNORECASE)
TIN = re.compile(r"(?<!\d)\d{9}(?!\d)")
NIC_FIELD = re.compile(r"(?:[0-9]{12}|[0-9]{9}[VX])", re.IGNORECASE)
TIN_FIELD = re.compile(r"[0-9]{9}")
QUESTION_LIMIT = 500


def normalize(text):
    return "".join(
        char for char in unicodedata.normalize("NFKC", text)
        if unicodedata.category(char) != "Cf"
    )


def redact(text, full_name=""):
    text = normalize(text)
    name = normalize(full_name).split()
    if name:
        name_pattern = r"\s+".join(re.escape(part) for part in name)
        named_contact = rf"(?P<email>{EMAIL.pattern})|(?P<name>(?<!\w){name_pattern}(?!\w))"
        text = re.sub(
            named_contact, lambda match: "[EMAIL]" if match.lastgroup == "email" else "[NAME]",
            text, flags=re.IGNORECASE,
        )
    else:
        text = EMAIL.sub("[EMAIL]", text)
    # Longer patterns must match before the nine-digit TIN.
    for pattern, replacement in ((NIC, "[NIC]"), (PHONE, "[PHONE]"), (TIN, "[TIN]")):
        text = pattern.sub(replacement, text)
    return text


def mask_identifier_amounts(value, identifiers):
    """Mask amounts that reproduce a numeric identifier from the profile."""
    if isinstance(value, dict):
        return {key: mask_identifier_amounts(item, identifiers) for key, item in value.items()}
    if isinstance(value, list):
        return [mask_identifier_amounts(item, identifiers) for item in value]
    if isinstance(value, (int, float)):
        return identifiers.get(str(abs(int(value))), value)
    return value
