# Builtins
from ipaddress import ip_address
from urllib.parse import urlparse
from abc import ABC, abstractmethod
from logging import getLogger
from collections import defaultdict
from http import HTTPStatus
from dataclasses import dataclass

# External
import yaml
from flask import Flask, request, Request, abort
from flask_login import current_user, logout_user

# Internal
from constants import ScuttleHTTPStatus
from utils import EventExpirationQueue, config_has_key

log = getLogger(__name__)

@dataclass
class RequestMetadata:
    path_length: int
    param_length: int
    escaped_count: int

class FirewallError(Exception): pass

class FirewallTripwire(ABC):

    def __init__(self, name: str) -> None:
        super().__init__()
        self.name = name

    def __repr__(self) -> str:
        return self.info()

    @abstractmethod
    def check_request(self, req: Request) -> bool:
        pass

    def info(self) -> str:
        return f"Abstract Tripwire\nName:{self.name}"

class FirewallPathTripwire(FirewallTripwire):

    def __init__(self, name: str, paths: set[str] | str | None = None) -> None:
        super().__init__(name)
        if paths:
            if isinstance(paths, str):
                self._paths: set[str] = set()
                self._paths.add(paths)
            else:
                self._paths = paths
        else:
            self._paths = set()

    @staticmethod
    def from_yaml(path: str, key: str | None = None) -> FirewallPathTripwire:
        tw = FirewallPathTripwire(path)
        try:
            with open(path, 'r') as file:
                content = yaml.safe_load(file)
                if not key:
                    tw._paths.update(content)
                else:
                    tw._paths.update(content[key])
        except OSError as e:
            log.error(f"Config file {path} could not be opened")
            raise e
        except (yaml.YAMLError, KeyError) as e:
            log.error(f"Config file {path} is malformed ({e!r})")
            raise e
        except Exception as e:
            log.error(f"Error while loading {path}: {e!r}")
            raise e
        log.info(f"Loaded {len(tw._paths)} blocked paths from {path}")
        return tw

    def check_request(self, req: Request) -> bool:
        return request.path not in self._paths

    def info(self) -> str:
        return f"Path Tripwire: {len(self._paths)} paths"

class FirewallUATripwire(FirewallTripwire):

    def __init__(self, name: str, ua: set[str] | str | None = None) -> None:
        super().__init__(name)
        if ua:
            if isinstance(ua, str):
                self._agents: set[str] = set()
                self._agents.add(ua)
            else:
                self._agents = ua
        else:
            self._agents = set()

    @staticmethod
    def from_yaml(path: str, key: str | None = None) -> FirewallUATripwire:
        tw = FirewallUATripwire(path)
        try:
            with open(path, 'r') as file:
                content = yaml.safe_load(file)
                if not key:
                    tw._agents.update(content)
                else:
                    tw._agents.update(content[key])
        except OSError as e:
            log.error(f"Config file {path} could not be opened")
            raise e
        except (yaml.YAMLError, KeyError) as e:
            log.error(f"Config file {path} is malformed ({e!r})")
            raise e
        except Exception as e:
            log.error(f"Error while loading {path}: {e!r}")
            raise e
        log.info(f"Loaded {len(tw._agents)} blocked user agents from {path}")
        return tw

    def check_request(self, req: Request) -> bool:
        return all(not req.user_agent.string.lower().startswith(ua) for ua in self._agents)

    def info(self) -> str:
        return f"User agent tripwire: {len(self._agents)} agents"

class ScuttleFirewall:
    def __init__(self, app: Flask | None = None) -> None:
        self._app = app
        self._tripwires: list[FirewallTripwire] = []
        self._banned_ip_hashes: set[int] = set()
        self._ip_rates: dict[int, EventExpirationQueue] = defaultdict(EventExpirationQueue)
        self._rate_limit = 25
        self._exclude_private = False
        self._fail_secure = False

    def _check_excluded(self, req: Request) -> bool:
        if request.path[1:].split('/')[0] == 'static' and len(request.values) == 0:
            return True
        return False

    def _check_rate_limit(self, req: Request) -> bool:
        # TODO: Hardcoded and ugly, load from config
        # TODO: Don't forget to figure this out for the backup status route
        # TODO: The API shouldn't be getting spammed either but people also shouldn't get blocked for listing through pages
        if req.path.startswith('/static') or request.path.startswith('/content') or request.path.startswith('/api'):
            return True
        current_rate = self._ip_rates[hash(request.remote_addr)]
        current_rate.add_event(...)
        return current_rate.count() <= self._rate_limit

    def _handle_request(self):
        # Handle cases with blank remote_addr if they ever happen
        if not request.remote_addr:
            if self._fail_secure:
                log.info("Unable to determine remote IP, blocking the request")
                abort(HTTPStatus.INTERNAL_SERVER_ERROR)
            else:
                log.info("Unable to determine remote IP, letting the request through")
                return

        # First check if the request is internal
        if(self._exclude_private and ip_address(request.remote_addr).is_private):
            return

        # Then check the rate limit
        if not self._check_rate_limit(request):
            abort(HTTPStatus.TOO_MANY_REQUESTS)

        # Then check for exclusions
        if self._check_excluded(request):
            return

        # Then check for an active ban
        if hash(request.remote_addr) in self._banned_ip_hashes:
            abort(ScuttleHTTPStatus.MEMETIC_COUNTERMEASURES)

        # Then actually run the checks
        for trip in self._tripwires:
            if not trip.check_request(request):
                log.warning(f"Firewall rule [{trip.info()}] triggered, ban applied")
                log.warning(f"Remote IP: {request.remote_addr}; User agent: {request.user_agent.string}; URL: {request.url}")
                self._banned_ip_hashes.add(hash(request.remote_addr))

                if current_user.is_authenticated:
                    current_user.password = None
                    current_user.save()
                    logout_user()
                    log.warning(f"Request by user {current_user.nickname} (ID: {current_user.get_id()}) triggered firewall rule, account has been locked")

                abort(ScuttleHTTPStatus.MEMETIC_COUNTERMEASURES)

    def install_tripwire(self, tw: FirewallTripwire):
        self._tripwires.append(tw)

    def init_app(self, app: Flask):
        self._app = app
        if not self._app:
            raise FirewallError("App is not initialized")
        exclude_private = config_has_key(self._app.config, "FIREWALL_EXCLUDE_PRIVATE_IP", check_true=True)
        if exclude_private:
            self._exclude_private = True
        fail_secure = config_has_key(self._app.config, "FIREWALL_FAIL_SECURE", check_true=True)
        if fail_secure:
            self._fail_secure = True
        log.info(f"Firewall configuration: PRIVATE_IP={'bypass' if exclude_private else 'check'} FAIL_MODE={'secure' if fail_secure else 'open'}")
        app.before_request(self._handle_request)
        log.info("Firewall initialized")