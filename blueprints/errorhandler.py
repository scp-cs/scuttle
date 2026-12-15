from flask import Blueprint, render_template
from http import HTTPStatus
from werkzeug.exceptions import HTTPException
from constants import ScuttleHTTPStatus

ErrorPageController = Blueprint('ErrorHandler', __name__)

class BlockedByFirewall(HTTPException):
    code = 488
    description = "The request has been blocked by the application firewall"

@ErrorPageController.app_errorhandler(HTTPStatus.NOT_FOUND)
def e404(error):
    return render_template('errors/error.j2',
                           errno=HTTPStatus.NOT_FOUND,
                           errtext="Stránka Nenalezena",
                           errquote="Není žádná Antimemetická divize.",
                           errlink="https://scp-cs.wikidot.com/your-last-first-day"), HTTPStatus.NOT_FOUND

@ErrorPageController.app_errorhandler(HTTPStatus.UNAUTHORIZED)
def e401(error):
    return render_template('errors/error.j2',
                           errno=HTTPStatus.UNAUTHORIZED,
                           errtext="Neautorizováno",
                           errquote="Okamžitě ukončete své spojení a zůstaňte na místě. Najdeme vás.",
                           errlink="https://scp-cs.wikidot.com/scp-6630"), HTTPStatus.UNAUTHORIZED

@ErrorPageController.app_errorhandler(HTTPStatus.INTERNAL_SERVER_ERROR)
def e500(error):
    return render_template('errors/error.j2',
                           errno=HTTPStatus.INTERNAL_SERVER_ERROR,
                           errtext="Interní Chyba Serveru",
                           errquote="[DATA VYMAZÁNA]",
                           errlink="httsp://scp-cs.wikidot.com/sandrewswann-s-proposal"), HTTPStatus.INTERNAL_SERVER_ERROR

@ErrorPageController.app_errorhandler(HTTPStatus.FORBIDDEN)
def e403(error):
    return render_template('errors/error.j2',
                           errno=HTTPStatus.FORBIDDEN,
                           errtext="Nedostatečná Oprávnění",
                           errquote="Selhání autentizace vyústí v nasazení MTF-Alpha 1 (\"Red Right Hand\"). Přejete si pokračovat?",
                           errlink="https://scp-cs.wikidot.com/tanhony-s-proposal"), HTTPStatus.FORBIDDEN

@ErrorPageController.app_errorhandler(HTTPStatus.CONFLICT)
def e409(error):
    return render_template('errors/error.j2',
                           errno=HTTPStatus.CONFLICT,
                           errtext="Konfliktní Data",
                           errquote="Nepřesnost. @A8D3.",
                           errlink="https://scp-cs.wikidot.com/scp-7579"), HTTPStatus.CONFLICT

@ErrorPageController.app_errorhandler(HTTPStatus.TOO_MANY_REQUESTS)
def e429(error):
    return render_template('errors/error.j2',
                           errno=HTTPStatus.TOO_MANY_REQUESTS,
                           errtext="Příliš mnoho požadavků",
                           errquote="Je určeno, že nekontrolovaný únik jedné jediné instance by učinil Zemi neobyvatelnou do 80 dní",
                           errlink="https://scp-cs.wikidot.com/scp-871"), HTTPStatus.TOO_MANY_REQUESTS

@ErrorPageController.app_errorhandler(BlockedByFirewall)
def e488(error):
    return render_template('errors/error.j2',
                           errno=ScuttleHTTPStatus.MEMETIC_COUNTERMEASURES,
                           errtext="Kontramemetická Opatření Aktivní",
                           errquote="Firewall označil váš provoz za pravděpodobný pokus o útok. Vaše IP adresa byla zablokována. Pro více informací kontaktujte administrátora.",
                           errlink="https://discord.com/invite/ZAdfEJ4"), ScuttleHTTPStatus.MEMETIC_COUNTERMEASURES