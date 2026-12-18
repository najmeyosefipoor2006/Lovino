import json
import uuid
from unittest.mock import patch

from django.test import TestCase, override_settings

from ai_chat.budget import compute_budget
from ai_chat.engine import process_message
from ai_chat.models import Conversation
from catalog.models import Hall, Service
from memory.models import AssistantMemory


@override_settings(WEDDING_AI_ENABLED=False, WEDDING_ALLOW_DEMO=True)
class PackageInterviewTests(TestCase):
    def setUp(self):
        self.base = {'budget': 500_000_000, 'guest_count': 300, 'city': 'تهران'}

    def test_complete_interview_is_persistent_and_controls_package(self):
        hall = Hall.objects.create(name='تالار بدون پارکینگ', city='تهران', base_price=1_000_000, price_per_guest=100_000, min_capacity=1, max_capacity=400, has_parking=False, has_open_space=True)
        Hall.objects.create(name='تالار دارای پارکینگ', city='تهران', base_price=1_000_000, price_per_guest=100_000, min_capacity=1, max_capacity=400, has_parking=True, has_open_space=True)
        for kind in ('photographer', 'dress'):
            Service.objects.create(name=kind, city='تهران', service_type=kind, base_price=1_000_000)
        conversation = self.client.post('/ai-chat/api/conversations/', '{}', content_type='application/json').json()['conversation']
        url = f"/ai-chat/api/conversations/{conversation['id']}/messages/"
        def send(text):
            response = self.client.post(url, json.dumps({'message':text,'client_id':str(uuid.uuid4())}), content_type='application/json')
            self.assertEqual(response.status_code, 200)
            return response.json()
        data = send('بودجه من ۵۰۰ میلیون تومانه، ۳۰۰ مهمان دارم، مراسمم در تهرانه. پکیج بچین')
        self.assertIn('خدمات', data['message']['content'])
        self.assertNotIn('package', data['message']['payload'])
        data = send('فقط تالار و عکاسی و لباس میخوام، موسیقی نمیخوام')
        self.assertIn('امکانات', data['message']['content'])
        self.assertIn('music', data['conversation']['facts']['excluded_categories'])
        data = send('پارکینگ نمیخوام و فضای باز میخوام')
        self.assertIn('مهم‌تر', data['message']['content'])
        self.assertTrue(data['conversation']['facts']['forbid_parking'])
        self.assertTrue(data['conversation']['facts']['require_open_space'])
        data = send('عکاسی')
        self.assertIn('اهمیت کمتری', data['message']['content'])
        self.assertEqual(data['conversation']['facts']['priorities'], ['photo'])
        data = send('لباس')
        package = data['message']['payload']['package']
        self.assertEqual(data['conversation']['facts']['low_priorities'], ['dress'])
        self.assertEqual(next(row for row in package['rows'] if row['key'] == 'hall')['service']['id'], hall.pk)
        self.assertEqual(next(row for row in package['rows'] if row['key'] == 'music')['status'], 'excluded')
        self.assertGreater(next(row for row in package['rows'] if row['key'] == 'photo')['allocation'], next(row for row in package['rows'] if row['key'] == 'dress')['allocation'])
        self.assertIn('نیاز به تأیید', ' '.join(package['notices']))
        self.assertEqual(Conversation.objects.get(pk=conversation['id']).pending_field, '')
        self.assertEqual(AssistantMemory.objects.get().facts['package_brief']['brief_lower'], True)

    def test_no_implicit_exclusions_and_no_conflicting_priority(self):
        first = process_message('پکیج بچین', self.base)
        rejected = process_message('موسیقی نمیخوام', first.facts, first.pending_field)
        self.assertEqual(rejected.pending_field, 'brief_services')
        self.assertNotIn('excluded_categories', rejected.facts)
        accepted = process_message('همه به جز موسیقی', rejected.facts, rejected.pending_field)
        self.assertEqual(accepted.facts['excluded_categories'], ['music'])
        step = process_message('شرط خاصی ندارم', accepted.facts, accepted.pending_field)
        invalid = process_message('موسیقی', step.facts, step.pending_field)
        self.assertEqual(invalid.pending_field, 'brief_priorities')
        step = process_message('عکاسی', invalid.facts, invalid.pending_field)
        conflict = process_message('عکاسی', step.facts, step.pending_field)
        self.assertEqual(conflict.pending_field, 'brief_lower')
        final = process_message('هیچکدام', conflict.facts, conflict.pending_field)
        self.assertIn('package', final.payload)

    def test_interrupted_question_keeps_interview_step(self):
        step = process_message('پکیج بچین', self.base)
        with patch('ai_chat.engine.ask_ollama', return_value=json.dumps({'intent':'advice','facts':[],'reply':'برای قرارداد نمونه کار و زمان تحویل را بررسی کن.'})):
            answer = process_message('برای انتخاب عکاس چه سوالی بپرسم؟', step.facts, step.pending_field)
        self.assertEqual(answer.pending_field, 'brief_services')
        self.assertNotIn('package', answer.payload)
        resumed = process_message('ادامه', answer.facts, answer.pending_field)
        self.assertEqual(resumed.pending_field, 'brief_services')

    def test_hall_can_be_excluded_and_low_priority_changes_weight(self):
        baseline = compute_budget(500_000_000, 300, excluded=['hall'])
        reduced = compute_budget(500_000_000, 300, excluded=['hall'], low_priorities=['dress'])
        self.assertEqual(reduced.amounts['hall'], 0)
        self.assertLess(reduced.amounts['dress'], baseline.amounts['dress'])
        self.assertEqual(sum(reduced.amounts.values()), 500_000_000)

    def test_later_priority_change_does_not_exclude_service(self):
        from ai_chat.extractors import extract_updates
        changes, errors = extract_updates('عکاسی مهم نیست', {'priorities':['photo']})
        self.assertFalse(errors)
        self.assertEqual(changes['priorities'], [])
        self.assertEqual(changes['low_priorities'], ['photo'])
        self.assertNotIn('excluded_categories', changes)

    def test_mixed_high_and_low_priorities_are_not_confused(self):
        first = process_message('پکیج بچین', self.base)
        services = process_message('همه', first.facts, first.pending_field)
        features = process_message('شرط خاصی ندارم', services.facts, services.pending_field)
        priorities = process_message('عکاسی مهمتره، گل آرایی کم اهمیت تره', features.facts, features.pending_field)
        self.assertEqual(priorities.facts['priorities'], ['photo'])
        self.assertEqual(priorities.facts['low_priorities'], ['decor'])
        final = process_message('همون', priorities.facts, priorities.pending_field)
        self.assertEqual(final.facts['low_priorities'], ['decor'])
        self.assertIn('package', final.payload)

    def test_new_package_request_restarts_interview(self):
        from ai_chat.planner import build_package
        complete = {**self.base, 'package_brief': {stage: True for stage in ('brief_services','brief_features','brief_priorities','brief_lower')}}
        reply = process_message('یک پکیج تازه برام بچین', complete, latest_package=build_package(complete))
        self.assertEqual(reply.pending_field, 'brief_services')
        self.assertNotIn('package', reply.payload)

    def test_user_can_choose_services_without_hall(self):
        first = process_message('پکیج بچین', self.base)
        answer = process_message('فقط عکاسی و لباس میخوام', first.facts, first.pending_field)
        self.assertIn('hall', answer.facts['excluded_categories'])
        self.assertNotIn('photo', answer.facts['excluded_categories'])

    def test_explicit_absence_of_venue_feature_is_respected(self):
        first = process_message('پکیج بچین', self.base)
        services = process_message('همه', first.facts, first.pending_field)
        answer = process_message('پارکینگ نداشته باشه و فضای باز داشته باشه', services.facts, services.pending_field)
        self.assertTrue(answer.facts['forbid_parking'])
        self.assertFalse(answer.facts['require_parking'])
        self.assertTrue(answer.facts['require_open_space'])

    def test_vendor_lookup_goes_to_catalog_without_package(self):
        answer = process_message('یه عکاس خوب سراغ داری؟', self.base)
        self.assertEqual(answer.payload['mode'], 'catalog_lookup')
        self.assertIn('type=photographer', answer.payload['catalog_link'])
        self.assertNotIn('package', answer.payload)

    def test_new_conversation_reconfirms_previously_answered_choices(self):
        self.client.get('/ai-chat/')
        session = self.client.session
        key = 'guest:' + session['chat_guest_key']
        AssistantMemory.objects.create(owner_key=key, facts={**self.base, 'package_brief': {stage: True for stage in ('brief_services','brief_features','brief_priorities','brief_lower')}})
        conversation = self.client.post('/ai-chat/api/conversations/', '{}', content_type='application/json').json()['conversation']
        self.assertNotIn('package_brief', conversation['facts'])
        answer = process_message('پکیج بچین', conversation['facts'])
        self.assertEqual(answer.pending_field, 'brief_services')

    def test_interview_question_mark_does_not_select_a_service(self):
        first = process_message('پکیج بچین', self.base)
        with patch('ai_chat.engine.ask_ollama', return_value=json.dumps({'intent':'advice','facts':[],'reply':'به نمونه کار و قرارداد دقت کن.'})):
            reply = process_message('بهترین عکاس کیه؟', first.facts, first.pending_field)
        self.assertEqual(reply.pending_field, 'brief_services')
        self.assertNotIn('package_brief', reply.facts)
        self.assertEqual(reply.payload['mode'], 'catalog_lookup')
