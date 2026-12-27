from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from common.views import HealthView

urlpatterns = [
    path("api/v1/health", HealthView.as_view()),
    path("api/v1/", include("accounts.urls")),
    path("api/v1/", include("customers.urls")),
    path("api/v1/", include("products.urls")),
    path("api/v1/", include("inventory.urls")),
    path("api/v1/", include("orders.urls")),
    path("api/v1/", include("production.urls")),
    path("api/v1/", include("transactions.urls")),
    path("api/v1/", include("virtual_tryon.urls")),
    path("api/v1/", include("color_recommendations.urls")),
    path("api/v1/", include("reports.urls")),
    path("api/schema", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs", SpectacularSwaggerView.as_view(url_name="schema")),
]
handler404 = "common.views.not_found"
handler500 = "common.views.server_error"
