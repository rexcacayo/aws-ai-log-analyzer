"""Best-effort sensitive data redaction."""

import re


class DataSanitizer:
    """Redact common sensitive patterns from log text."""

    PATTERNS = (
        (
            re.compile(
                r"\bBearer\s+[A-Za-z0-9._~+/\-=]+",
                re.IGNORECASE,
            ),
            "Bearer [REDACTED_TOKEN]",
        ),
        (
            re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
            "[REDACTED_AWS_KEY]",
        ),
        (
            re.compile(
                r"""(["']?(?:password|passwd|secret|token|"""
                r"""api[_-]?key|authorization|aws_secret_access_key)"""
                r"""["']?\s*[:=]\s*)"""
                r"""(?:"[^"]*"|'[^']*'|[^\s,;}]+)""",
                re.IGNORECASE,
            ),
            r"\1[REDACTED_SECRET]",
        ),
        (
            re.compile(
                r"\b[A-Za-z0-9._%+-]+"
                r"@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
            ),
            "[REDACTED_EMAIL]",
        ),
        (
            re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
            "[REDACTED_IP]",
        ),
    )

    def sanitize(self, text: str) -> str:
        for pattern, replacement in self.PATTERNS:
            text = pattern.sub(replacement, text)

        return text
