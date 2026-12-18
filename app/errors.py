"""One simple error type. Any tool can raise it; main.py turns it into the JSON error reply."""


class ToolError(Exception):
    # code must be one of: forbidden, not_found, invalid_request, needs_clarification
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message
