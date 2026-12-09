"""/llms.txt: a plain summary of the shop for AI assistants (llmstxt.org)."""

from django.http import HttpResponse
from django.urls import reverse
from django.views.decorators.cache import cache_page
from django.views.decorators.http import require_GET

from .models import Product
from .sitemaps import CATEGORY_SLUGS
from .templatetags.seo import CATEGORY_TEXT, EMAIL, INSTAGRAM, PAGES, TIKTOK, site_url


@require_GET
@cache_page(60 * 30)
def llms_txt(request):
    base = site_url()
    lines = [
        "# MIMOSA Atelier",
        "",
        "> Atelier de bougies artisanales à Nîmes (France). Bougies coulées à la main "
        "en cire de soja naturelle avec des parfums de Provence : bougies parfumées, "
        "bougies bento, bougies décoratives, bougies de cérémonie, sachets parfumés en "
        "plâtre et coffrets cadeaux. Boutique en ligne avec paiement sécurisé (Stripe) "
        "et livraison en France et en Europe.",
        "",
        "Handmade candle studio in Nîmes, France: soy-wax scented candles, bento "
        "candles, decorative and ceremony candles, plaster scent sachets and gift "
        "sets, shipped across France and Europe. Prices in EUR.",
        "",
        f"- Contact: {EMAIL}",
        f"- Instagram: {INSTAGRAM}",
        f"- TikTok: {TIKTOK}",
        "",
        "## Pages",
        "",
        f"- [Accueil]({base}/): {PAGES['home'][1]}",
        f"- [Boutique]({base}{reverse('shop:products')}): {PAGES['catalog'][1]}",
        f"- [Sachets parfumés]({base}{reverse('shop:product_sachets')}): {PAGES['sachets'][1]}",
        f"- [Seconde vie]({base}{reverse('shop:seconde_vie')}): {PAGES['seconde_vie'][1]}",
        f"- [L'atelier]({base}{reverse('shop:about')}): {PAGES['about'][1]}",
        f"- [Contact]({base}{reverse('shop:contact')}): {PAGES['contact'][1]}",
        "",
        "## Catégories",
        "",
    ]
    for slug in CATEGORY_SLUGS:
        name, text = CATEGORY_TEXT[slug]
        url = base + reverse("shop:products_by_category", kwargs={"category_slug": slug})
        lines.append(f"- [{name}]({url}): {text}")

    lines += ["", "## Produits", ""]
    for p in Product.objects.order_by("category", "title"):
        url = base + reverse("shop:product_detail", args=[p.pk, p.slug])
        bits = [f"{p.price:.2f} €", p.category_display_name]
        if p.scent:
            bits.append(f"parfum : {p.scent}")
        if p.stock <= 0:
            bits.append("épuisé")
        lines.append(f"- [{p.title}]({url}): " + " · ".join(bits))

    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain; charset=utf-8")
