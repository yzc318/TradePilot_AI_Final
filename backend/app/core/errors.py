class AppError(Exception):
    def __init__(self, message: str, status_code: int, error_code: str, details: dict | None = None, retryable: bool = False):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.details = details
        self.retryable = retryable


class CustomerNotFound(AppError):
    def __init__(self):
        super().__init__("客户不存在，请重新选择客户", 404, "CUSTOMER_NOT_FOUND", {"field": "customer_id"})


class CheckNotFound(AppError):
    def __init__(self):
        super().__init__("判断记录不存在，请重新执行时机判断", 404, "CHECK_NOT_FOUND", {"field": "check_id"})


class KnowledgeDocumentNotFound(AppError):
    def __init__(self):
        super().__init__("知识库资料不存在，请刷新列表后重试", 404, "KNOWLEDGE_DOCUMENT_NOT_FOUND", {"field": "document_id"})


class InputConflict(AppError):
    def __init__(self, message: str):
        super().__init__(message, 422, "INPUT_CONFLICT")


class TimeInputError(AppError):
    def __init__(self, code: str, message: str, field: str, **details):
        super().__init__(message, 422, code, {"field": field} | details)
