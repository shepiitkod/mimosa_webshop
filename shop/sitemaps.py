from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from .models import Product

CATEGORY_SLUGS = (
    "scented-candles",
    "bento-candles",
    "decorative-candles",
    "ceremony-candles",
)


class StaticViewSitemap(Sitemap):
    protocol = "https"
    changefreq = "weekly"

    def items(self):
        return [
            "shop:home",
            "shop:products",
            "shop:product_sachets",
            "shop:seconde_vie",
            "shop:about",
            "shop:contact",
        ]

    def location(self, item):
        return reverse(item)

    def priority(self, item):
        return {"shop:home": 1.0, "shop:products": 0.9}.get(item, 0.6)


class CategorySitemap(Sitemap):
    protocol = "https"
    priority = 0.8
    changefreq = "weekly"

    def items(self):
        return list(CATEGORY_SLUGS)

    def location(self, item):
        return reverse("shop:products_by_category", kwargs={"category_slug": item})


class ProductSitemap(Sitemap):
    protocol = "https"
    changefreq = "weekly"
    priority = 0.9

    def items(self):
        return Product.objects.order_by("id")

    def location(self, obj):
        return reverse(
            "shop:product_detail",
            kwargs={"product_id": obj.id, "slug": obj.slug},
        )
