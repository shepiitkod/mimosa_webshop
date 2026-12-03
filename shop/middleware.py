from django.templatetags.static import static
from django.utils.functional import cached_property


class AdminCopilotAssetsMiddleware:
	"""Inject Copilot assets on every staff HTML response under /admin/."""

	@cached_property
	def _injection(self):
		css = static('admin_copilot.css')
		js = static('admin_copilot.js')
		return (
			f'<link rel="stylesheet" href="{css}?v=20260610-copilot-actions">'
			f'<script src="{js}?v=20260610-copilot-actions" defer></script>'
		).encode('utf-8')

	def __init__(self, get_response):
		self.get_response = get_response

	def __call__(self, request):
		response = self.get_response(request)

		if not getattr(request, 'user', None) or not request.user.is_staff:
			return response

		if not request.path.startswith('/admin'):
			return response

		content_type = response.get('Content-Type', '')
		if 'text/html' not in content_type:
			return response

		if hasattr(response, 'render'):
			response.render()

		if not hasattr(response, 'content'):
			return response

		if b'mimosa-copilot-tab' in response.content:
			return response

		if b'</body>' not in response.content:
			return response

		response.content = response.content.replace(
			b'</body>',
			self._injection + b'</body>',
			1,
		)
		if 'Content-Length' in response:
			del response['Content-Length']

		return response


import hashlib
import re
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone

SHOP_TZ = ZoneInfo("Europe/Paris")
_SKIP_PREFIXES = ("/admin", "/static", "/media", "/api", "/stripe", "/webhook", "/favicon")
_BOT_RE = re.compile(
    r"bot|crawl|spider|slurp|preview|monitor|uptime|headless|lighthouse|curl|wget|python|httpclient|vercel",
    re.I,
)


def shop_today():
    """Today's date in the shop's time zone (France)."""
    return timezone.localtime(timezone=SHOP_TZ).date()


class VisitorCounterMiddleware:
    """Count unique daily visitors of the storefront.

    Only successful GET page views (HTML) count; admin, static files, API
    calls, staff and obvious bots are ignored. A visitor is a salted hash of
    IP + user agent + day, so nothing personal is stored and no cookie is set.
    Errors never break the page.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        try:
            if self._counts(request, response):
                self._record(request)
        except Exception:  # never let analytics break a page
            pass
        return response

    @staticmethod
    def _counts(request, response):
        if request.method != "GET" or response.status_code != 200:
            return False
        if request.path.startswith(_SKIP_PREFIXES):
            return False
        if "text/html" not in response.get("Content-Type", ""):
            return False
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and user.is_staff:
            return False
        agent = request.META.get("HTTP_USER_AGENT", "")
        if not agent or _BOT_RE.search(agent):
            return False
        if request.headers.get("Purpose") == "prefetch" or request.headers.get("Sec-Purpose", "").startswith("prefetch"):
            return False
        return True

    @staticmethod
    def _record(request):
        from .models import DailyVisitor

        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        ip = forwarded.split(",")[0].strip() or request.META.get("REMOTE_ADDR", "")
        agent = request.META.get("HTTP_USER_AGENT", "")
        day = shop_today()
        raw = f"{settings.SECRET_KEY}|{day.isoformat()}|{ip}|{agent}"
        visitor = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]
        DailyVisitor.objects.bulk_create(
            [DailyVisitor(day=day, visitor=visitor)], ignore_conflicts=True
        )
