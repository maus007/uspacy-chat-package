class UspacyChatError(Exception):
    pass


class AuthError(UspacyChatError):
    pass


class ApiError(UspacyChatError):
    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        super().__init__(f"[{status_code}] {message}")
