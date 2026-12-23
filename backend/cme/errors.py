class CmeError(Exception):
    """Explicit error with a stable code from the section 8 contract."""
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code, self.detail = code, detail
