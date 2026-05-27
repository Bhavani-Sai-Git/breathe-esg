from django.urls import path
from . import views

urlpatterns = [
    # Ingestion
    path('ingest/<str:source_type>/', views.ingest_file, name='ingest-file'),

    # Batches
    path('batches/', views.batch_list, name='batch-list'),
    path('batches/<int:batch_id>/', views.batch_detail, name='batch-detail'),

    # Records
    path('records/', views.record_list, name='record-list'),
    path('records/<int:record_id>/', views.record_detail, name='record-detail'),
    path('records/<int:record_id>/approve/', views.record_approve, name='record-approve'),
    path('records/<int:record_id>/reject/', views.record_reject, name='record-reject'),
    path('records/<int:record_id>/comment/', views.record_comment, name='record-comment'),

    # Dashboard
    path('dashboard/', views.dashboard, name='dashboard'),
]
