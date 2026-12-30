class EndpointUnavailableError(Exception):
    """Эндпоинт API недоступен."""


class EndpointResponseError(Exception):
    """Эндпоинт API вернул некорректный ответ."""


class MissingKeysError(Exception):
    """В ответе API отсутствуют ожидаемые ключи."""


class UnexpectedStatusError(Exception):
    """Обнаружен неожиданный статус домашней работы в ответе API."""


class MissingEnvVariablesError(Exception):
    """Не заданы необходимые переменные окружения."""
