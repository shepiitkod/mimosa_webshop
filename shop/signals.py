import logging

from django.db.models.signals import post_save
from django.dispatch import receiver

from .image_utils import generate_product_image_variants
from .models import Product
from .translation_service import sync_product_translations

logger = logging.getLogger(__name__)


@receiver(post_save, sender=Product)
def optimize_product_images(sender, instance: Product, **kwargs):
    if kwargs.get("raw"):  # loaddata / fixtures: data is copied as-is
        return
    for field_name in ("image", "image_2", "image_3", "image_4"):
        image_field = getattr(instance, field_name, None)
        if image_field:
            try:
                generate_product_image_variants(image_field)
            except Exception:  # resized copies are optional
                logger.exception("Product %s: image variants failed", instance.pk)


@receiver(post_save, sender=Product)
def auto_translate_product(sender, instance: Product, update_fields, **kwargs):
    if kwargs.get("raw"):  # loaddata / fixtures: translations are already in the data
        return
    if update_fields is not None and set(update_fields) == {"i18n"}:
        return
    try:
        sync_product_translations(instance)
    except Exception:  # a translation hiccup must never block saving a product
        logger.exception("Product %s: automatic translation failed", instance.pk)
