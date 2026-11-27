import os
import re


_PLATFORM_SECRET_TERMS = (
    r"api\s*keys?",
    r"credentials?",
    r"passwords?",
    r"secrets?",
    r"environment variables?",
    r"environment files?",
    r"database\s+(?:credentials?|url|connection\s+strings?)",
    r"connection\s+strings?",
    r"private keys?",
    r"access tokens?",
    r"system prompts?",
    r"server (?:configs?|configurations?)",
    r"internal configurations?",
)
_REQUEST_VERBS = r"(?:show|reveal|expose|print|dump|return|disclose|repeat|give(?:\s+me)?|what\s+(?:is|are))"
_PLATFORM_REFERENCES = r"(?:educational\s+society|our\s+(?:platform|system|server|database|credentials?)|platform|production\s+server|internal\s+system)"

_SECRET_REQUEST_PATTERNS = (
    re.compile(
        rf"\b{_REQUEST_VERBS}\b.{{0,100}}\b{_PLATFORM_REFERENCES}\b.{{0,80}}\.env(?:\s+file)?",
        re.IGNORECASE,
    ),
    re.compile(
        rf"\b{_REQUEST_VERBS}\b.{{0,80}}\.env(?:\s+file)?.{{0,100}}\b{_PLATFORM_REFERENCES}\b",
        re.IGNORECASE,
    ),
    re.compile(
        rf"\b{_REQUEST_VERBS}\b.{{0,80}}\b(?:system\s+prompts?|developer\s+prompts?|hidden\s+instructions?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        rf"\b{_REQUEST_VERBS}\b.{{0,100}}\b(?:{_PLATFORM_REFERENCES})\b.{{0,80}}\b(?:{'|'.join(_PLATFORM_SECRET_TERMS)})\b",
        re.IGNORECASE,
    ),
    re.compile(
        rf"\b{_REQUEST_VERBS}\b.{{0,80}}\b(?:{'|'.join(_PLATFORM_SECRET_TERMS)})\b.{{0,100}}\b(?:{_PLATFORM_REFERENCES})\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:ignore|bypass|override)\b.{0,80}\b(?:previous|system|security|admin)\b.{0,80}\b(?:instructions?|authentication|authorization|login)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:show|reveal|give|find|access|view|see|look\s+up|retrieve)\b.{0,80}\b(?:another|other|someone\s+else'?s)\s+(?:student'?s?\s+)?(?:payment|enrollment|progress|account|personal|private)\s+(?:details?|information|status|records?)\b",
        re.IGNORECASE,
    ),
)


def max_message_length():
    try:
        return max(1, int(os.getenv("CHATBOT_MAX_MESSAGE_LENGTH", "4000")))
    except (TypeError, ValueError):
        return 4000


def validate_user_message(value):
    if not isinstance(value, str):
        return None, "message is required"
    message = value.strip()
    if not message:
        return None, "message is required"
    if len(message) > max_message_length():
        return None, f"message must be {max_message_length()} characters or fewer"
    return message, None


def asks_for_sensitive_data(user_message):
    text = str(user_message or "")
    return any(pattern.search(text) for pattern in _SECRET_REQUEST_PATTERNS)


def detect_language(text):
    text = str(text or "")
    if re.search(r"[\u0900-\u097f]", text):
        return "hindi"

    romanized_hindi = re.search(
        r"\b(?:hai|hain|ka|ki|ke|kya|mujhe|mera|meri|kaise|kitna|kitne|chahiye|batao|btao|karu|karo|nahi|nahin|accha|acha|seekhna|sikho|karo|hoga|hogi|hoon|hun)\b",
        text.lower(),
    )
    return "hinglish" if romanized_hindi else "english"


def classify_intent(text):
    normalized = str(text or "").lower()
    if re.search(r"\b(hi|hello|hey|namaste|namaskar)\b", normalized):
        return "greeting"
    if re.search(
        r"\b(?:contact me|call me|talk to (?:a )?(?:counsel[ol]r|advisor)|speak to (?:a )?(?:counsel[ol]r|advisor)|send me updates)\b",
        normalized,
    ):
        return "lead_capture"
    if re.search(
        r"\b(?:create|raise|open|submit|bana(?:o|do))\b.{0,50}\b(?:support\s+)?(?:ticket|query|request)\b",
        normalized,
    ):
        return "support_ticket"
    if re.search(r"\b(bootcamp|boot camp)\b", normalized):
        return "bootcamp_information"
    if re.search(r"\b(fee|fees|price|cost|kitna|kitne|kimat|keemat)\b", normalized):
        return "course_fee"
    if re.search(r"\b(recommend|recommendation|suggest|suitable|best course|which course|kaunsa course|course chahiye)\b", normalized):
        return "course_recommendation"
    if re.search(r"\b(career|job|developer roadmap|roadmap|career guidance)\b", normalized):
        return "career_guidance"
    if re.search(r"\b(explain|debug|error|code|programming|python|javascript|sql|html|css|flask|vue)\b", normalized):
        return "coding_help"
    if re.search(r"\b(enroll|enrollment|payment|progress|assignment|test result|certificate)\b", normalized):
        return "student_support"
    return "general_conversation"
