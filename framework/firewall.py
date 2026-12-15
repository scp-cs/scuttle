# Builtins
from ipaddress import ip_address
from urllib.parse import urlparse
from abc import ABC, abstractmethod
from logging import getLogger

# External
import yaml
from flask import Flask, request, Request, render_template
from flask_login import current_user, logout_user

# Internal
from constants import ScuttleHTTPStatus

log = getLogger(__name__)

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

    def _check_excluded(self, req: Request):
        if request.path[1:].split('/')[0] == 'static' and len(request.values) == 0:
            return True
        return False

    def _handle_request(self):
        if self._check_excluded(request):
            return
        if hash(request.remote_addr) in self._banned_ip_hashes:
            return render_template("errors/fw_blocked.j2"), ScuttleHTTPStatus.MEMETIC_COUNTERMEASURES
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

                return render_template("errors/fw_blocked.j2"), ScuttleHTTPStatus.MEMETIC_COUNTERMEASURES

    def install_tripwire(self, tw: FirewallTripwire):
        self._tripwires.append(tw)

    def init_app(self, app: Flask):
        self._app = app
        if not self._app:
            raise FirewallError("App is not initialized")
        app.before_request(self._handle_request)
        log.info("Firewall initialized")