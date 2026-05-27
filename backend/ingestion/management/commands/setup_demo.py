"""
Management command: setup_demo

Creates a demo tenant, demo superuser, and optionally ingests sample data.
Run: python manage.py setup_demo

This is the fastest way to get a working demo environment.
"""

from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from ingestion.models import Tenant, IngestionBatch
from ingestion.pipeline import run_ingestion_pipeline
import os


class Command(BaseCommand):
    help = 'Create demo tenant, user, and optionally ingest sample data'

    def add_arguments(self, parser):
        parser.add_argument(
            '--with-data',
            action='store_true',
            help='Also ingest all three sample CSV files',
        )

    def handle(self, *args, **options):
        # Create demo tenant
        tenant, created = Tenant.objects.get_or_create(
            slug='demo-corp',
            defaults={'name': 'Demo Corp Ltd'}
        )
        if created:
            self.stdout.write(self.style.SUCCESS('Created tenant: Demo Corp Ltd'))
        else:
            self.stdout.write('Tenant already exists: Demo Corp Ltd')

        # Create demo superuser
        if not User.objects.filter(username='analyst').exists():
            user = User.objects.create_superuser(
                username='analyst',
                email='analyst@democorp.com',
                password='breathe2024',
                first_name='Demo',
                last_name='Analyst'
            )
            self.stdout.write(self.style.SUCCESS('Created user: analyst / breathe2024'))
        else:
            user = User.objects.get(username='analyst')
            self.stdout.write('User already exists: analyst')

        if options['with_data']:
            self.ingest_samples(tenant, user)

    def ingest_samples(self, tenant, user):
        sample_dir = os.path.join(os.path.dirname(__file__), '..', '..', '..', 'sample_data')
        sample_dir = os.path.abspath(sample_dir)

        samples = [
            ('sap_mb51_sample.csv', 'SAP'),
            ('utility_bescom_sample.csv', 'UTILITY'),
            ('travel_concur_sample.csv', 'TRAVEL'),
        ]

        for filename, source_type in samples:
            filepath = os.path.join(sample_dir, filename)
            if not os.path.exists(filepath):
                self.stdout.write(self.style.WARNING(f'Sample file not found: {filepath}'))
                continue

            with open(filepath, 'rb') as f:
                file_bytes = f.read()

            batch = IngestionBatch.objects.create(
                tenant=tenant,
                source_type=source_type,
                uploaded_by=user,
                filename=filename,
                status=IngestionBatch.Status.PROCESSING,
            )

            try:
                summary = run_ingestion_pipeline(batch, file_bytes)
                self.stdout.write(
                    self.style.SUCCESS(
                        f'Ingested {filename}: {summary}'
                    )
                )
            except Exception as e:
                self.stdout.write(self.style.ERROR(f'Failed {filename}: {e}'))
