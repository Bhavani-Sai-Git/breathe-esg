from rest_framework import serializers
from .models import Tenant, IngestionBatch, RawRecord, ActivityRecord, Flag, AnalystComment


class TenantSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tenant
        fields = ['id', 'name', 'slug']


class FlagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Flag
        fields = ['id', 'code', 'message', 'severity', 'auto_generated', 'created_at']


class AnalystCommentSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()

    class Meta:
        model = AnalystComment
        fields = ['id', 'author_name', 'text', 'created_at']

    def get_author_name(self, obj):
        if obj.author:
            return obj.author.get_full_name() or obj.author.username
        return 'Unknown'


class RawRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = RawRecord
        fields = ['id', 'row_number', 'raw_data', 'parse_error']


class ActivityRecordListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for list views."""
    flag_count = serializers.SerializerMethodField()
    error_flag_count = serializers.SerializerMethodField()
    scope_label = serializers.SerializerMethodField()
    category_label = serializers.SerializerMethodField()

    class Meta:
        model = ActivityRecord
        fields = [
            'id', 'scope', 'scope_label', 'category', 'category_label',
            'activity_value', 'activity_unit',
            'normalized_value', 'normalized_unit',
            'period_start', 'period_end',
            'source_entity', 'source_reference', 'description',
            'status', 'is_locked',
            'created_at', 'updated_at',
            'flag_count', 'error_flag_count',
        ]

    def get_flag_count(self, obj):
        return obj.flags.count()

    def get_error_flag_count(self, obj):
        return obj.flags.filter(severity='ERROR').count()

    def get_scope_label(self, obj):
        return obj.get_scope_display()

    def get_category_label(self, obj):
        return obj.get_category_display()


class ActivityRecordDetailSerializer(serializers.ModelSerializer):
    """Full serializer for detail/review views."""
    flags = FlagSerializer(many=True, read_only=True)
    comments = AnalystCommentSerializer(many=True, read_only=True)
    raw_record = RawRecordSerializer(read_only=True)
    approved_by_name = serializers.SerializerMethodField()
    scope_label = serializers.SerializerMethodField()
    category_label = serializers.SerializerMethodField()

    class Meta:
        model = ActivityRecord
        fields = [
            'id', 'scope', 'scope_label', 'category', 'category_label',
            'activity_value', 'activity_unit',
            'normalized_value', 'normalized_unit',
            'period_start', 'period_end',
            'source_entity', 'source_reference', 'description',
            'status', 'is_locked',
            'rejection_reason', 'edit_history',
            'created_at', 'updated_at',
            'approved_by_name', 'approved_at',
            'flags', 'comments', 'raw_record',
        ]

    def get_approved_by_name(self, obj):
        if obj.approved_by:
            return obj.approved_by.get_full_name() or obj.approved_by.username
        return None

    def get_scope_label(self, obj):
        return obj.get_scope_display()

    def get_category_label(self, obj):
        return obj.get_category_display()


class ActivityRecordUpdateSerializer(serializers.ModelSerializer):
    """For analyst edits. Only non-locked, non-audit fields."""

    class Meta:
        model = ActivityRecord
        fields = [
            'activity_value', 'activity_unit',
            'normalized_value', 'normalized_unit',
            'period_start', 'period_end',
            'description', 'scope', 'category',
        ]

    def validate(self, attrs):
        if self.instance and self.instance.is_locked:
            raise serializers.ValidationError("Cannot edit a locked record.")
        return attrs

    def update(self, instance, validated_data):
        from django.utils import timezone
        request = self.context.get('request')
        user = request.user if request else None

        # Record each changed field in edit_history
        history = instance.edit_history or []
        for field, new_val in validated_data.items():
            old_val = getattr(instance, field)
            if str(old_val) != str(new_val):
                history.append({
                    'field': field,
                    'old_value': str(old_val),
                    'new_value': str(new_val),
                    'changed_by': user.username if user else 'unknown',
                    'changed_at': timezone.now().isoformat(),
                })
        instance.edit_history = history
        return super().update(instance, validated_data)


class IngestionBatchSerializer(serializers.ModelSerializer):
    source_type_label = serializers.SerializerMethodField()
    pending_count = serializers.SerializerMethodField()
    flagged_count = serializers.SerializerMethodField()
    approved_count = serializers.SerializerMethodField()
    rejected_count = serializers.SerializerMethodField()

    class Meta:
        model = IngestionBatch
        fields = [
            'id', 'source_type', 'source_type_label',
            'uploaded_at', 'filename', 'status',
            'row_count', 'error_count', 'processing_notes',
            'pending_count', 'flagged_count', 'approved_count', 'rejected_count',
        ]

    def get_source_type_label(self, obj):
        return obj.get_source_type_display()

    def get_pending_count(self, obj):
        return obj.activity_records.filter(status='PENDING').count()

    def get_flagged_count(self, obj):
        return obj.activity_records.filter(status='FLAGGED').count()

    def get_approved_count(self, obj):
        return obj.activity_records.filter(status='APPROVED').count()

    def get_rejected_count(self, obj):
        return obj.activity_records.filter(status='REJECTED').count()
