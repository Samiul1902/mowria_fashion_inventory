from pathlib import Path
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.http import HttpResponse
from django.views.generic import RedirectView


def service_worker_view(request):
    sw_path = Path(settings.BASE_DIR) / 'static' / 'sw.js'
    content = sw_path.read_text(encoding='utf-8') if sw_path.exists() else ''
    response = HttpResponse(content, content_type='application/javascript')
    response['Service-Worker-Allowed'] = '/'
    return response


urlpatterns = [
    path('admin/', admin.site.urls),
    path('favicon.ico', RedirectView.as_view(url='/static/images/logo/dark1_opt.png', permanent=True)),
    path('favicon.png', RedirectView.as_view(url='/static/images/logo/dark1_opt.png', permanent=True)),
    path('manifest.json', RedirectView.as_view(url='/static/manifest.json', permanent=True)),
    path('sw.js', service_worker_view, name='service_worker'),
    path('', include('inventory.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
