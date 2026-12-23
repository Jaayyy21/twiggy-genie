class AppError(Exception):
    """A business failure the caller can act on. REST and MCP both show these three fields."""

    def __init__(self, code: str, message: str, next_step: str, http_status: int = 409):
        super().__init__(message)
        self.code = code
        self.message = message
        self.next_step = next_step
        self.http_status = http_status

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message, "next_step": self.next_step}
