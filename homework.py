from http import HTTPStatus
import logging
import os
import random
import sys
import time

from dotenv import load_dotenv
import requests
import vk_api
from vk_api.exceptions import ApiError


load_dotenv()

PRACTICUM_TOKEN = os.getenv('YANDEX_PRACTICUM_TOKEN')
VK_TOKEN = os.getenv('TOKEN_VK')
VK_USER_ID = os.getenv('USER_ID_VK')

RETRY_PERIOD = 600
ENDPOINT = 'https://practicum.yandex.ru/api/user_api/homework_statuses/'
HEADERS = {'Authorization': f'OAuth {PRACTICUM_TOKEN}'}


HOMEWORK_VERDICTS = {
    'approved': 'Работа проверена: ревьюеру всё понравилось. Ура!',
    'reviewing': 'Работа взята на проверку ревьюером.',
    'rejected': 'Работа проверена: у ревьюера есть замечания.'
}

logger = logging.getLogger('homework')
logger.setLevel(logging.DEBUG)

handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(logging.Formatter(
    '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
))
logger.addHandler(handler)


class EndpointUnavailableError(Exception):
    """Эндпоинт API недоступен."""


class EndpointResponseError(Exception):
    """Эндпоинт API вернул некорректный ответ."""


class MissingKeysError(Exception):
    """В ответе API отсутствуют ожидаемые ключи."""


class UnexpectedStatusError(Exception):
    """Обнаружен неожиданный статус домашней работы в ответе API."""


def check_tokens():
    """Проверяет наличие всех необходимых токенов и ID.

    Программа не может запуститься, если хотя бы один из них
    не задан в переменных окружения.
    """
    tokens = (
        ('PRACTICUM_TOKEN', PRACTICUM_TOKEN),
        ('VK_TOKEN', VK_TOKEN),
        ('VK_USER_ID', VK_USER_ID),
    )
    missing = []
    for name, value in tokens:
        if value is None:
            logger.critical(f'{name} не задан')
            missing.append(name)
    if missing:
        raise ValueError(f'Отсутствуют переменные окружения: '
                         f'{", ".join(missing)}')


def send_message(vk, message):
    """
    Отправка полученного с API Yandex Practicum сообщения о домашке.

    Получатель - VK пользователь.
    Отправка cообщения пользователю через тестового VK бота
    """
    try:
        logger.debug('Отправка сообщения в VK: %s', message)
        vk.messages.send(
            user_id=VK_USER_ID,
            message=message,
            random_id=random.randint(0, 100000)
        )
        logger.debug('Сообщение отправлено: %s', message)
        return True
    except (ApiError, requests.exceptions.RequestException) as error:
        logger.error('Ошибка отправки сообщения в VK: %s', error)
        return False
    except Exception as error:
        logger.error('Неожиданная ошибка отправки в VK: %s', error)
        return False


def get_api_answer(timestamp):
    """
    Запрос к единственному эндпоинту API сервиса Практикум Домашка.

    В случае успешного запроса функция возвращает ответ API,
    приведя его из формата JSON к типам данных Python.
    """
    payload = {'from_date': timestamp}
    logger.debug('Отправка запроса к API: %s, параметры: %s', ENDPOINT,
                 payload)

    try:
        homework_statuses = requests.get(
            url=ENDPOINT,
            headers=HEADERS,
            params=payload,
            timeout=10
        )
    except (requests.exceptions.ConnectionError,
            requests.exceptions.Timeout, requests.RequestException) as error:
        raise EndpointUnavailableError(
            f'Эндпоинт недоступен: {error}'
        ) from error

    if homework_statuses.status_code != HTTPStatus.OK:
        raise EndpointResponseError(
            f'Эндпоинт вернул код {homework_statuses.status_code}'
        )

    return homework_statuses.json()


def check_response(response):
    """
    Проверяет ответ API на соответствие документации.

    Урок «API сервиса Практикум Домашка»
    """
    if not isinstance(response, dict):
        raise TypeError(
            f'Ожидался словарь, получен {type(response).__name__}'
        )

    if "homeworks" in response:
        logger.debug('Логируем current_date: %s', response.get('current_date'))
        list_of_homeworks = response.get('homeworks')
        if not isinstance(list_of_homeworks, list):
            raise TypeError('В ответе API домашки под ключом homeworks '
                            'данные приходят не в виде списка.')
        else:
            return list_of_homeworks

    else:
        raise MissingKeysError(
            'В ответе API отсутствует ключ "homeworks"'
        )


def parse_status(homework):
    """Проверка статусов домашней работы."""
    if 'status' not in homework:
        raise KeyError("В ответе API нет ключа 'status'")

    status = homework['status']

    if 'homework_name' not in homework:
        raise KeyError("В ответе API нет ключа 'homework_name'")

    homework_name = homework['homework_name']

    if status in HOMEWORK_VERDICTS:
        verdict = HOMEWORK_VERDICTS[status]
        return (f'Изменился статус проверки работы "{homework_name}". '
                f'{verdict}')
    raise UnexpectedStatusError(f'Неожиданный статус работы, "{status}"')


def main():
    """Основная логика работы бота."""
    check_tokens()

    # Создаем сессию для бота
    vk_session = vk_api.VkApi(token=VK_TOKEN)
    vk = vk_session.get_api()
    timestamp = int(time.time())
    sent_messages_error = None

    while True:
        try:
            response = get_api_answer(timestamp)
            homeworks = check_response(response)
            if homeworks != []:
                homework = homeworks[-1]
                message = parse_status(homework)
                if send_message(vk, message):
                    timestamp = response.get('current_date', timestamp)
            else:
                logger.debug("Новых работ нет")

        except Exception as error:
            logger.error("Ошибка: %s", error)
            message = f'Сбой в работе программы: {error}'
            if message != sent_messages_error:
                send_message(vk, message)
                sent_messages_error = message

        finally:
            time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        logger.critical('Программа завершена с ошибкой: %s', error)
        sys.exit(1)
