from django.urls import path

from .views import DashboardView, ReportExportView, ReportListView, ReportView

urlpatterns = [
    path("admin/dashboard", DashboardView.as_view()),
    path("admin/reports", ReportListView.as_view()),
    path("admin/reports/<slug:key>", ReportView.as_view()),
    path("admin/reports/<slug:key>/export.<slug:file_format>", ReportExportView.as_view()),
]
