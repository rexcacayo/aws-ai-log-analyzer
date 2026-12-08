"""Best-effort sensitive data redaction."""

import re
from ipaddress import IPv6Address


class DataSanitizer:
    """Redact common sensitive patterns from log text."""

    IPV6_CANDIDATE = re.compile(
        r"(?<![A-Za-z0-9_:])[0-9A-Fa-f:.]+(?:%[A-Za-z0-9_.-]+)?(?![A-Za-z0-9_:])"
    )

    PATTERNS = (
        (
            re.compile(
                r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----[\s\S]*?"
                r"-----END (?:[A-Z0-9]+ )*PRIVATE KEY-----"
            ),
            "[REDACTED_PRIVATE_KEY]",
        ),
        (
            re.compile(r"(\b[a-z][a-z0-9+.-]*://)[^/@\s:]+:[^/@\s]+@", re.IGNORECASE),
            r"\1[REDACTED_CREDENTIALS]@",
        ),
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
        (
            re.compile(r"(?<![0-9])[0-9]{12}(?![0-9])"),
            "[REDACTED_ACCOUNT_ID]",
        ),
    )

    @staticmethod
    def _redact_ipv6(match: re.Match[str]) -> str:
        value = match.group()
        if value.count(":") < 2:
            return value
        address = value.rstrip(".")
        try:
            IPv6Address(address)
        except ValueError:
            return value
        return "[REDACTED_IP]" + value[len(address) :]

    def sanitize(self, text: str) -> str:
        text = self.IPV6_CANDIDATE.sub(self._redact_ipv6, text)
        for pattern, replacement in self.PATTERNS:
            text = pattern.sub(replacement, text)

        return text
