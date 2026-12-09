"""SEO and AI-readability tags: titles, descriptions, canonical/Open Graph
links and schema.org JSON-LD that Google and AI assistants read."""

import json

from django import template
from django.conf import settings
from django.templatetags.static import static
from django.urls import reverse
from django.utils.safestring import mark_safe

register = template.Library()

BRAND = "MIMOSA Atelier"
INSTAGRAM = "https://www.instagram.com/mimosa_atelier_france/"
TIKTOK = "https://www.tiktok.com/@mimosa_atelier_fr"
EMAIL = "hello@mimosa-atelier.com"
PHONE = "+33749050769"

PAGES = {
    "home": (
        "Bougies artisanales parfumées faites main à Nîmes | MIMOSA Atelier",
        "Bougies artisanales coulées à la main à Nîmes : cire de soja naturelle, "
        "parfums de Provence, bougies bento, bougies décoratives et coffrets cadeaux. "
        "Livraison en France et en Europe.",
    ),
    "catalog": (
        "Boutique de bougies artisanales : parfumées, bento, décoratives | MIMOSA Atelier",
        "Toutes nos bougies faites main à Nîmes : bougies parfumées à la cire de soja, "
        "bougies bento, bougies décoratives, bougies de cérémonie et coffrets cadeaux.",
    ),
    "about": (
        "Notre atelier de bougies artisanales à Nîmes | MIMOSA Atelier",
        "MIMOSA Atelier, c'est Yuliia et Denys : des bougies coulées à la main à Nîmes "
        "avec de la cire de soja naturelle et des parfums de Provence.",
    ),
    "contact": (
        "Contact — bougies sur mesure et commandes | MIMOSA Atelier",
        "Une question, une commande personnalisée ou un cadeau d'entreprise ? "
        "Écrivez à MIMOSA Atelier, atelier de bougies artisanales à Nîmes.",
    ),
    "seconde_vie": (
        "Seconde vie : rechargement de vos pots de bougies | MIMOSA Atelier",
        "Donnez une seconde vie à vos contenants de bougies grâce au rechargement "
        "artisanal MIMOSA Atelier. Cire de soja naturelle, parfums de Provence.",
    ),
    "sachets": (
        "Sachets parfumés en plâtre faits main | MIMOSA Atelier",
        "Sachets parfumés en plâtre coulés à la main à Nîmes, en quatre parfums du Sud : "
        "mimosa, rose, coquelicot et lavande. Idée cadeau naturelle.",
    ),
}

CATEGORY_TEXT = {
    "bento-candles": ("Bougies bento", "Bougies bento artisanales, petits gâteaux de cire "
                      "faits main à Nîmes : un cadeau original et gourmand."),
    "scented-candles": ("Bougies parfumées", "Bougies parfumées à la cire de soja naturelle, "
                        "coulées à la main à Nîmes avec des parfums de Provence."),
    "decorative-candles": ("Bougies décoratives", "Bougies décoratives faites main : formes "
                           "sculptées, couleurs douces, pour décorer et offrir."),
    "gift-collections": ("Coffrets cadeaux bougies", "Coffrets cadeaux de bougies artisanales "
                         "pour Noël, anniversaires et fêtes. Faits main à Nîmes."),
    "ceremony-candles": ("Bougies de cérémonie", "Bougies de cérémonie artisanales pour mariages, "
                         "baptêmes et fêtes, faites main à Nîmes."),
    "plaster-sachets": ("Sachets parfumés en plâtre", "Sachets parfumés en plâtre faits main "
                        "en parfums de Provence."),
}


def site_url():
    return (getattr(settings, "SITE_URL", "") or "https://mimosa-atelier.com").rstrip("/")


def absolute(url):
    if not url:
        return ""
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("http"):
        return url
    return site_url() + url


def organization():
    return {
        "@type": ["Store", "LocalBusiness"],
        "@id": site_url() + "/#store",
        "name": BRAND,
        "alternateName": "MIMOSA",
        "url": site_url() + "/",
        "logo": absolute(static("assets/images/logobl2.ico")),
        "image": absolute(static("assets/images/MAIN10.webp")),
        "description": PAGES["home"][1],
        "email": EMAIL,
        "telephone": PHONE,
        "priceRange": "€€",
        "currenciesAccepted": "EUR",
        "address": {
            "@type": "PostalAddress",
            "addressLocality": "Nîmes",
            "postalCode": "30000",
            "addressRegion": "Occitanie",
            "addressCountry": "FR",
        },
        "areaServed": ["FR", "EU"],
        "sameAs": [INSTAGRAM, TIKTOK],
        "knowsAbout": [
            "bougies artisanales", "bougies parfumées", "cire de soja",
            "bougies bento", "bougies décoratives", "coffrets cadeaux",
        ],
    }


def product_ld(product, url):
    images = [absolute(getattr(product, f).url) for f in ("image", "image_2", "image_3")
              if getattr(product, f, None)]
    data = {
        "@type": "Product",
        "@id": url + "#product",
        "name": product.title,
        "description": (product.description or product.title)[:4900],
        "image": images,
        "sku": f"MIMOSA-{product.pk}",
        "brand": {"@type": "Brand", "name": BRAND},
        "category": product.category_display_name,
        "offers": {
            "@type": "Offer",
            "url": url,
            "price": f"{product.price:.2f}",
            "priceCurrency": "EUR",
            "availability": "https://schema.org/InStock" if product.stock > 0
            else "https://schema.org/OutOfStock",
            "itemCondition": "https://schema.org/NewCondition",
            "seller": {"@id": site_url() + "/#store"},
        },
    }
    extra = [
        ("scent", "Parfum"), ("burn_time", "Temps de combustion"), ("weight", "Poids"),
        ("wax_type", "Cire"), ("wick", "Mèche"),
    ]
    props = [{"@type": "PropertyValue", "name": label, "value": getattr(product, f)}
             for f, label in extra if getattr(product, f, "")]
    if props:
        data["additionalProperty"] = props
    return data


def breadcrumbs(items):
    return {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i, "name": name, "item": url}
            for i, (name, url) in enumerate(items, start=1)
        ],
    }


@register.inclusion_tag("includes/seo_head.html", takes_context=True)
def seo_head(context, page, product=None, category=None):
    request = context.get("request")
    path = request.path if request else "/"
    canonical = site_url() + path
    image = absolute(static("assets/images/MAIN10.webp"))
    og_type = "website"
    graph = [organization()]
    home = site_url() + "/"
    shop_url = site_url() + reverse("shop:products")

    if product is not None:
        canonical = site_url() + reverse(
            "shop:product_detail", args=[product.pk, product.slug]
        )
        title = f"{product.title} — bougie artisanale faite main | {BRAND}"
        desc_src = (product.description or "").strip().replace("\n", " ")
        description = (desc_src[:150] + "…") if len(desc_src) > 155 else desc_src
        if not description:
            description = f"{product.title}, bougie artisanale coulée à la main à Nîmes. {product.price} €."
        if product.image:
            image = absolute(product.image.url)
        og_type = "product"
        graph.append(product_ld(product, canonical))
        graph.append(breadcrumbs([("Accueil", home), ("Boutique", shop_url),
                                  (product.title, canonical)]))
    elif page == "catalog" and category:
        slug = category.get("slug") if isinstance(category, dict) else str(category)
        name, description = CATEGORY_TEXT.get(slug, (category.get("name", ""), PAGES["catalog"][1]))
        title = f"{name} artisanales faites main à Nîmes | {BRAND}"
        graph.append(breadcrumbs([("Accueil", home), ("Boutique", shop_url), (name, canonical)]))
    else:
        title, description = PAGES.get(page, PAGES["home"])
        if page == "home":
            graph.append({
                "@type": "WebSite",
                "@id": home + "#website",
                "url": home,
                "name": BRAND,
                "inLanguage": ["fr", "en"],
                "publisher": {"@id": site_url() + "/#store"},
            })

    ld = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False)
    ld = ld.replace("</", "<\\/")
    return {
        "title": title,
        "description": description,
        "canonical": canonical,
        "image": image,
        "og_type": og_type,
        "brand": BRAND,
        "product": product,
        "json_ld": mark_safe(ld),
    }
