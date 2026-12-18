import json
from django.test import TestCase, Client, override_settings
from catalog.models import Service, Hall
from ai_chat.planner import CATEGORIES, build_package
from memory.models import AssistantMemory
from weddings.models import EconomyPlan, SavedPackage
from weddings.economy import compare_economy


@override_settings(WEDDING_ALLOW_DEMO=True)
class EconomyTests(TestCase):
    facts = {'budget':500_000_000,'guest_count':300,'city':'تهران'}

    def setUp(self):
        self.client.get('/wedding/economy/')
        self.key = 'guest:' + self.client.session['chat_guest_key']
        AssistantMemory.objects.create(owner_key=self.key,facts=self.facts)
        Hall.objects.create(name='تالار',city='تهران',base_price=10_000_000,price_per_guest=400_000,max_capacity=500)
        for key,category in CATEGORIES.items():
            if key == 'hall': continue
            Service.objects.create(name='اقتصادی '+key,city='تهران',service_type=category,base_price=1_000_000,tier='economy')
            Service.objects.create(name='استاندارد '+key,city='تهران',service_type=category,base_price=2_000_000,tier='standard')
        self.premium = Service.objects.create(name='عکاسی مهم',city='تهران',service_type='photographer',base_price=20_000_000,tier='premium')

    def post(self,data):
        return self.client.post('/wedding/api/economy/',json.dumps(data),content_type='application/json')

    def test_comparison_and_protected_quality(self):
        result = compare_economy(self.facts,protected=['photo'])
        photo = next(row for row in result['economic']['rows'] if row['key']=='photo')
        self.assertEqual(photo['service']['id'],self.premium.pk)
        music = next(row for row in result['economic']['rows'] if row['key']=='music')
        self.assertEqual(music['service']['tier'],'economy')
        self.assertGreater(result['comparable_saving'],0)
        self.assertTrue(result['same_coverage'])

    def test_missing_category_does_not_inflate_savings(self):
        Service.objects.filter(service_type='music').delete()
        result = compare_economy(self.facts)
        music = next(row for row in result['comparisons'] if row['key']=='music')
        self.assertIsNone(music['saving'])
        self.assertEqual(result['comparable_saving'],sum(row['saving'] for row in result['comparisons'] if row['saving'] is not None))

    def test_excluding_is_not_saving_same_service(self):
        result = compare_economy(self.facts,excluded=['music'])
        self.assertFalse(result['same_coverage'])
        music = next(row for row in result['comparisons'] if row['key']=='music')
        self.assertIsNone(music['saving'])
        self.assertEqual(music['status'],'excluded')

    def test_target_budget_guests_and_exact_budget_invariants(self):
        result = compare_economy(self.facts,target_percent=20,fewer_guests=30)
        pkg = result['economic']
        self.assertEqual(pkg['budget'],400_000_000)
        self.assertEqual(pkg['guest_count'],270)
        self.assertEqual(pkg['total_selected']+pkg['pending_allocation']+pkg['misc']+pkg['reserve']+pkg['free_balance'],pkg['budget'])

    def test_saved_preview_does_not_change_profile_and_save_is_idempotent(self):
        response = self.post({**self.facts,'target_percent':10,'fewer_guests':20,'protected':['photo'],'excluded':[]})
        self.assertEqual(response.status_code,200,response.content)
        self.assertEqual(EconomyPlan.objects.count(),1)
        self.assertEqual(AssistantMemory.objects.get(owner_key=self.key).facts,self.facts)
        self.assertEqual(SavedPackage.objects.count(),0)
        first = self.post({'action':'save'}).json()['package_id']
        self.assertEqual(self.post({'action':'save'}).json()['package_id'],first)
        self.assertEqual(SavedPackage.objects.count(),1)
        self.assertTrue(SavedPackage.objects.get().snapshot['scenario'])

    def test_owner_isolation(self):
        self.post(self.facts)
        other = Client()
        response = other.get('/wedding/api/economy/').json()
        self.assertEqual(response['result'],{})
        self.assertEqual(other.post('/wedding/api/economy/',json.dumps({'action':'save'}),content_type='application/json').status_code,400)

    def test_invalid_conflicts_and_ranges(self):
        for updates in [{'target_percent':41},{'fewer_guests':300},{'protected':['photo'],'excluded':['photo']},{'excluded':['hall']},{'protected':['photo','hall','dress','decor']},{'budget':False}]:
            self.assertEqual(self.post({**self.facts,**updates}).status_code,400)
        self.assertEqual(EconomyPlan.objects.count(),0)
