"""
URL configuration for mimosa_backend project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path
from django.views.generic import TemplateView

from shop import admin_dashboard
from shop.llms import llms_txt
from shop.sitemaps import CategorySitemap, ProductSitemap, StaticViewSitemap
from shop.views import ai_enhance_description, copilot_admin_action

sitemaps = {
    'static': StaticViewSitemap,
    'categories': CategorySitemap,
    'products': ProductSitemap,
}

urlpatterns = [
    # Must be before admin.site.urls — otherwise Django admin returns HTML 404 for this path.
    path('admin/api/ai-enhance/', ai_enhance_description, name='ai_enhance_description'),
    path('admin/api/copilot-action/', copilot_admin_action, name='copilot_admin_action'),
    path('admin/', admin_dashboard.index, name='index'),
    path('admin/', admin.site.urls),
    path('', include('shop.urls')),
    path(
        'sitemap.xml',
        sitemap,
        {'sitemaps': sitemaps},
        name='django.contrib.sitemaps.views.sitemap',
    ),
    path('llms.txt', llms_txt, name='llms_txt'),
    path(
        'robots.txt',
        TemplateView.as_view(template_name='robots.txt', content_type='text/plain'),
    ),
]

# Static files serving (backup fallback; WhiteNoise handles this in production)
if settings.DEBUG or True:  # Serve static files even in production as fallback
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)

# Media files are served by Cloudinary in production. Local development
# (DEBUG with FileSystemStorage) needs Django to serve uploaded photos.
if settings.DEBUG and not getattr(settings, "USE_CLOUDINARY_MEDIA", False):
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
