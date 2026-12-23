from django.urls import path

from . import views

urlpatterns = [
    path('runs/<int:run_id>/pf-ecr/', views.RunReportView.as_view(report='pf-ecr')),
    path('runs/<int:run_id>/esi-return/', views.RunReportView.as_view(report='esi-return')),
    path('runs/<int:run_id>/pt-challan/', views.RunReportView.as_view(report='pt-challan')),
    path('runs/<int:run_id>/variance/', views.RunReportView.as_view(report='variance')),
    path('runs/<int:run_id>/lwf-statement/', views.RunReportView.as_view(report='lwf-statement')),
    path('tds-return/', views.TdsReturnView.as_view()),   # ?tax_year=2026&quarter=3
]