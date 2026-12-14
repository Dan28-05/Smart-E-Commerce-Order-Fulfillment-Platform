from django.urls import include, path
from rest_framework.routers import DefaultRouter, SimpleRouter
from products.views import ProductViewSet

router = DefaultRouter()
router.register(r"products", ProductViewSet, basename="product")

workflow_router_noslash = SimpleRouter(trailing_slash=False)
workflow_router_noslash.register(r"products", ProductViewSet, basename="workflow-product")

workflow_router_slash = SimpleRouter(trailing_slash=True)
workflow_router_slash.register(r"products", ProductViewSet, basename="workflow-product-slash")

urlpatterns = [
    path("", include(router.urls)),
]

workflow_urlpatterns = [
    path("", include(workflow_router_noslash.urls)),
    path("", include(workflow_router_slash.urls)),
]
