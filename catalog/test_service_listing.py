from django.test import TestCase, override_settings
from catalog.models import Hall, Service


@override_settings(WEDDING_ALLOW_DEMO=True)
class ServiceListingTests(TestCase):
    def setUp(self):
        Hall.objects.create(name='تالار آفتاب', city='تهران', base_price=10_000_000, price_per_guest=500_000, min_capacity=1, max_capacity=400)
        Service.objects.create(name='آتلیه آزمایشی', city='کرج', service_type='photographer', base_price=2_000_000, is_demo=True)
        Service.objects.create(name='غیرفعال', city='تهران', service_type='music', base_price=500, is_active=False)

    def test_search_filter_and_price_breakdown(self):
        page = self.client.get('/catalog/services/', {'q':'آفتاب','city':'تهران','type':'hall','guests':'۳۰۰'})
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'تالار آفتاب')
        self.assertContains(page, '160,000,000')
        self.assertNotContains(page, 'آتلیه آزمایشی')
        self.assertNotContains(page, 'غیرفعال')
        self.assertContains(page, '/ai-chat/')

    def test_demo_and_unknown_price_are_not_misrepresented(self):
        Service.objects.create(name='بدون قیمت', city='تهران', service_type='music', base_price=None)
        page = self.client.get('/catalog/services/')
        self.assertContains(page, 'نمایشی و تأییدنشده')
        self.assertContains(page, 'ثبت نشده')

    @override_settings(WEDDING_ALLOW_DEMO=False)
    def test_demo_visibility_setting_is_applied(self):
        service = Service.objects.get(name='آتلیه آزمایشی')
        self.assertNotContains(self.client.get('/catalog/services/'), service.name)
        self.assertEqual(self.client.get(f'/catalog/services/{service.pk}/').status_code, 404)
