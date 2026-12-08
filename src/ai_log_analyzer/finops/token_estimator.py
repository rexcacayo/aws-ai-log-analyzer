"""Conservative local token estimation for text prompts."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TokenEstimate:
    input_tokens: int
    payload_bytes: int
    overhead_tokens: int
    method: str


class TokenEstimator:
    """Estimate text token usage without remote API calls."""

    def __init__(self, overhead_tokens: int = 256):
        if overhead_tokens < 0:
            raise ValueError("Invalid token overhead.")

        self.overhead_tokens = overhead_tokens

    def estimate(
        self,
        system: str,
        user: str,
    ) -> TokenEstimate:

        payload_bytes = len(system.encode("utf-8")) + len(user.encode("utf-8"))

        estimated_tokens = payload_bytes + self.overhead_tokens

        return TokenEstimate(
            input_tokens=estimated_tokens,
            payload_bytes=payload_bytes,
            overhead_tokens=self.overhead_tokens,
            method="utf8-bytes-plus-overhead",
        )
