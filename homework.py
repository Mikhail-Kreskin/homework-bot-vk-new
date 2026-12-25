import logging
import os
import random
import requests
import sys
import time
import vk_api

from dotenv import load_dotenv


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


def check_tokens():
    """Проверяет наличие всех необходимых токенов и ID.

    Программа не может запуститься, если хотя бы один из них
    не задан в переменных окружения.
    """
    if PRACTICUM_TOKEN is None:
        logger.critical('PRACTICUM_TOKEN не задан')
        return False
    elif VK_TOKEN is None:
        logger.critical('VK_TOKEN не задан')
        return False
    elif VK_USER_ID is None:
        logger.critical('VK_USER_ID не задан')
        return False
    else:
        return True


def send_message(vk, message):
    """
    Отправка полученного с API Yandex Practicum сообщения о домашке.

    Получатель - VK пользователь.
    Отправка cообщения пользователю через тестового VK бота
    """
    try:
        vk.messages.send(
            user_id=VK_USER_ID,
            message=message,
            random_id=random.randint(0, 100000)
        )
        logger.debug('Сообщение отправлено: %s', message)
    except Exception as error:
        logger.error('Ошибка отправки сообщения в VK: %s', error)


def get_api_answer(timestamp):
    """
    Запрос к единственному эндпоинту API сервиса Практикум Домашка.

    В случае успешного запроса функция возвращает ответ API,
    приведя его из формата JSON к типам данных Python.
    """
    payload = {'from_date': timestamp}

    try:
        homework_statuses = requests.get(
            url=ENDPOINT,
            headers=HEADERS,
            params=payload,
            timeout=10
        )
    except requests.exceptions.RequestException as error:
        raise RuntimeError(f'Эндпоинт недоступен: {error}') from error

    if homework_statuses.status_code != 200:
        raise RuntimeError(
            f'Эндпоинт вернул статус {homework_statuses.status_code}: '
            f'{homework_statuses.text[:200]}'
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

    if not isinstance(response.get('homeworks'), list):
        raise TypeError('В ответе API домашки под ключом homeworks '
                        'данные приходят не в виде списка.')

    if "homeworks" in response and "current_date" in response:
        if response.get('homeworks') == []:
            logger.debug("Новых работ нет")
            return None
        else:
            return response.get('homeworks')[-1]
    else:
        raise RuntimeError("Отсутствуют ожидаемые ключи в ответе API")


def parse_status(homework):
    """Проверка статусов домашней работы."""
    if homework['status'] is None:
        logger.debug("Новых статусов нет")

    if 'homework_name' not in homework:
        raise KeyError("В ответе API нет ключа 'homework_name'")

    if homework['status'] in HOMEWORK_VERDICTS:
        homework_name = homework['homework_name']
        verdict = HOMEWORK_VERDICTS[homework['status']]
        return (f'Изменился статус проверки работы "{homework_name}". '
                f'{verdict}')
    else:
        raise RuntimeError("Неожиданный статус домашней работы, "
                           "обнаруженный в ответе API")


def main():
    """Основная логика работы бота."""
    # Создаем сессию для бота
    vk_session = vk_api.VkApi(token=VK_TOKEN)
    vk = vk_session.get_api()
    timestamp = int(time.time())
    sent_messages = set()
    sent_messages_error = None

    while True:
        try:
            if not check_tokens():
                break
            else:
                response = get_api_answer(timestamp)
                homework = check_response(response)
                if homework is not None:
                    message = parse_status(homework)
                    if message not in sent_messages:
                        send_message(vk, message)
                        sent_messages.add(message)

        except Exception as error:
            logger.error("Ошибка: %s", error)
            message = f'Сбой в работе программы: {error}'
            if message != sent_messages_error:
                send_message(vk, message)
                sent_messages_error = message

        time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    main()
