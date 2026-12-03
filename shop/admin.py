import os
from decimal import Decimal

from django import forms
from django.contrib import admin
from django.db.models import Sum
from django.utils import timezone
from django.utils.html import format_html, format_html_join

from . import shipping
from .emails import send_order_status_update_email
from .models import CartItem, ContestEntry, NewsletterUser, Order, OrderItem, Product

admin.site.site_header = "Mimosa Atelier"
admin.site.site_title = "Mimosa Atelier · Shepiitko Studio"
admin.site.index_title = "Mimosa Atelier"

FRAMING_FIELDS = (
    "image_focal_x",
    "image_focal_y",
    "image_2_focal_x",
    "image_2_focal_y",
    "image_3_focal_x",
    "image_3_focal_y",
)

PAYMENT_METHOD_LABEL = "Stripe Checkout · card"


def _format_admin_money(value):
    amount = value or Decimal("0.00")
    return f"€{amount:.2f}"


def _customer_display_name(user):
    return (user.get_full_name() or "").strip() or user.username


def _shipping_address_parts(order):
    return [
        part
        for part in [
            order.shipping_address,
            order.city,
            order.postal_code,
            order.country,
        ]
        if part
    ]


def _shipping_summary(order):
    return ", ".join(_shipping_address_parts(order)) or "Address not provided"


def _carrier_name(order):
    carrier_key = (order.shipping_carrier or "").strip().lower()
    if not carrier_key:
        return "Delivery method not selected"
    return shipping.CARRIER_LABELS.get(carrier_key, {}).get(
        "name", carrier_key.replace("_", " ").title()
    )


def _payment_state(order):
    if order.status in {Order.STATUS_PAID, Order.STATUS_SHIPPED, Order.STATUS_DELIVERED}:
        return "Paid via Stripe"
    if order.status == Order.STATUS_CANCELED:
        return "Canceled"
    return "Awaiting Stripe payment"


PRODUCT_CATEGORY_LABELS = (
    (Product.CATEGORY_SCENTED, "Ароматические свечи"),
    (Product.CATEGORY_BENTO, "Бенто-свечи"),
    (Product.CATEGORY_DECORATIVE, "Декоративные свечи"),
    (Product.CATEGORY_CEREMONY, "Свечи для церемоний"),
    (Product.CATEGORY_GIFTS, "Подарочные наборы"),
    (Product.CATEGORY_SACHETS, "Гипсовые саше"),
)

PRODUCT_LABELS = {
    "title": "Название",
    "price": "Цена, €",
    "category": "Категория",
    "stock": "В наличии, шт.",
    "image": "Главное фото",
    "image_2": "Фото 2",
    "image_3": "Фото 3",
    "description": "Описание",
    "scent": "Аромат",
    "burn_time": "Время горения",
    "weight": "Вес (на странице товара)",
    "wick": "Фитиль",
    "wax_type": "Воск",
    "composition": "Состав",
    "form_capacity": "Объём / форма",
    "weight_grams": "Вес для доставки, г",
    "hs_code": "Таможенный код (HS)",
}

PRODUCT_PLACEHOLDERS = {
    "title": "Например: Свеча «Пион»",
    "price": "24.90",
    "description": "Пара предложений о товаре. Переводы на другие языки сделаются сами.",
    "scent": "Пион и белый мускус",
    "burn_time": "≈ 40 часов",
    "weight": "200 г",
}


def _media_upload_problem():
    """Why photos can't be stored right now, or '' when uploads work."""
    from django.conf import settings

    if getattr(settings, "USE_CLOUDINARY_MEDIA", False) and not (
        getattr(settings, "CLOUDINARY_API_SECRET", "") or os.getenv("CLOUDINARY_URL")
    ):
        return (
            "Фото сейчас не может сохраниться: в настройках Vercel не задан "
            "секретный ключ Cloudinary (CLOUDINARY_API_SECRET)."
        )
    return ""


class ProductAdminForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = "__all__"
        widgets = {
            **{
                field_name: forms.HiddenInput(
                    attrs={
                        "class": "mimosa-framing-value",
                        "data-mimosa-framing-field": field_name,
                    }
                )
                for field_name in FRAMING_FIELDS
            },
            "description": forms.Textarea(attrs={"rows": 5}),
            "image": forms.ClearableFileInput(attrs={"accept": "image/*"}),
            "image_2": forms.ClearableFileInput(attrs={"accept": "image/*"}),
            "image_3": forms.ClearableFileInput(attrs={"accept": "image/*"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, label in PRODUCT_LABELS.items():
            if name in self.fields:
                self.fields[name].label = label
        for name, text in PRODUCT_PLACEHOLDERS.items():
            if name in self.fields:
                self.fields[name].widget.attrs.setdefault("placeholder", text)
        for name in ("weight", "weight_grams"):
            if name in self.fields:
                self.fields[name].help_text = ""

        # A product can be saved with just a name, a price, a category and a photo.
        self.fields["description"].required = False

        choices = list(PRODUCT_CATEGORY_LABELS)
        current = getattr(self.instance, "category", "")
        if current and current not in dict(choices):
            choices.append((current, dict(Product.CATEGORY_CHOICES).get(current, current)))
        self.fields["category"].choices = choices

        if not self.instance.pk:
            self.fields["stock"].initial = 1

        self.fields["image"].error_messages["required"] = "Добавьте хотя бы одно фото."
        for name in ("image", "image_2", "image_3"):
            self.fields[name].error_messages["invalid_image"] = (
                "Этот файл не читается как фото. Сохраните его как JPG или PNG и попробуйте ещё раз."
            )

    def clean_description(self):
        return self.cleaned_data.get("description") or ""

    def clean(self):
        cleaned = super().clean()
        new_files = [name for name in ("image", "image_2", "image_3") if name in self.files]
        problem = _media_upload_problem()
        if new_files and problem:
            raise forms.ValidationError(problem)
        return cleaned


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    form = ProductAdminForm
    change_form_template = "admin/shop/product/change_form.html"
    save_on_top = False

    class Media:
        css = {"all": ("admin_custom_v2.css", "product_form.css")}
        js = ("product_form.js",)

    list_display = ("thumbnail", "title", "category_label", "price", "stock")
    list_display_links = ("thumbnail", "title")
    list_editable = ("price", "stock")
    list_filter = ("category",)
    list_per_page = 50
    ordering = ("-id",)
    search_fields = ("title", "description", "scent")

    fieldsets = (
        ("Товар", {"fields": ("title", "price", "category", "stock")}),
        (
            "Фото",
            {
                "fields": ("image", "image_2", "image_3", *FRAMING_FIELDS),
                "description": "Первое фото — главное. Нажмите на квадрат или перетащите фото. "
                "Большие фото уменьшаются автоматически.",
            },
        ),
        ("Описание", {"fields": ("description",)}),
        (
            "Подробнее — можно не заполнять",
            {
                "classes": ("collapse",),
                "fields": (
                    "scent",
                    "burn_time",
                    "weight",
                    "wick",
                    "wax_type",
                    "composition",
                    "form_capacity",
                    "weight_grams",
                    "hs_code",
                ),
            },
        ),
    )

    @admin.display(description="Фото")
    def thumbnail(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" alt="" style="width:56px;height:70px;object-fit:cover;object-position:{};border-radius:6px;display:block;" />',
                obj.image.url,
                obj.image_object_position,
            )
        return "—"

    @admin.display(description="Категория", ordering="category")
    def category_label(self, obj):
        labels = dict(PRODUCT_CATEGORY_LABELS)
        return labels.get(obj.category, obj.category_display_name)


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("color_preview",)
    fields = (
        "product",
        "quantity",
        "price_at_purchase",
        "selected_color_name",
        "selected_color_hex",
        "color_preview",
    )

    def color_preview(self, obj):
        if not obj or not obj.selected_color_name:
            return "—"
        if obj.selected_color_hex:
            return format_html(
                '<span style="display:inline-flex;align-items:center;gap:6px;"><span style="width:14px;height:14px;border-radius:50%;border:1px solid #cdbf9d;background:{};"></span>{}</span>',
                obj.selected_color_hex,
                obj.selected_color_name,
            )
        return obj.selected_color_name

    color_preview.short_description = "Selected color"


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    change_list_template = "admin/shop/order/change_list.html"
    list_display = (
        "order_number",
        "customer_summary",
        "payment_summary",
        "delivery_summary",
        "shipping_method_summary",
        "timeline_summary",
        "status",
    )
    list_display_links = ("order_number",)
    list_editable = ("status",)
    list_filter = ("status", "created_at", "country", "shipping_carrier")
    list_select_related = ("user",)
    list_per_page = 25
    ordering = ("-created_at", "-id")
    date_hierarchy = "created_at"
    search_fields = (
        "id",
        "user__username",
        "user__email",
        "user__first_name",
        "user__last_name",
        "shipping_address",
        "city",
        "postal_code",
        "country",
        "tracking_number",
        "admin_note",
        "items__selected_color_name",
    )
    inlines = [OrderItemInline]
    fieldsets = (
        (
            "Order snapshot",
            {
                "fields": (
                    "order_overview_card",
                    "customer_card",
                    "payment_card",
                    "delivery_card",
                    "timeline_card",
                ),
                "description": "Readable staff overview for packing, payment checks, and customer support.",
            },
        ),
        (
            "Order Info",
            {
                "fields": (
                    "user",
                    "total_amount",
                    "shipping_cost",
                    "shipping_carrier",
                    "shipping_country_code",
                    "tracking_number",
                    "tracking_url",
                    "status",
                    "status_updated_at",
                    "created_at",
                ),
            },
        ),
        (
            "Shipping Address",
            {"fields": ("shipping_address", "city", "postal_code", "country")},
        ),
        (
            "Internal note",
            {
                "fields": ("admin_note",),
                "description": "Private staff note. It is not shown to customers.",
            },
        ),
    )
    readonly_fields = (
        "order_overview_card",
        "customer_card",
        "payment_card",
        "delivery_card",
        "timeline_card",
        "created_at",
        "status_updated_at",
    )

    class Media:
        css = {"all": ("admin_custom_v2.css",)}

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("user")
            .prefetch_related("items__product")
        )

    def _status_badge(self, obj):
        status = obj.status or Order.STATUS_PROCESSING
        return format_html(
            '<span class="mimosa-order-status mimosa-order-status--{}">{}</span>',
            status,
            obj.get_status_display(),
        )

    def total_price(self, obj):
        return obj.total_amount

    total_price.short_description = "Total price"
    total_price.admin_order_field = "total_amount"

    def address_short(self, obj):
        if obj.shipping_address:
            return f"{obj.shipping_address}"[:50] + (
                "..." if len(obj.shipping_address) > 50 else ""
            )
        return "-"

    address_short.short_description = "Address"
    address_short.admin_order_field = "shipping_address"

    def order_number(self, obj):
        return format_html(
            '<div class="mimosa-order-cell mimosa-order-number">'
            '<strong>#{}</strong>'
            '<span>{}</span>'
            '<small>{}</small>'
            "</div>",
            obj.id,
            _format_admin_money(obj.total_amount),
            obj.created_at.strftime("%d.%m.%Y %H:%M"),
        )

    order_number.short_description = "Order"
    order_number.admin_order_field = "id"

    def customer_summary(self, obj):
        return format_html(
            '<div class="mimosa-order-cell">'
            "<strong>{}</strong>"
            '<span class="mimosa-order-muted">FIO / client</span>'
            "<small>{}</small>"
            "</div>",
            _customer_display_name(obj.user),
            obj.user.email or obj.user.username,
        )

    customer_summary.short_description = "Customer"
    customer_summary.admin_order_field = "user__username"

    def payment_summary(self, obj):
        return format_html(
            '<div class="mimosa-order-cell">'
            "<strong>{}</strong>"
            '<span>{}</span>'
            "<small>{}</small>"
            "</div>",
            _format_admin_money(obj.total_amount),
            PAYMENT_METHOD_LABEL,
            _payment_state(obj),
        )

    payment_summary.short_description = "Payment"
    payment_summary.admin_order_field = "total_amount"

    def delivery_summary(self, obj):
        return format_html(
            '<div class="mimosa-order-cell mimosa-order-address">'
            "<strong>{}</strong>"
            "<span>{}</span>"
            "</div>",
            obj.city or obj.country or "Destination pending",
            _shipping_summary(obj),
        )

    delivery_summary.short_description = "Address"
    delivery_summary.admin_order_field = "city"

    def shipping_method_summary(self, obj):
        tracking = obj.tracking_number or "No tracking yet"
        return format_html(
            '<div class="mimosa-order-cell">'
            "<strong>{}</strong>"
            "<span>{}</span>"
            "<small>{}</small>"
            "</div>",
            _carrier_name(obj),
            f"Delivery: {_format_admin_money(obj.shipping_cost)}",
            tracking,
        )

    shipping_method_summary.short_description = "Delivery"
    shipping_method_summary.admin_order_field = "shipping_carrier"

    def timeline_summary(self, obj):
        return format_html(
            '<div class="mimosa-order-cell">'
            "<strong>{}</strong>"
            "<span>Created</span>"
            "<small>Status updated: {}</small>"
            "</div>",
            timezone.localtime(obj.created_at).strftime("%d.%m.%Y %H:%M"),
            timezone.localtime(obj.status_updated_at).strftime("%d.%m.%Y %H:%M"),
        )

    timeline_summary.short_description = "Date / time"
    timeline_summary.admin_order_field = "created_at"

    def order_overview_card(self, obj):
        if not obj or not obj.pk:
            return "Save the order first to see the overview."
        item_count = sum(item.quantity for item in obj.items.all())
        return format_html(
            '<div class="mimosa-order-detail-grid">'
            '<section class="mimosa-order-detail-card mimosa-order-detail-card--hero">'
            "<p>Order number</p><strong>#{}</strong><span>{} item(s) · {}</span>"
            "</section>"
            '<section class="mimosa-order-detail-card">'
            "<p>Status</p><strong>{}</strong><span>{}</span>"
            "</section>"
            "</div>",
            obj.id,
            item_count,
            _format_admin_money(obj.total_amount),
            obj.get_status_display(),
            PAYMENT_METHOD_LABEL,
        )

    order_overview_card.short_description = "Order overview"

    def customer_card(self, obj):
        if not obj or not obj.pk:
            return "Save the order first to see customer details."
        return format_html(
            '<div class="mimosa-order-detail-card">'
            "<p>Customer</p><strong>{}</strong>"
            "<span>Email: {}</span><span>Username: {}</span>"
            "</div>",
            _customer_display_name(obj.user),
            obj.user.email or "-",
            obj.user.username,
        )

    customer_card.short_description = "FIO / customer"

    def payment_card(self, obj):
        if not obj or not obj.pk:
            return "Save the order first to see payment details."
        return format_html(
            '<div class="mimosa-order-detail-card">'
            "<p>Payment</p><strong>{}</strong>"
            "<span>Method: {}</span><span>Payment: {}</span><span>Order status: {}</span><span>Shipping: {}</span>"
            "</div>",
            _format_admin_money(obj.total_amount),
            PAYMENT_METHOD_LABEL,
            _payment_state(obj),
            obj.get_status_display(),
            _format_admin_money(obj.shipping_cost),
        )

    payment_card.short_description = "Payment details"

    def delivery_card(self, obj):
        if not obj or not obj.pk:
            return "Save the order first to see delivery details."
        tracking_html = (
            format_html(
                '<a href="{}" target="_blank" rel="noopener">{}</a>',
                obj.tracking_url,
                obj.tracking_number,
            )
            if obj.tracking_url and obj.tracking_number
            else obj.tracking_number or "-"
        )
        return format_html(
            '<div class="mimosa-order-detail-card">'
            "<p>Delivery</p><strong>{}</strong>"
            "<span>Address: {}</span><span>Country code: {}</span><span>Tracking: {}</span>"
            "</div>",
            _carrier_name(obj),
            _shipping_summary(obj),
            obj.shipping_country_code or "-",
            tracking_html,
        )

    delivery_card.short_description = "Address / delivery"

    def timeline_card(self, obj):
        if not obj or not obj.pk:
            return "Save the order first to see date and time."
        created = timezone.localtime(obj.created_at).strftime("%d.%m.%Y %H:%M")
        updated = timezone.localtime(obj.status_updated_at).strftime("%d.%m.%Y %H:%M")
        rows = [
            ("Created", created),
            ("Status updated", updated),
        ]
        return format_html(
            '<div class="mimosa-order-detail-card">'
            "<p>Date and time</p>{}</div>",
            format_html_join(
                "",
                "<span><strong>{}</strong>: {}</span>",
                rows,
            ),
        )

    timeline_card.short_description = "Date / time"

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        response = super().changelist_view(request, extra_context=extra_context)

        if not hasattr(response, "context_data"):
            return response

        cl = response.context_data.get("cl")
        if not cl:
            return response

        # Use the filtered changelist queryset so stats match active admin filters/search.
        paid_total = cl.queryset.filter(status=Order.STATUS_PAID).aggregate(
            total=Sum("total_amount")
        )["total"] or Decimal("0.00")
        commission = (paid_total * Decimal("0.10")).quantize(Decimal("0.01"))
        client_revenue = (paid_total - commission).quantize(Decimal("0.01"))

        response.context_data["commission_stats"] = {
            "total_revenue": paid_total,
            "my_commission": commission,
            "client_revenue": client_revenue,
        }

        return response

    def save_model(self, request, obj, form, change):
        old_status = None
        if change and obj.pk:
            old_status = (
                Order.objects.filter(pk=obj.pk).values_list("status", flat=True).first()
            )
        super().save_model(request, obj, form, change)
        if old_status and old_status != obj.status:
            send_order_status_update_email(obj, old_status=old_status)


@admin.register(ContestEntry)
class ContestEntryAdmin(admin.ModelAdmin):
    """Read-only admin list of orders qualified for the €50 contest draw."""

    list_display = (
        "id",
        "customer_name",
        "customer_email",
        "total_amount",
        "status",
        "shipping_summary",
        "created_at",
    )
    list_filter = ("status", "created_at", "country")
    search_fields = (
        "id",
        "user__username",
        "user__email",
        "shipping_address",
        "city",
        "postal_code",
        "country",
    )
    ordering = ("-created_at",)
    readonly_fields = (
        "user",
        "total_amount",
        "status",
        "created_at",
        "shipping_address",
        "city",
        "postal_code",
        "country",
        "shipping_carrier",
        "shipping_cost",
        "shipping_country_code",
        "tracking_number",
        "tracking_url",
        "admin_note",
        "status_updated_at",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("user")
            .filter(total_amount__gte=Decimal("50.00"))
        )

    def customer_name(self, obj):
        return obj.user.get_full_name() or obj.user.username

    customer_name.short_description = "Customer"
    customer_name.admin_order_field = "user__username"

    def customer_email(self, obj):
        return obj.user.email or "-"

    customer_email.short_description = "Email"
    customer_email.admin_order_field = "user__email"

    def shipping_summary(self, obj):
        parts = [
            obj.shipping_address,
            obj.city,
            obj.postal_code,
            obj.country,
        ]
        return ", ".join(part for part in parts if part) or "-"

    shipping_summary.short_description = "Delivery information"


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ("id", "order", "product", "quantity", "price_at_purchase")
    search_fields = ("order__id", "product__title")


@admin.register(CartItem)
class CartItemAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "product", "quantity", "created_at")
    search_fields = ("user__username", "product__title")


@admin.register(NewsletterUser)
class NewsletterUserAdmin(admin.ModelAdmin):
    list_display = ("email", "date_added")
    search_fields = ("email",)
    readonly_fields = ("date_added",)
    ordering = ("-date_added",)
