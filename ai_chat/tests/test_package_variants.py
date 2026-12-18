import json
import uuid

from django.test import Client, TestCase, override_settings

from ai_chat.engine import process_message
from ai_chat.models import Conversation, Message
from ai_chat.planner import build_package_variants
from catalog.models import Hall, Service
from weddings.models import SavedPackage


@override_settings(WEDDING_AI_ENABLED=False, WEDDING_ALLOW_DEMO=True)
class PackageVariantsTests(TestCase):
    def setUp(self):
        self.facts = {
            'budget': 400_000_000, 'guest_count': 200, 'city': 'تهران',
            'excluded_categories': ['salon','dress','decor','music','transport','cake','invitations'],
            'package_brief': {stage: True for stage in ('brief_services','brief_features','brief_priorities','brief_lower')},
            'require_parking': True, 'category_limits': {'photo': 30_000_000},
        }
        for index, price, tier in [(1,10_000_000,'premium'),(2,5_000_000,'economy'),(3,7_000_000,'standard')]:
            Hall.objects.create(name=f'تالار {index}',city='تهران',base_price=price,pricing_mode='fixed',min_capacity=1,max_capacity=300,has_parking=True,tier=tier)
            Service.objects.create(name=f'عکاس {index}',city='تهران',service_type='photographer',base_price=price,tier=tier)
        Hall.objects.create(name='بدون پارکینگ',city='تهران',base_price=1,pricing_mode='fixed',min_capacity=1,max_capacity=300,has_parking=False,tier='premium')

    def test_distinct_choices_obey_same_requirements_and_budget(self):
        options = build_package_variants(self.facts)
        self.assertEqual([o['variant_key'] for o in options], ['balanced','economy','alternative'])
        signatures = []
        for package in options:
            self.assertEqual(package['budget'], self.facts['budget'])
            self.assertEqual(package['guest_count'], 200)
            self.assertEqual(sum(row['amount'] for row in package['allocations']), package['budget'])
            self.assertLessEqual(package['total_selected'] + package['pending_allocation'] + package['reserve'] + package['misc'], package['budget'])
            self.assertEqual(next(r for r in package['rows'] if r['key']=='music')['status'], 'excluded')
            self.assertTrue(next(r for r in package['rows'] if r['key']=='hall')['service']['has_parking'])
            self.assertLessEqual(next(r for r in package['rows'] if r['key']=='photo')['service']['cost'], 30_000_000)
            signatures.append(tuple(r['service']['id'] for r in package['rows'] if r['service']))
        self.assertEqual(len(set(signatures)), len(signatures))
        self.assertLess(options[1]['total_selected'], options[0]['total_selected'])

    def test_missing_or_identical_results_are_not_fabricated(self):
        options = build_package_variants({**self.facts, 'city': 'شهر بدون خدمت'})
        self.assertEqual(len(options), 1)
        self.assertFalse(options[0]['complete'])
        self.assertEqual(options[0]['selected_count'], 0)

    def test_select_and_compare_grounded_options(self):
        options = build_package_variants(self.facts)
        selected = process_message('پکیج اقتصادی رو انتخاب می‌کنم',self.facts,latest_package=options[0],latest_options=options)
        self.assertEqual(selected.payload['package']['variant_key'],'economy')
        self.assertEqual(selected.facts['selection_mode'], 'economy')
        response = process_message('کدوم پکیج ارزون تره؟',self.facts,latest_package=options[0],latest_options=options)
        self.assertEqual(response.payload['mode'],'comparison')
        self.assertIn(f"{options[1]['total_selected']:,}",response.content)

    def test_budget_change_does_not_select_stale_variant(self):
        options = build_package_variants(self.facts)
        response = process_message('پکیج اقتصادی میخوام با بودجه ۸۰۰ میلیون تومان', self.facts, latest_package=options[0], latest_options=options)
        self.assertEqual(response.facts['budget'], 800_000_000)
        self.assertNotEqual(response.payload.get('package', {}).get('budget'), self.facts['budget'])

    def test_save_each_variant_from_server_snapshot_and_export(self):
        client = Client(); client.get('/ai-chat/')
        key = 'guest:' + client.session['chat_guest_key']
        conversation = Conversation.objects.create(owner_key=key, facts=self.facts)
        options = build_package_variants(self.facts)
        message = Message.objects.create(conversation=conversation,role='assistant',sequence=1,content='پیشنهادها',payload={'package':options[0],'packages':options})
        url = '/wedding/api/packages/'
        def save(variant, browser=client):
            return browser.post(url,json.dumps({'message_id':str(message.pk),'variant':variant}),content_type='application/json')
        for option in options[:2]:
            result = save(option['variant_key'])
            self.assertEqual(result.status_code,201,result.content)
            self.assertEqual(save(option['variant_key']).status_code,200)
        self.assertEqual(save('main').status_code, 200)
        self.assertEqual(SavedPackage.objects.filter(owner_key=key).count(),2)
        self.assertEqual(save('invented').status_code,400)
        self.assertEqual(save('balanced',Client()).status_code,404)
        exported = client.get(f'/ai-chat/api/conversations/{conversation.pk}/export/').content.decode()
        self.assertIn(options[0]['title'],exported)
        self.assertIn(options[1]['title'],exported)

    def test_profile_correction_during_interview_keeps_question(self):
        first = process_message('بودجه من ۴۰۰ میلیون و ۲۰۰ مهمان در تهران؛ پکیج بچین', {})
        self.assertEqual(first.pending_field, 'brief_services')
        second = process_message('بودجه رو به ۵۰۰ میلیون تغییر بده', first.facts, first.pending_field)
        self.assertEqual(second.facts['budget'],500_000_000)
        self.assertEqual(second.pending_field,'brief_services')
        third = process_message('بودجه رو ۵۰ میلیون کمتر کن',second.facts,second.pending_field)
        self.assertEqual(third.facts['budget'],450_000_000)
        self.assertEqual(third.pending_field,'brief_services')
