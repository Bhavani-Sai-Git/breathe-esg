from django.contrib import admin
from .models import Tenant, IngestionBatch, RawRecord, ActivityRecord, Flag, AnalystComment


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'created_at']


@admin.register(IngestionBatch)
class IngestionBatchAdmin(admin.ModelAdmin):
    list_display = ['id', 'tenant', 'source_type', 'status', 'row_count', 'error_count', 'uploaded_at']
    list_filter = ['source_type', 'status', 'tenant']


@admin.register(ActivityRecord)
class ActivityRecordAdmin(admin.ModelAdmin):
    list_display = ['id', 'scope', 'category', 'activity_value', 'activity_unit', 'status', 'is_locked']
    list_filter = ['scope', 'category', 'status', 'is_locked']
    search_fields = ['source_entity', 'source_reference', 'description']


@admin.register(Flag)
class FlagAdmin(admin.ModelAdmin):
    list_display = ['code', 'severity', 'activity_record_id', 'created_at']
    list_filter = ['severity', 'code']
