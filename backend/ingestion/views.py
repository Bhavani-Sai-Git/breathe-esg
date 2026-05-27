"""
views.py — API views

Authentication: For this prototype we use session auth + a default demo user.
In production: token auth (Knox or SimpleJWT) with tenant-scoped permissions.
We explicitly note this in TRADEOFFS.md.

Tenant scoping: All views filter by tenant. We use a hardcoded demo tenant
for the prototype. In production, the authenticated user's tenant membership
determines access.
"""

from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import Tenant, IngestionBatch, ActivityRecord, AnalystComment, Flag
from .serializers import (
    IngestionBatchSerializer,
    ActivityRecordListSerializer,
    ActivityRecordDetailSerializer,
    ActivityRecordUpdateSerializer,
    AnalystCommentSerializer,
)
from .pipeline import run_ingestion_pipeline


def get_demo_tenant():
    """
    Returns the demo tenant. Creates it if it doesn't exist.
    Prototype shortcut — in production this comes from the authenticated user's profile.
    """
    tenant, _ = Tenant.objects.get_or_create(
        slug='demo-corp',
        defaults={'name': 'Demo Corp Ltd'}
    )
    return tenant


# ── Ingestion endpoints ────────────────────────────────────────────────────

@api_view(['POST'])
def ingest_file(request, source_type):
    """
    POST /api/ingest/<source_type>/
    Accepts a multipart file upload. Runs the full pipeline synchronously.
    Returns batch summary.
    """
    source_type = source_type.upper()
    valid_types = [c[0] for c in IngestionBatch.SourceType.choices]
    if source_type not in valid_types:
        return Response(
            {'error': f"Invalid source type. Must be one of: {valid_types}"},
            status=status.HTTP_400_BAD_REQUEST
        )

    if 'file' not in request.FILES:
        return Response({'error': 'No file provided. Send file as multipart/form-data.'}, status=400)

    uploaded_file = request.FILES['file']
    file_bytes = uploaded_file.read()

    if not file_bytes:
        return Response({'error': 'Uploaded file is empty'}, status=400)

    tenant = get_demo_tenant()
    user = request.user if request.user.is_authenticated else None

    # Create batch record before processing
    batch = IngestionBatch.objects.create(
        tenant=tenant,
        source_type=source_type,
        uploaded_by=user,
        filename=uploaded_file.name,
        status=IngestionBatch.Status.PROCESSING,
    )

    try:
        summary = run_ingestion_pipeline(batch, file_bytes)
    except Exception as e:
        batch.status = IngestionBatch.Status.FAILED
        batch.processing_notes = str(e)
        batch.save()
        return Response(
            {'error': f'Pipeline failed: {str(e)}', 'batch_id': batch.id},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

    return Response({
        'batch_id': batch.id,
        'status': batch.status,
        'summary': summary,
    }, status=status.HTTP_201_CREATED)


# ── Batch endpoints ────────────────────────────────────────────────────────

@api_view(['GET'])
def batch_list(request):
    """GET /api/batches/ — List all ingestion batches for the demo tenant."""
    tenant = get_demo_tenant()
    batches = IngestionBatch.objects.filter(tenant=tenant).select_related('uploaded_by')
    serializer = IngestionBatchSerializer(batches, many=True)
    return Response(serializer.data)


@api_view(['GET'])
def batch_detail(request, batch_id):
    """GET /api/batches/<id>/ — Batch detail with processing notes."""
    tenant = get_demo_tenant()
    try:
        batch = IngestionBatch.objects.get(id=batch_id, tenant=tenant)
    except IngestionBatch.DoesNotExist:
        return Response({'error': 'Batch not found'}, status=404)
    return Response(IngestionBatchSerializer(batch).data)


# ── Record endpoints ───────────────────────────────────────────────────────

@api_view(['GET'])
def record_list(request):
    """
    GET /api/records/
    Supports filters: ?status=FLAGGED&scope=1&batch=<id>&search=<text>
    """
    tenant = get_demo_tenant()
    qs = ActivityRecord.objects.filter(tenant=tenant).prefetch_related('flags')

    status_filter = request.query_params.get('status')
    if status_filter:
        qs = qs.filter(status=status_filter.upper())

    scope_filter = request.query_params.get('scope')
    if scope_filter:
        qs = qs.filter(scope=scope_filter)

    batch_filter = request.query_params.get('batch')
    if batch_filter:
        qs = qs.filter(batch_id=batch_filter)

    category_filter = request.query_params.get('category')
    if category_filter:
        qs = qs.filter(category=category_filter)

    search = request.query_params.get('search')
    if search:
        qs = qs.filter(description__icontains=search) | qs.filter(source_entity__icontains=search)

    # Pagination: manual for simplicity
    page = int(request.query_params.get('page', 1))
    page_size = 50
    total = qs.count()
    qs = qs[(page - 1) * page_size: page * page_size]

    serializer = ActivityRecordListSerializer(qs, many=True)
    return Response({
        'count': total,
        'page': page,
        'page_size': page_size,
        'results': serializer.data,
    })


@api_view(['GET', 'PATCH'])
def record_detail(request, record_id):
    """GET/PATCH /api/records/<id>/"""
    tenant = get_demo_tenant()
    try:
        record = ActivityRecord.objects.prefetch_related('flags', 'comments__author', 'raw_record').get(
            id=record_id, tenant=tenant
        )
    except ActivityRecord.DoesNotExist:
        return Response({'error': 'Record not found'}, status=404)

    if request.method == 'GET':
        return Response(ActivityRecordDetailSerializer(record).data)

    if request.method == 'PATCH':
        if record.is_locked:
            return Response({'error': 'Record is locked and cannot be edited.'}, status=400)
        serializer = ActivityRecordUpdateSerializer(
            record, data=request.data, partial=True, context={'request': request}
        )
        if serializer.is_valid():
            serializer.save()
            return Response(ActivityRecordDetailSerializer(record).data)
        return Response(serializer.errors, status=400)


@api_view(['POST'])
def record_approve(request, record_id):
    """POST /api/records/<id>/approve/"""
    tenant = get_demo_tenant()
    try:
        record = ActivityRecord.objects.prefetch_related('flags').get(id=record_id, tenant=tenant)
    except ActivityRecord.DoesNotExist:
        return Response({'error': 'Record not found'}, status=404)

    if record.is_locked:
        return Response({'error': 'Record is already locked.'}, status=400)

    # Block approval if there are ERROR-level flags
    error_flags = record.flags.filter(severity='ERROR')
    if error_flags.exists():
        return Response({
            'error': 'Cannot approve record with unresolved ERROR flags.',
            'blocking_flags': [f.code for f in error_flags],
        }, status=400)

    user = request.user if request.user.is_authenticated else None
    record.status = ActivityRecord.Status.APPROVED
    record.is_locked = True
    record.approved_by = user
    record.approved_at = timezone.now()
    record.save(update_fields=['status', 'is_locked', 'approved_by', 'approved_at'])

    return Response({'status': 'approved', 'locked': True})


@api_view(['POST'])
def record_reject(request, record_id):
    """POST /api/records/<id>/reject/"""
    tenant = get_demo_tenant()
    try:
        record = ActivityRecord.objects.get(id=record_id, tenant=tenant)
    except ActivityRecord.DoesNotExist:
        return Response({'error': 'Record not found'}, status=404)

    if record.is_locked:
        return Response({'error': 'Record is already locked.'}, status=400)

    reason = request.data.get('reason', '').strip()
    if not reason:
        return Response({'error': 'Rejection reason is required.'}, status=400)

    record.status = ActivityRecord.Status.REJECTED
    record.rejection_reason = reason
    record.save(update_fields=['status', 'rejection_reason'])

    return Response({'status': 'rejected'})


@api_view(['POST'])
def record_comment(request, record_id):
    """POST /api/records/<id>/comment/"""
    tenant = get_demo_tenant()
    try:
        record = ActivityRecord.objects.get(id=record_id, tenant=tenant)
    except ActivityRecord.DoesNotExist:
        return Response({'error': 'Record not found'}, status=404)

    text = request.data.get('text', '').strip()
    if not text:
        return Response({'error': 'Comment text is required.'}, status=400)

    user = request.user if request.user.is_authenticated else None
    comment = AnalystComment.objects.create(
        activity_record=record,
        author=user,
        text=text,
    )
    return Response(AnalystCommentSerializer(comment).data, status=201)


# ── Dashboard endpoint ─────────────────────────────────────────────────────

@api_view(['GET'])
def dashboard(request):
    """GET /api/dashboard/ — Summary stats for the analyst dashboard."""
    tenant = get_demo_tenant()
    records = ActivityRecord.objects.filter(tenant=tenant)

    # Status breakdown
    status_counts = {
        'pending': records.filter(status='PENDING').count(),
        'flagged': records.filter(status='FLAGGED').count(),
        'approved': records.filter(status='APPROVED').count(),
        'rejected': records.filter(status='REJECTED').count(),
        'total': records.count(),
    }

    # Scope breakdown
    scope_counts = {
        'scope_1': records.filter(scope=1).count(),
        'scope_2': records.filter(scope=2).count(),
        'scope_3': records.filter(scope=3).count(),
    }

    # Recent batches (last 5)
    recent_batches = IngestionBatch.objects.filter(tenant=tenant).order_by('-uploaded_at')[:5]

    # Category breakdown
    from django.db.models import Count
    category_breakdown = list(
        records.values('category').annotate(count=Count('id')).order_by('-count')
    )

    # Flag type breakdown
    flag_breakdown = list(
        Flag.objects.filter(activity_record__tenant=tenant)
        .values('code', 'severity')
        .annotate(count=Count('id'))
        .order_by('-count')[:10]
    )

    return Response({
        'status_counts': status_counts,
        'scope_counts': scope_counts,
        'category_breakdown': category_breakdown,
        'flag_breakdown': flag_breakdown,
        'recent_batches': IngestionBatchSerializer(recent_batches, many=True).data,
    })
