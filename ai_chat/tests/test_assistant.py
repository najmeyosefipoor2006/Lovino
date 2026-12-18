import json
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from catalog.models import BeautySalon, Hall, Service
from catalog.pricing import estimate_service_cost
from memory.models import AssistantMemory
from ai_chat.budget import compute_budget
from ai_chat.engine import process_message
from ai_chat.extractors import extract_budget, extract_city, extract_guest_count, extract_requirements, extract_updates
from ai_chat.models import Conversation, Message
from ai_chat.ollama_client import OllamaUnavailableError
from ai_chat.planner import CATEGORIES, build_package


def interviewed(facts):
    return {**facts, 'package_brief': {key: True for key in ('brief_services','brief_features','brief_priorities','brief_lower')}}


class PersianExtractionTests(SimpleTestCase):
    def test_user_example(self):
        facts, errors = extract_updates('بودجه من ۵۰۰ میلیون تومانه، ۳۰۰ مهمان دارم، مراسمم در تهرانه', {})
        self.assertEqual(facts, {'budget':500_000_000,'guest_count':300,'city':'تهران'})
        self.assertEqual(errors, [])

    def test_colloquial_written_numbers(self):
        facts, _ = extract_updates('پونصد میلیون بودجه دارم و سیصد نفر مهمون داریم تهرون', {})
        self.assertEqual(facts['budget'], 500_000_000)
        self.assertEqual(facts['guest_count'], 300)
        self.assertEqual(facts['city'], 'تهران')

    def test_arabic_and_decimal_rial(self):
        self.assertEqual(extract_budget('بودجه من ٥ میلیارد ریاله'), 500_000_000)
        self.assertEqual(extract_budget('بودجه ۱٫۵ میلیارد تومان'), 1_500_000_000)
        self.assertEqual(extract_budget('بودجه یک و نیم میلیارد تومان'), 1_500_000_000)
        self.assertEqual(extract_budget('بودجه ۵۰۰٬۰۰۰٬۰۰۰ تومان'), 500_000_000)

    def test_category_amount_is_not_total(self):
        self.assertIsNone(extract_budget('بودجه عکاسی ۴۰ میلیون باشه'))
        self.assertIsNone(extract_guest_count('بودجه ۵۰۰ میلیون تومان'))

    def test_pending_short_answers(self):
        self.assertEqual(extract_updates('۳۰۰', {}, 'guest_count')[0]['guest_count'],300)
        self.assertEqual(extract_updates('پانصد میلیون', {}, 'budget')[0]['budget'],500_000_000)

    def test_negative_requirements_can_be_reversed(self):
        self.assertEqual(extract_requirements('پارکینگ نمیخوام، فضای باز لازم نیست'),{'require_parking':False,'require_open_space':False})
        self.assertEqual(extract_updates('نه پارکینگ', {'require_parking':True})[0]['require_parking'],False)

    def test_hypothetical_does_not_update_profile(self):
        self.assertEqual(extract_updates('اگه بودجه ۸۰۰ میلیون باشه چی؟', {'budget':500_000_000})[0],{})

    def test_negated_city_and_style(self):
        self.assertEqual(extract_city('تهران نمیخوام کرج باشه'),'کرج')
        self.assertNotIn('style',extract_updates('مدرن نمیخوام',{})[0])

    def test_guest_changes_and_units(self):
        self.assertEqual(extract_guest_count('مهمونام ۳۵۰ شدن'),350)
        self.assertEqual(extract_guest_count('۳۰۰ تا مهمون'),300)

    def test_invalid_input_preserves_previous_value(self):
        updates, errors = extract_updates('بودجه من ۰ تومان، ۰ مهمان دارم',{'budget':1000,'guest_count':3})
        self.assertNotIn('budget',updates)
        self.assertNotIn('guest_count',updates)
        self.assertTrue(errors)

    def test_priority_exclusion_and_dates(self):
        self.assertEqual(extract_updates('عکاسی برام مهمتره',{})[0]['priorities'],['photo'])
        self.assertEqual(extract_updates('موسیقی نمیخوام',{})[0]['excluded_categories'],['music'])
        self.assertEqual(extract_updates('تاریخ مراسم ۱۴۰۶/۰۲/۲۰',{})[0]['wedding_date'],'1406/02/20')
        self.assertTrue(extract_updates('تاریخ مراسم ۱۴۰۶/۱۳/۲۰',{})[1])

    def test_budget_rounding_priorities_and_exclusions(self):
        for amount in [1,101,500_000_001,10**15]:
            result = compute_budget(amount,300)
            self.assertEqual(sum(result.amounts.values()),amount)
        normal = compute_budget(500_000_000,300)
        changed = compute_budget(500_000_000,300,['photo'],['music'])
        self.assertGreater(changed.amounts['photo'],normal.amounts['photo'])
        self.assertEqual(changed.amounts['music'],0)
        self.assertEqual(sum(changed.amounts.values()),500_000_000)
        for value in [True,-1,0,1.5,10**16]:
            with self.assertRaises(ValueError): compute_budget(value,300)

    def test_category_price_cap_is_not_total_budget(self):
        updates, _ = extract_updates('بودجه عکاسی ۴۰ میلیون تومن باشه',{})
        self.assertNotIn('budget',updates)
        self.assertEqual(updates['category_limits'],{'photo':40_000_000})
        result=compute_budget(500_000_000,300,limits={'photo':40_000_000})
        self.assertLessEqual(result.amounts['photo'],40_000_000)
        self.assertEqual(sum(result.amounts.values()),500_000_000)


@override_settings(WEDDING_ALLOW_DEMO=True,WEDDING_AI_ENABLED=False)
class PackageTests(TestCase):
    def setUp(self):
        self.facts = {'budget':500_000_000,'guest_count':300,'city':'تهران'}
        self.hall = Hall.objects.create(name='تالار آزمون',city='تهران',base_price=30_000_000,price_per_guest=700_000,min_capacity=100,max_capacity=400,address='آدرس آزمون',phone='02100000000',has_parking=True)
        for category, service_type in CATEGORIES.items():
            if category == 'hall': continue
            model = BeautySalon if category == 'salon' else Service
            model.objects.create(name='خدمت '+category,city='تهران',service_type=service_type,base_price=5_000_000,phone='02100000001',address='آدرس آزمون')

    def test_total_includes_entrance_and_guest_price(self):
        self.assertEqual(estimate_service_cost(self.hall,300),240_000_000)
        package = build_package(self.facts)
        self.assertTrue(package['complete'])
        self.assertEqual(package['total_selected'],280_000_000)
        self.assertEqual(sum(row['amount'] for row in package['allocations']),500_000_000)
        self.assertEqual(package['total_selected']+package['pending_allocation']+package['reserve']+package['misc']+package['free_balance'],500_000_000)

    def test_salon_does_not_multiply_guest_price(self):
        salon = BeautySalon.objects.first(); salon.price_per_guest=9_000_000; salon.save()
        self.assertEqual(estimate_service_cost(salon,300),5_000_000)

    def test_unknown_prices_not_free(self):
        Service.objects.filter(service_type='photographer').update(base_price=None)
        package = build_package(self.facts)
        row = next(row for row in package['rows'] if row['key']=='photo')
        self.assertEqual(row['status'],'unpriced'); self.assertIsNone(row['service'])
        self.assertFalse(package['complete']); self.assertGreater(package['pending_allocation'],0)

    def test_missing_category_and_city_never_fabricates_service(self):
        package = build_package({**self.facts,'city':'شهر بدون خدمت'})
        self.assertFalse(package['complete']); self.assertEqual(package['total_selected'],0)
        self.assertTrue(all(row['status']=='missing' for row in package['rows']))

    def test_capacity_and_requirements_are_hard_constraints(self):
        for changes in [{'guest_count':500},{'require_open_space':True}]:
            package = build_package({**self.facts,**changes})
            self.assertIsNone(package['rows'][0]['service'])

    def test_demo_not_selected_when_disabled(self):
        Service.objects.all().update(is_demo=True)
        with override_settings(WEDDING_ALLOW_DEMO=False):
            package = build_package(self.facts)
        self.assertEqual(package['selected_count'],0)

    def test_reallocation_preserves_reserve_and_allocation_sum(self):
        self.hall.base_price=70_000_000; self.hall.save()
        package = build_package(self.facts)
        self.assertTrue(package['reallocated']); self.assertTrue(package['complete'])
        self.assertEqual(package['rows'][0]['service']['cost'],280_000_000)
        self.assertEqual(sum(row['amount'] for row in package['allocations']),500_000_000)
        self.assertGreaterEqual(package['reserve'],25_000_000)

    def test_too_small_budget_no_overspend(self):
        package = build_package({**self.facts,'budget':100_000_000})
        self.assertGreater(package['shortfall'],0)
        self.assertFalse(package['complete'])
        self.assertLessEqual(package['total_selected']+package['pending_allocation']+package['reserve']+package['misc'],package['budget'])

    def test_inactive_excluded(self):
        self.hall.is_active=False; self.hall.save()
        self.assertIsNone(build_package(self.facts)['rows'][0]['service'])

    def test_excluded_categories_need_no_vendor(self):
        Service.objects.filter(service_type='music').delete()
        package = build_package({**self.facts,'excluded_categories':['music']})
        self.assertTrue(package['complete'])
        self.assertEqual(next(row for row in package['rows'] if row['key']=='music')['allocation'],0)

    def test_style_and_luxury_tier_have_actual_effect(self):
        Service.objects.filter(service_type='dress').update(style='مدرن')
        premium = Service.objects.create(name='لباس ویژه',service_type='dress',city='تهران',base_price=20_000_000,tier='premium',style='لوکس',address='آدرس',phone='02100000000')
        package = build_package({**self.facts,'style':'لوکس'})
        self.assertEqual(next(row for row in package['rows'] if row['key']=='dress')['service']['id'],premium.pk)

    def test_advice_is_not_blocked_by_missing_profile(self):
        result = process_message('چطور تالار مناسب انتخاب کنم؟',{})
        self.assertEqual(result.payload['mode'],'local')
        self.assertIn('ظرفیت',result.content)
        self.assertEqual(result.facts,{})

    def test_followup_short_answer_starts_package_interview(self):
        reply = process_message('۳۰۰',{'budget':500_000_000,'city':'تهران'},'guest_count')
        self.assertEqual(reply.pending_field,'brief_services')
        self.assertNotIn('package',reply.payload)

    def test_ai_context_and_validated_extraction(self):
        result = {'intent':'advice','reply':'برنامه کارها رو مرحله به مرحله پیش ببر.','facts':[]}
        with patch('ai_chat.engine.ask_ollama',return_value=json.dumps(result)) as model:
            reply = process_message('برای روز مراسم چه برنامه زمانی داشته باشم؟',self.facts,history=[{'role':'user','content':'لباس سفید دوست دارم'}])
        self.assertEqual(reply.payload['mode'],'ai')
        self.assertIn('لباس سفید',json.dumps(model.call_args.args[0],ensure_ascii=False))

    def test_model_cannot_invent_contact_or_price(self):
        for reply in ['شماره: 02112345678','قیمت ۵۰۰ میلیون تومان است']:
            with patch('ai_chat.engine.ask_ollama',return_value=json.dumps({'intent':'advice','reply':reply,'facts':[]})):
                result = process_message('چطور تالار مناسب انتخاب کنم؟',{})
            self.assertEqual(result.payload['mode'],'local')

    def test_explicit_category_cap_is_never_reallocated_away(self):
        package=build_package({**self.facts,'category_limits':{'photo':1_000_000}})
        row=next(row for row in package['rows'] if row['key']=='photo')
        self.assertEqual(row['status'],'over_budget')
        self.assertEqual(row['allocation'],1_000_000)
        self.assertIsNone(row['service'])
        self.assertEqual(sum(row['amount'] for row in package['allocations']),500_000_000)

    def test_change_selected_supplier(self):
        package=build_package(self.facts)
        original=next(row for row in package['rows'] if row['key']=='photo')['service']['id']
        alternative=Service.objects.create(name='عکاس دوم',service_type='photographer',city='تهران',base_price=7_000_000,phone='02100000000',address='آدرس')
        reply=process_message('عکاسی رو عوض کن',interviewed(self.facts),latest_package=package)
        self.assertIn(original,reply.facts['excluded_service_ids'])
        chosen=next(row for row in reply.payload['package']['rows'] if row['key']=='photo')['service']
        self.assertEqual(chosen['id'],alternative.pk)

    def test_hypothetical_budget_gets_math_without_changing_memory(self):
        reply=process_message('اگه بودجه ۸۰۰ میلیون باشه برای ۳۰۰ مهمان تهران کافیه؟',interviewed(self.facts))
        self.assertEqual(reply.facts['budget'],500_000_000)
        self.assertEqual(reply.payload['package']['budget'],800_000_000)
        self.assertTrue(reply.payload['package']['scenario'])

    def test_model_cannot_store_today_as_wedding_date(self):
        result={'intent':'chat','reply':'برنامه روز مراسم رو تنظیم کن.','facts':[{'key':'wedding_date','value':'2026-10-09','evidence':'اطلاعات معتبر today 2026-10-09'}]}
        with patch('ai_chat.engine.ask_ollama',return_value=json.dumps(result)):
            reply=process_message('برای هماهنگی روز مراسم چه کار کنم؟',{})
        self.assertNotIn('wedding_date',reply.facts)

    def test_better_tier_and_economy_have_distinct_results(self):
        premium=Service.objects.create(name='عکاس ویژه',service_type='photographer',city='تهران',base_price=30_000_000,tier='premium',address='آدرس',phone='02100000000')
        package=build_package(self.facts)
        selected=next(row for row in package['rows'] if row['key']=='photo')['service']
        self.assertEqual(selected['id'],premium.pk)
        reply=process_message('پکیج رو ارزون تر کن',interviewed(self.facts),latest_package=package)
        self.assertEqual(reply.facts['selection_mode'],'economy')
        cheaper=next(row for row in reply.payload['package']['rows'] if row['key']=='photo')['service']
        self.assertLess(cheaper['cost'],selected['cost'])

    def test_unknown_hall_entrance_is_not_assumed_free(self):
        self.hall.base_price=None; self.hall.save()
        self.assertIsNone(estimate_service_cost(self.hall,300))
        self.hall.pricing_mode='per_guest'; self.hall.save()
        self.assertEqual(estimate_service_cost(self.hall,300),210_000_000)


@override_settings(WEDDING_AI_ENABLED=False)
class ChatAPITests(TestCase):
    def setUp(self):
        self.client = Client()
        self.url='/ai-chat/api/conversations/'
        self.conversation = self.client.post(self.url,data='{}',content_type='application/json').json()['conversation']
        self.detail=f"{self.url}{self.conversation['id']}/"

    def send(self, text, client_id=None):
        return self.client.post(self.detail+'messages/',data=json.dumps({'message':text,'client_id':str(client_id or uuid.uuid4())}),content_type='application/json')

    def test_multiturn_package_and_history(self):
        first=self.send('بودجه من ۵۰۰ میلیون تومانه')
        self.assertEqual(first.status_code,200)
        self.assertIn('مهمان',first.json()['message']['content'])
        self.send('۳۰۰')
        last=self.send('تهران')
        self.assertNotIn('package',last.json()['message']['payload'])
        self.send('همه')
        self.send('شرط خاصی ندارم')
        self.send('عکاسی')
        last=self.send('کیک')
        self.assertIn('package',last.json()['message']['payload'])
        self.assertEqual(last.json()['conversation']['facts']['guest_count'],300)
        self.assertEqual(len(self.client.get(self.detail).json()['messages']),14)

    def test_idempotency(self):
        client_id=uuid.uuid4()
        first=self.send('سلام',client_id)
        second=self.send('سلام',client_id)
        self.assertEqual(first.json()['message']['id'],second.json()['message']['id'])
        self.assertEqual(Message.objects.count(),2)

    def test_ownership_isolation_and_export(self):
        other=Client()
        self.assertEqual(other.get(self.detail).status_code,404)
        self.assertEqual(other.post(self.detail+'messages/',data=json.dumps({'message':'سلام','client_id':str(uuid.uuid4())}),content_type='application/json').status_code,404)
        self.assertEqual(other.get(self.detail+'export/').status_code,404)
        self.assertEqual(other.delete(self.detail).status_code,404)
        self.send('سلام')
        self.assertEqual(self.client.get(self.detail+'export/').status_code,200)

    def test_csrf_and_method_restrictions(self):
        secure=Client(enforce_csrf_checks=True)
        self.assertEqual(secure.post(self.url,data='{}',content_type='application/json').status_code,403)
        self.assertEqual(self.client.get('/ai-chat/clear/').status_code,405)
        self.assertEqual(self.client.get(self.detail+'messages/').status_code,405)

    def test_database_memory_survives_new_conversation(self):
        self.send('بودجه من ۵۰۰ میلیون تومان، ۳۰۰ مهمان دارم تهران')
        fresh=self.client.post(self.url,data='{}',content_type='application/json').json()['conversation']
        self.assertEqual(fresh['facts']['budget'],500_000_000)
        self.assertNotEqual(fresh['id'],self.conversation['id'])

    def test_forgetting_removes_context_but_keeps_history(self):
        self.send('بودجه من ۵۰۰ میلیون تومان، ۳۰۰ مهمان دارم تهران')
        self.assertEqual(self.client.post('/ai-chat/api/memory/forget/').status_code,200)
        conversation=Conversation.objects.get(pk=self.conversation['id'])
        self.assertEqual(conversation.facts,{})
        self.assertEqual(conversation.context_start_sequence,2)
        self.assertEqual(conversation.messages.count(),2)
        self.assertEqual(AssistantMemory.objects.get().facts,{})

    def test_invalid_json_and_length(self):
        self.assertEqual(self.client.post(self.url,data='[1]',content_type='application/json').status_code,400)
        self.assertEqual(self.send('x'*4001).status_code,400)
        self.assertEqual(self.send('').status_code,400)

    def test_processing_lock_and_stale_recovery(self):
        Conversation.objects.filter(pk=self.conversation['id']).update(processing_token=uuid.uuid4(),processing_started_at=timezone.now())
        self.assertEqual(self.send('سلام').status_code,409)
        Conversation.objects.filter(pk=self.conversation['id']).update(processing_started_at=timezone.now()-timedelta(minutes=10))
        self.assertEqual(self.send('سلام').status_code,200)

    def test_paginated_history(self):
        conversation=Conversation.objects.get(pk=self.conversation['id'])
        Message.objects.bulk_create([Message(conversation=conversation,role='user' if n%2 else 'assistant',sequence=n,content=f'message {n}') for n in range(1,61)])
        page=self.client.get(self.detail).json()
        self.assertEqual(len(page['messages']),40); self.assertTrue(page['has_more'])
        earlier=self.client.get(self.detail+'?before=21').json()
        self.assertEqual(len(earlier['messages']),20); self.assertFalse(earlier['has_more'])

    def test_guest_history_transfers_on_login(self):
        self.send('بودجه من ۵۰۰ میلیون تومان')
        from core.app import User, hash_password
        User.objects.create(username='testuser', phone='09123456789', password=hash_password('A_Strong_Pass_473'))
        response=self.client.post('/auth/login/',{'username':'testuser','password':'A_Strong_Pass_473'})
        self.assertEqual(response.status_code,302)
        conversation=Conversation.objects.get(pk=self.conversation['id'])
        self.assertTrue(conversation.owner_key.startswith('user:'))
        self.assertEqual(self.client.get(self.detail).status_code,200)
        self.client.logout()
        self.assertEqual(self.client.get(self.detail).status_code,404)

    def test_xss_content_is_stored_as_text(self):
        response=self.send('<script>alert(1)</script> سلام')
        self.assertEqual(response.status_code,200)
        self.assertIn('<script>',response.json()['user_message']['content'])
        # Frontend uses textContent, not HTML insertion; the template stays escaped.
        self.assertNotIn(b'<script>alert(1)</script>',self.client.get('/ai-chat/').content)

    def test_crashed_request_same_id_can_recover(self):
        conversation=Conversation.objects.get(pk=self.conversation['id'])
        client_id=uuid.uuid4()
        Message.objects.create(conversation=conversation,role='user',content='سلام',sequence=1,client_id=client_id)
        conversation.processing_token=uuid.uuid4()
        conversation.processing_started_at=timezone.now()-timedelta(minutes=10)
        conversation.save()
        response=self.send('سلام',client_id)
        self.assertEqual(response.status_code,200)
        self.assertEqual(Message.objects.count(),2)

    def test_legacy_history_is_preserved(self):
        other=Client()
        session=other.session
        session['ai_chat_state']={'budget':500_000_000,'guest_count':300,'city':'تهران'}
        session['ai_chat_history']=[{'role':'user','content':'سلام قبلی'},{'role':'assistant','content':'پاسخ قبلی'}]
        session.save()
        self.assertEqual(other.get('/ai-chat/').status_code,200)
        data=other.get(self.url).json()
        self.assertEqual(len(data['conversations']),1)
        self.assertEqual(data['conversations'][0]['facts']['city'],'تهران')
        self.assertEqual(other.get(self.url+data['conversations'][0]['id']+'/').json()['messages'][0]['content'],'سلام قبلی')

    def test_old_assistant_redirects_to_unified_chat(self):
        response=self.client.get('/assistant/')
        self.assertRedirects(response,'/ai-chat/')
