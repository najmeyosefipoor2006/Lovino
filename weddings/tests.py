import json
import uuid
from datetime import date
from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from ai_chat.engine import process_message
from ai_chat.models import Conversation, Message
from ai_chat.planner import build_package
from catalog.models import Hall, Service
from memory.models import AssistantMemory
from .models import PlanningTask, SavedPackage, WeddingExpense, WeddingGuest
from .context import planning_context


@override_settings(WEDDING_AI_ENABLED=False, WEDDING_ALLOW_DEMO=True)
class WeddingWorkspaceTests(TestCase):
    def setUp(self):
        self.client.get('/wedding/')
        self.key = 'guest:' + self.client.session['chat_guest_key']
        self.other = Client()
        self.other.get('/wedding/')
        self.facts = {'budget':500_000_000,'guest_count':300,'city':'تهران','wedding_date':'1406/02/20'}
        AssistantMemory.objects.create(owner_key=self.key, facts=self.facts)
        self.conversation = Conversation.objects.create(owner_key=self.key, facts=self.facts)
        self.hall = Hall.objects.create(name='تالار تست', city='تهران', base_price=10_000_000, price_per_guest=300_000, min_capacity=100, max_capacity=500)
        self.photo = Service.objects.create(name='عکاس اول', city='تهران', service_type='photographer', base_price=20_000_000)
        self.photo2 = Service.objects.create(name='عکاس دوم', city='تهران', service_type='photographer', base_price=25_000_000)
        self.message = Message.objects.create(conversation=self.conversation, role='assistant', sequence=1, content='پکیج', payload={'package':build_package(self.facts)})

    def send(self,path,data,method='post',client=None):
        return getattr(client or self.client,method)('/wedding/api/' + path,json.dumps(data),content_type='application/json')

    def save(self):
        response = self.send('packages/',{'message_id':str(self.message.pk)})
        self.assertEqual(response.status_code,201)
        return response.json()['package']

    def test_dashboard_and_guest_identity(self):
        response = self.client.get('/wedding/')
        self.assertContains(response,'هزینه و بیعانه')
        self.assertIn('csrftoken',response.cookies)

    def test_profile_partial_sync_and_persian_numbers(self):
        response = self.send('profile/',{'budget':'۶۰۰٬۰۰۰٬۰۰۰','require_parking':False},'patch')
        self.assertEqual(response.status_code,200)
        facts = response.json()['profile']
        self.assertEqual(facts['budget'],600_000_000)
        self.assertFalse(facts['require_parking'])
        self.assertEqual(facts['city'],'تهران')
        self.conversation.refresh_from_db()
        self.assertEqual(self.conversation.facts['budget'],600_000_000)
        self.assertEqual(self.message.payload['package']['budget'],500_000_000)

    def test_profile_clear_and_invalid_fields(self):
        self.assertEqual(self.send('profile/',{'city':None},'patch').status_code,200)
        self.assertNotIn('city',AssistantMemory.objects.get(owner_key=self.key).facts)
        for data in ({'budget':0},{'guest_count':True},{'owner_key':'user:1'},{'require_parking':'false'},{'wedding_date':'1406/13/01'}):
            self.assertEqual(self.send('profile/',data,'patch').status_code,400)

    def test_profile_date_and_preferences(self):
        response = self.send('profile/',{'wedding_date':'۱۴۰۶/۰۲/۲۰','priorities':['photo'],'excluded_categories':['music'],'notes':'اسمم سارا\nگل فصلی دوست دارم'},'patch')
        self.assertEqual(response.status_code,200,response.content)
        self.assertEqual(response.json()['profile']['wedding_date'],'1406/02/20')
        self.assertEqual(len(response.json()['profile']['notes']),2)
        self.assertEqual(self.send('profile/',{'excluded_categories':['hall']},'patch').status_code,400)

    def test_profile_edit_blocked_during_reply(self):
        self.conversation.processing_token = uuid.uuid4()
        self.conversation.processing_started_at = timezone.now()
        self.conversation.save()
        self.assertEqual(self.send('profile/',{'budget':1000},'patch').status_code,409)
        self.assertEqual(AssistantMemory.objects.get(owner_key=self.key).facts['budget'],500_000_000)

    def test_task_crud_and_owner_isolation(self):
        response = self.send('tasks/',{'title':'قرارداد تالار','status':'todo','due_date':'۱۴۰۶/۰۱/۲۰','assignee':'سارا','category':'hall'})
        self.assertEqual(response.status_code,201,response.content)
        pk = response.json()['record']['id']
        self.assertEqual(self.send(f'tasks/{pk}/',{'status':'done'},'patch').json()['record']['status'],'done')
        self.assertEqual(self.send(f'tasks/{pk}/',{},'delete',self.other).status_code,404)
        self.assertEqual(self.other.get('/wedding/api/state/').json()['tasks'],[])
        self.assertEqual(self.send(f'tasks/{pk}/',{},'delete').status_code,200)
        self.assertFalse(PlanningTask.objects.exists())

    def test_checklist_dates_and_idempotence(self):
        first = self.send('checklist/',{})
        self.assertEqual(first.json()['created'],18)
        task = PlanningTask.objects.get(owner_key=self.key,template_key='confirm')
        self.assertIsNotNone(task.due_date)
        task.status = 'done'; task.save()
        self.assertEqual(self.send('checklist/',{}).json()['created'],0)
        task.refresh_from_db(); self.assertEqual(task.status,'done')

    def test_guest_counts_rsvp_and_validation(self):
        for name,count,rsvp in [('خانواده اول','۳','yes'),('خانواده دوم',2,'pending'),('خانواده سوم',4,'no')]:
            response = self.send('guests/',{'name':name,'party_size':count,'rsvp':rsvp})
            self.assertEqual(response.status_code,201,response.content)
        stats = self.client.get('/wedding/api/state/').json()['stats']
        self.assertEqual((stats['guests_expected'],stats['guests_confirmed'],stats['guests_pending']),(5,3,2))
        self.assertEqual(AssistantMemory.objects.get(owner_key=self.key).facts['guest_count'],300)
        for size in (0,101,True,'۱٫۵'):
            self.assertEqual(self.send('guests/',{'name':'نام','party_size':size,'rsvp':'yes'}).status_code,400)

    def test_expense_totals_and_paid_validation(self):
        response = self.send('expenses/',{'title':'تالار','amount':'۵۲۰۰۰۰۰۰۰','paid':'۱۲۰۰۰۰۰۰۰','category':'hall','due_date':'1400/01/01'})
        self.assertEqual(response.status_code,201,response.content)
        stats = self.client.get('/wedding/api/state/').json()['stats']
        self.assertEqual(stats['unpaid'],400_000_000)
        self.assertEqual(stats['budget_remaining'],-20_000_000)
        self.assertEqual(stats['payments_overdue'],400_000_000)
        pk = response.json()['record']['id']
        self.assertEqual(self.send(f'expenses/{pk}/',{'paid':530_000_000},'patch').status_code,400)
        self.assertEqual(WeddingExpense.objects.get(pk=pk).paid,120_000_000)
        self.assertEqual(self.send('expenses/',{'title':'خطا','amount':-1,'paid':0}).status_code,400)

    def test_save_snapshot_idempotently_and_preserve_deleted_chat(self):
        saved = self.save()
        response = self.send('packages/',{'message_id':str(self.message.pk)})
        self.assertEqual(response.status_code,200)
        self.assertFalse(response.json()['created'])
        self.conversation.delete()
        row = SavedPackage.objects.get(pk=saved['id'])
        self.assertIsNone(row.source_message)
        self.assertEqual(row.snapshot['budget'],500_000_000)

    def test_package_ownership_and_invalid_requests(self):
        saved = self.save()
        self.assertEqual(self.send('packages/',{'message_id':str(self.message.pk)},client=self.other).status_code,404)
        self.assertEqual(self.send(f"packages/{saved['id']}/",{},'delete',self.other).status_code,404)
        self.assertEqual(self.send('packages/',{'message_id':{}}).status_code,400)
        self.assertEqual(self.send(f"packages/{saved['id']}/",{'action':'refresh','replace_category':{} }).status_code,400)

    def test_price_refresh_creates_new_snapshot(self):
        saved = self.save()
        self.hall.base_price += 2_000_000; self.hall.save()
        response = self.send(f"packages/{saved['id']}/",{'action':'refresh'})
        self.assertEqual(response.status_code,201)
        new = response.json()['package']
        self.assertEqual(new['parent_id'],saved['id'])
        self.assertEqual(new['version'],2)
        self.assertEqual(new['snapshot']['total_selected'] - saved['snapshot']['total_selected'],2_000_000)
        self.assertEqual(SavedPackage.objects.get(pk=saved['id']).snapshot,saved['snapshot'])

    def test_replace_one_category_pins_others(self):
        saved = self.save()
        old = next(row['service']['id'] for row in saved['snapshot']['rows'] if row['key']=='photo')
        response = self.send(f"packages/{saved['id']}/",{'action':'refresh','replace_category':'photo'})
        new = response.json()['package']['snapshot']
        selected = next(row['service']['id'] for row in new['rows'] if row['key']=='photo')
        self.assertNotEqual(old,selected)
        self.assertEqual(new['rows'][0]['service']['id'],self.hall.pk)

    def test_current_profile_refresh(self):
        saved = self.save()
        self.send('profile/',{'guest_count':350},'patch')
        response = self.send(f"packages/{saved['id']}/",{'action':'refresh','use_current_profile':True})
        self.assertEqual(response.json()['package']['snapshot']['guest_count'],350)
        self.assertEqual(SavedPackage.objects.get(pk=saved['id']).snapshot['guest_count'],300)

    def test_one_preferred_and_estimate_expenses_idempotently(self):
        saved = self.save()
        path = f"packages/{saved['id']}/"
        self.send(path,{'preferred':True},'patch')
        new = self.send(path,{'action':'refresh'}).json()['package']
        self.send(f"packages/{new['id']}/",{'preferred':True},'patch')
        self.assertEqual(SavedPackage.objects.filter(owner_key=self.key,preferred=True).count(),1)
        self.assertEqual(self.send(path,{'action':'expenses'}).json()['created'],2)
        expense = WeddingExpense.objects.first(); expense.paid = 1000; expense.save()
        self.assertEqual(self.send(path,{'action':'expenses'}).json()['created'],0)
        expense.refresh_from_db(); self.assertEqual(expense.paid,1000)
        self.send(path,{},'delete'); self.assertEqual(WeddingExpense.objects.count(),2)

    def test_exports_and_invalid_json(self):
        saved = self.save()
        response = self.client.get(f"/wedding/api/packages/{saved['id']}/export/")
        self.assertContains(response,'تالار تست')
        self.assertEqual(self.other.get(f"/wedding/api/packages/{saved['id']}/export/").status_code,404)
        self.assertEqual(self.client.get('/wedding/api/export/').json()['profile']['city'],'تهران')
        for path,method in [('profile/','patch'),('tasks/','post'),('packages/','post')]:
            self.assertEqual(getattr(self.client,method)('/wedding/api/' + path,'[]',content_type='application/json').status_code,400)

    def test_csrf_required(self):
        csrf = Client(enforce_csrf_checks=True)
        csrf.get('/wedding/')
        self.assertEqual(csrf.post('/wedding/api/checklist/','{}',content_type='application/json').status_code,403)
        token = csrf.cookies['csrftoken'].value
        self.assertEqual(csrf.post('/wedding/api/checklist/','{}',content_type='application/json',HTTP_X_CSRFTOKEN=token).status_code,200)

    def test_guest_data_adopted_on_login_with_template_conflict(self):
        user = get_user_model().objects.create_user('workspace_owner',password='very-good-pass-123')
        from core.app import User, hash_password
        User.objects.create(username='workspace_owner', phone='09123456789', password=hash_password('very-good-pass-123'), auth_user=user)
        PlanningTask.objects.create(owner_key=f'user:{user.pk}',title='موجود',template_key='budget')
        PlanningTask.objects.create(owner_key=self.key,title='مهمان',template_key='budget')
        WeddingGuest.objects.create(owner_key=self.key,name='مهمان اول')
        self.save()
        response = self.client.post('/auth/login/',{'username':'workspace_owner','password':'very-good-pass-123'})
        self.assertEqual(response.status_code,302)
        self.assertEqual(PlanningTask.objects.filter(owner_key=f'user:{user.pk}').count(),2)
        self.assertEqual(WeddingGuest.objects.get().owner_key,f'user:{user.pk}')
        self.assertEqual(SavedPackage.objects.get().owner_key,f'user:{user.pk}')

    def test_consultant_reads_actual_workspace_numbers(self):
        WeddingExpense.objects.create(owner_key=self.key,title='تالار',amount=1000,paid=300)
        reply = process_message('چقدر بیعانه دادم؟',{},planning=planning_context(self.key))
        self.assertEqual(reply.payload['mode'],'planner')
        self.assertIn('300 تومان',reply.content)
        other = planning_context('guest:unrelated')
        self.assertEqual(other['paid'],0)
