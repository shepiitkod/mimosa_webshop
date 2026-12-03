"""Admin home of Shepiitko Studio: greeting and today's key figures for Mimosa."""

from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Count, Sum

from .middleware import SHOP_TZ, shop_today
from .models import DailyVisitor, Order

# Orders that bring money in (processing = checkout started, not paid yet).
REVENUE_STATUSES = (Order.STATUS_PAID, Order.STATUS_SHIPPED, Order.STATUS_DELIVERED)

MONTHS = (
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
)
WEEKDAYS = ("понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье")
WEEKDAYS_SHORT = ("пн", "вт", "ср", "чт", "пт", "сб", "вс")


def _day_bounds(day):
    start = datetime.combine(day, time.min, tzinfo=SHOP_TZ)
    return start, start + timedelta(days=1)


def _orders_on(day):
    start, end = _day_bounds(day)
    qs = Order.objects.filter(created_at__gte=start, created_at__lt=end)
    revenue = qs.filter(status__in=REVENUE_STATUSES).aggregate(total=Sum("total_amount"))["total"]
    return qs.count(), revenue or Decimal("0")


def _visitors_by_day(first_day, last_day):
    """{day: count}, or None while the visitor table doesn't exist yet."""
    try:
        rows = (
            DailyVisitor.objects.filter(day__gte=first_day, day__lte=last_day)
            .values("day")
            .annotate(n=Count("id"))
        )
        return {row["day"]: row["n"] for row in rows}
    except Exception:
        return None


def _delta(today, yesterday, money=False):
    diff = today - yesterday
    if not diff:
        return {"text": "как вчера", "tone": "flat"}
    sign = "+" if diff > 0 else "−"
    amount = abs(diff)
    shown = f"{amount:,.0f} €".replace(",", " ") if money else f"{amount}"
    return {"text": f"{sign}{shown} к вчера", "tone": "up" if diff > 0 else "down"}


def _greeting(hour):
    if 5 <= hour < 12:
        return "Доброе утро"
    if 12 <= hour < 18:
        return "Добрый день"
    if 18 <= hour < 23:
        return "Добрый вечер"
    return "Доброй ночи"


def _money(value):
    return f"{value:,.2f}".replace(",", " ").replace(".", ",")


def dashboard_context(user):
    now = datetime.now(SHOP_TZ)
    today = shop_today()
    yesterday = today - timedelta(days=1)
    week_start = today - timedelta(days=6)

    orders_today, revenue_today = _orders_on(today)
    orders_yesterday, revenue_yesterday = _orders_on(yesterday)

    visitors = _visitors_by_day(week_start, today)
    visitors_today = visitors.get(today, 0) if visitors is not None else None
    visitors_yesterday = visitors.get(yesterday, 0) if visitors is not None else None

    week = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        orders, revenue = _orders_on(day)
        week.append({
            "label": f"{WEEKDAYS_SHORT[day.weekday()]} {day.day:02d}.{day.month:02d}",
            "is_today": day == today,
            "orders": orders,
            "revenue": _money(revenue),
            "visitors": visitors.get(day, 0) if visitors is not None else "—",
        })

    stats = [
        {
            "key": "orders",
            "label": "Заказы сегодня",
            "value": orders_today,
            "display": str(orders_today),
            "delta": _delta(orders_today, orders_yesterday),
        },
        {
            "key": "revenue",
            "label": "Сумма за сегодня",
            "value": int(revenue_today),
            "display": _money(revenue_today),
            "unit": "€",
            "decimals": 2,
            "raw": f"{revenue_today:.2f}",
            "delta": _delta(revenue_today, revenue_yesterday, money=True),
            "note": "оплаченные заказы",
        },
        {
            "key": "visitors",
            "label": "Посетители сегодня",
            "value": visitors_today or 0,
            "display": "—" if visitors_today is None else str(visitors_today),
            "delta": (
                _delta(visitors_today, visitors_yesterday)
                if visitors_today is not None
                else {"text": "счётчик запустится после деплоя", "tone": "flat"}
            ),
        },
    ]

    name = user.get_short_name() or user.get_username()
    return {
        "studio_greeting": _greeting(now.hour),
        "studio_name": name,
        "studio_date": f"{WEEKDAYS[today.weekday()]}, {today.day} {MONTHS[today.month - 1]}",
        "studio_stats": stats,
        "studio_week": week,
    }


@staff_member_required
def index(request, extra_context=None):
    context = dashboard_context(request.user)
    context.update(extra_context or {})
    return admin.site.index(request, extra_context=context)
