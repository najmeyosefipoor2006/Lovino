from django.test import TestCase
import io
import json
import tempfile
from pathlib import Path
from django.core.management import call_command
from catalog.models import Service


class CatalogOperationsTests(TestCase):
    def test_demo_gaps_are_synthetic_idempotent_and_dry_run_safe(self):
        Service.objects.create(name='نمونه موجود',city='تهران',service_type='photographer',is_demo=True)
        call_command('seed_demo_services',dry_run=True,stdout=io.StringIO())
        self.assertEqual(Service.objects.count(),1)
        call_command('seed_demo_services',stdout=io.StringIO())
        self.assertEqual(Service.objects.count(),9)
        call_command('seed_demo_services',stdout=io.StringIO())
        self.assertEqual(Service.objects.count(),9)
        examples = Service.objects.exclude(service_type='photographer')
        self.assertTrue(all(row.is_demo and not row.phone and not row.address and row.source_data.get('synthetic') for row in examples))

    def test_partial_import_preserves_manual_price_configuration(self):
        row = Service.objects.create(dataset_id=54321,name='عکاس',city='تهران',service_type='photographer',base_price=1000,pricing_mode='base_plus_guest',price_per_guest=10,tier='premium',is_demo=True)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'services.json'
            path.write_text(json.dumps([{'id':54321,'name':'نام تازه','city':'تهران','service_type':'photographer','base_price':2000}]),encoding='utf-8')
            call_command('import_services',str(path),stdout=io.StringIO())
        row.refresh_from_db()
        self.assertEqual(row.base_price,2000)
        self.assertEqual(row.pricing_mode,'base_plus_guest')
        self.assertEqual(row.price_per_guest,10)
        self.assertEqual(row.tier,'premium')
        self.assertTrue(row.is_demo)

    def test_audit_distinguishes_real_and_demo_coverage(self):
        Service.objects.create(name='واقعی',city='تهران',service_type='music',base_price=1000)
        Service.objects.create(name='نمونه',city='تهران',service_type='cake',base_price=1000,is_demo=True)
        output = io.StringIO(); call_command('audit_catalog',json=True,stdout=output)
        report = json.loads(output.getvalue())
        self.assertEqual(report['real'],1)
        self.assertEqual(report['demo'],1)
        self.assertEqual(report['cities']['تهران']['cake']['real'],0)
