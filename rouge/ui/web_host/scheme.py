"""Only bundled reader files and public image directories are addressable."""
from hashlib import sha256
from pathlib import Path

from PySide6.QtCore import QBuffer, QFile, QIODevice, QUrl, QUrlQuery
from PySide6.QtWebEngineCore import QWebEngineUrlRequestJob, QWebEngineUrlSchemeHandler, QWebEnginePage

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parents[1] / "data"
IMAGES = frozenset("battle-maps current-enemies expansion-maps map-art map-event-art part-icons portraits profession-icons relic-display-icons relic-icons run-badges skill-icons ui-icons".split())
MIME = {".png": b"image/png", ".webp": b"image/webp"}
FILES = {"/": ("index.html", b"text/html"), "/reader.js": ("reader.js", b"application/javascript"),
         "/reader.css": ("reader.css", b"text/css"),
         "/battle.js": ("battle.js", b"application/javascript"),
         "/dps.js": ("dps.js", b"application/javascript"),
         "/dps.css": ("dps.css", b"text/css"),
         "/battle.css": ("battle.css", b"text/css"),
         "/channel.js": (":/qtwebchannel/qwebchannel.js", b"application/javascript")}


def asset_path(path):
    parts = path.split("/")
    if len(parts) != 3 or parts[0] or parts[1] not in IMAGES:
        return None
    name = parts[2]
    if any(c in name for c in "\\:%\0") or Path(name).suffix.lower() not in MIME:
        return None
    candidate = DATA.joinpath(*parts[1:]).resolve()
    if candidate.parent != DATA / parts[1] or candidate.suffix.lower() not in MIME:
        return None
    return candidate


class RougeSchemeHandler(QWebEngineUrlSchemeHandler):
    def requestStarted(self, job):
        url = job.requestUrl()
        path = url.path(QUrl.ComponentFormattingOption.FullyDecoded)
        denied = QWebEngineUrlRequestJob.Error.RequestDenied
        if job.requestMethod() != b"GET" or url.scheme() != "rouge":
            return job.fail(denied)
        if url.authority() == "app" and path in FILES:
            name, mime = FILES[path]
            file = QFile(name if name.startswith(":") else str(ROOT / name), job)
        elif url.authority() == "asset" and (image := asset_path(path)):
            mime = MIME[image.suffix.lower()]
            file = QFile(str(image), job)
        else:
            return job.fail(denied)
        if not file.open(QIODevice.OpenModeFlag.ReadOnly):
            return job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
        if url.hasQuery():
            params = QUrlQuery(url).queryItems()
            data = file.readAll()
            if url.host() != "asset" or params != [("sha256", sha256(data).hexdigest())]:
                return job.fail(denied)
            verified = QBuffer(job)
            verified.setData(data)
            verified.open(QIODevice.OpenModeFlag.ReadOnly)
            file = verified
        job.reply(mime, file)


class LocalPage(QWebEnginePage):
    def acceptNavigationRequest(self, url, kind, main):
        return main and url.scheme() == "rouge" and url.authority() == "app" and url.path() == "/"


class ExternalPage(QWebEnginePage):
    def acceptNavigationRequest(self, url, kind, main):
        return url.scheme() in ("https", "http", "about")
