# Builtins
from ipaddress import ip_address
from urllib.parse import urlparse
from abc import ABC, abstractmethod
from logging import getLogger

# External
import yaml
from flask import Flask, request, Request

# Internal
from constants import ScuttleHTTPStatus

log = getLogger(__name__)

class FirewallError(Exception): pass

class FirewallTripwire(ABC):

    def __init__(self, name: str) -> None:
        super().__init__()
        self.name = name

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
        return f"Path Tripwire: {' '.join(self._paths)}"

class ScuttleFirewall:
    def __init__(self, app: Flask | None = None) -> None:
        self._app = app
        self._tripwires: list[FirewallTripwire] = []
        self._banned_ip_hashes: set[int] = set()

    def _handle_request(self):
        if hash(request.remote_addr) in self._banned_ip_hashes:
            return "Request blocked by firewall", ScuttleHTTPStatus.MEMETIC_COUNTERMEASURES
        for trip in self._tripwires:
            if not trip.check_request(request):
                log.warning(f"Firewall rule {trip.name} triggered on request from {request.remote_addr}, ban applied")
                self._banned_ip_hashes.add(hash(request.remote_addr))
                return "Request blocked by firewall", ScuttleHTTPStatus.MEMETIC_COUNTERMEASURES

    def install_tripwire(self, tw: FirewallTripwire):
        self._tripwires.append(tw)

    def init_app(self, app: Flask):
        self._app = app
        if not self._app:
            raise FirewallError("App is not initialized")
        app.before_request(self._handle_request)
        log.info("Firewall initialized")