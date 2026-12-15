from os.path import exists
import os
import itertools
import re as regex
from json import load, dump, JSONDecodeError
from secrets import token_hex
from connectors.discord import DiscordWebhook
from datetime import datetime, timedelta
from time import monotonic
from dataclasses import dataclass
from collections import deque
from typing import TypeVar, Generic, Iterable, Any
from threading import RLock
import traceback

import logging

SCP_REGEX = regex.compile(r"SCP-\d+(-\S+)?", regex.IGNORECASE)

DEFAULT_CONFIG = {
    "SECRET_KEY": token_hex(24),
    "DEBUG": False
}

def ensure_config(filename: str) -> bool:
    if exists(filename):
        try:
            with open(filename) as file:
                _ = load(file)
                logging.info('Config file loaded')
                return True
        except JSONDecodeError:
            logging.error("Config file is malformed")
            return False
    else:
        logging.warning('Config file not found, creating new')
        try:
            with open(filename, "w") as file:
                dump(DEFAULT_CONFIG, file)
                return True
        except Exception as e:
             logging.error("Unable to create config file")
             return False
        
def config_has_key(config: dict, key: str, check_true = False) -> bool:
    """
    Checks whether a key exists in a nested dict

    the key parameter is formatted as "subkey1.subkey2.subkey3"

    if the check_true argument is set to True, the key must exist and also contain a truthy value
    """
    keys = key.split('.')
    subkey = config
    for k in keys:
        subkey = subkey.get(k)
        if not subkey: 
            return False
    if not check_true:
        return True
    else:
        return bool(subkey)

def count_files_rec(dir: str | os.PathLike) -> int:
    """
    Recursively counts the files contained in dir and all its subdirectories
    """
    # Ignore the root and dirs tuples that os.walk returns and empty the generator into a list
    file_list = [file for _, _, file in os.walk(dir)]
    # There's one list for each directory so we have to flatten them
    flat_list = itertools.chain.from_iterable(file_list)
    # itertools.chain gives us a generator again because this language is silly
    # empty it into a list again and return the length
    return len(list(flat_list))

def is_mainlist_scp(name: str):
    return bool(SCP_REGEX.fullmatch(name))

class DiscordErrorHandler(logging.Handler):
    def __init__(self):
        super().__init__()
        self._webhook: DiscordWebhook = None
        self._enabled = False

    def set_webhook(self, webhook: DiscordWebhook):
        self._webhook = webhook
        self._enabled = True
        self._last_sent = datetime(1970, 1, 1)

    def emit(self, record):
        if not self._enabled: 
            return
        if(record.levelno >= logging.ERROR):
            if((datetime.now() - self._last_sent).total_seconds() < 10800):
                logging.info("Not sending error report to prevent webhook spam")
                return
            self._last_sent = datetime.now()
            current_log = open(os.path.join(os.getcwd(), 'translatordb.log'), 'r', encoding='utf-8')
            last_lines = current_log.readlines()[-100:]
            self._webhook.send_text(f"```Chyba v modulu {record.module} - {record.message}\nProtokol aplikace a trasa zásobníku přiloženy ke zprávě.```",\
                                    files=[('log.txt', ''.join(last_lines)), ('stack_trace.txt', ''.join(traceback.format_stack()))])
            current_log.close()

R = TypeVar("R")

@dataclass
class Record(Generic[R]):
    timestamp: float
    content: R

class EventExpirationQueue(Generic[R]):
    """
    Thread-safe timed queue which automatically (lazy) removes expired items
    """

    def __init__(self, expiration_s: float = 60, data: Iterable[R] | None = None) -> None:
        self._expire_in = expiration_s
        self._lock = RLock()
        if data:
            self._data: deque[Record[R]] = deque((Record(monotonic(), d)) for d in data)
        else:
            self._data = deque()

    def _remove_expired(self):
        with self._lock:
            while self._data and self._data[0].timestamp < monotonic() - self._expire_in:
                self._data.popleft()

    def add_event(self, event: R) -> None:
        with self._lock:
            self._data.append(Record(monotonic(), event))
            self._remove_expired()

    def count(self) -> int:
        with self._lock:
            self._remove_expired()
            return len(self._data)

    def pop_newest(self) -> R:
        with self._lock:
            return self._data.pop().content

    def pop_oldest(self) -> R:
        with self._lock:
            return self._data.popleft().content