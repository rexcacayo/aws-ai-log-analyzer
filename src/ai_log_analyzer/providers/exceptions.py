"""Controlled exceptions for remote AI providers."""


class BedrockRequestError(RuntimeError):
    """A remote Bedrock request could not be completed."""

    def __init__(
        self,
        code: str,
        message: str,
        reservation_id: str,
    ):
        super().__init__(message)

        self.code = code
        self.reservation_id = reservation_id
