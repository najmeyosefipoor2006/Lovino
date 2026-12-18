import json
import uuid
from django.contrib.auth import get_user_model
from django.test import TestCase, Client, override_settings
from django.utils import timezone
from ai_chat.models import Conversation, Message, MessageFeedback
from catalog.models import Service
from memory.models import AssistantMemory
from weddings.models import EconomyPlan, PlanningTask, SavedPackage, WeddingExpense, WeddingGuest


class PrivacyTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='privacy_user',password='test-password-very-long-357')
        self.other = get_user_model().objects.create_user(username='other_privacy',password='test-password-very-long-357')
        self.client.force_login(self.user)
        self.key, self.other_key = f'user:{self.user.pk}',f'user:{self.other.pk}'
        self.conversation = Conversation.objects.create(owner_key=self.key,facts={'city':'تهران'})
        self.user_message = Message.objects.create(conversation=self.conversation,role='user',sequence=1,content='اطلاعات خصوصی من')
        self.message = Message.objects.create(conversation=self.conversation,role='assistant',sequence=2,content='پاسخ')
        MessageFeedback.objects.create(message=self.message,rating='unhelpful',note='یادداشت بازخورد')
        AssistantMemory.objects.create(owner_key=self.key,facts={'city':'تهران'})
        for key in (self.key,self.other_key):
            PlanningTask.objects.create(owner_key=key,title='کار')
            WeddingGuest.objects.create(owner_key=key,name='مهمان')
            WeddingExpense.objects.create(owner_key=key,title='هزینه',amount=1000,paid=100)
            SavedPackage.objects.create(owner_key=key,title='پکیج',snapshot={'budget':1000})
            EconomyPlan.objects.create(owner_key=key,preferences={'budget':1000})
        Service.objects.create(name='خدمت مشترک',city='تهران')

    def post(self,path,data,client=None):
        return (client or self.client).post(path,json.dumps(data),content_type='application/json')

    def test_inventory_and_full_export_are_owner_scoped(self):
        self.assertEqual(self.client.get('/accounts/api/privacy/').json()['counts']['guests'],1)
        response = self.client.get('/accounts/api/privacy/export/')
        data = response.json()
        self.assertEqual(len(data['workspace']['guests']),1)
        self.assertEqual(data['conversations'][0]['messages'][0]['content'],'اطلاعات خصوصی من')
        self.assertEqual(data['conversations'][0]['messages'][1]['feedback']['note'],'یادداشت بازخورد')
        self.assertNotIn('password',data['account'])
        self.assertEqual(response['Cache-Control'],'no-store')

    def test_erase_single_scope_leaves_other_data(self):
        response = self.post('/accounts/api/privacy/erase/',{'scope':'guests','confirmation':'حذف'})
        self.assertEqual(response.status_code,200)
        self.assertFalse(WeddingGuest.objects.filter(owner_key=self.key).exists())
        self.assertTrue(WeddingGuest.objects.filter(owner_key=self.other_key).exists())
        self.assertTrue(Conversation.objects.filter(owner_key=self.key).exists())

    def test_memory_reset_stops_old_context_but_preserves_history(self):
        self.post('/accounts/api/privacy/erase/',{'scope':'memory','confirmation':'حذف'})
        self.conversation.refresh_from_db()
        self.assertEqual(self.conversation.facts,{})
        self.assertEqual(self.conversation.context_start_sequence,2)
        self.assertEqual(self.conversation.messages.count(),2)

    def test_single_memory_field_can_be_erased_without_other_facts(self):
        memory = AssistantMemory.objects.get(owner_key=self.key)
        memory.facts['budget'] = 1000; memory.save()
        response = self.post('/accounts/api/privacy/erase/',{'scope':'memory_field','field':'city','confirmation':'حذف'})
        self.assertEqual(response.status_code,200)
        memory.refresh_from_db()
        self.assertEqual(memory.facts,{'budget':1000})
        self.conversation.refresh_from_db()
        self.assertNotIn('city',self.conversation.facts)
        self.assertEqual(self.conversation.context_start_sequence,2)
        self.assertEqual(self.post('/accounts/api/privacy/erase/',{'scope':'memory_field','field':'owner_key','confirmation':'حذف'}).status_code,400)

    def test_full_erase_keeps_account_and_catalog(self):
        response = self.post('/accounts/api/privacy/erase/',{'scope':'all','confirmation':'حذف'})
        self.assertEqual(response.status_code,200)
        for model in (PlanningTask,WeddingGuest,WeddingExpense,SavedPackage,EconomyPlan,Conversation,AssistantMemory):
            self.assertFalse(model.objects.filter(owner_key=self.key).exists())
        self.assertEqual(MessageFeedback.objects.count(),0)
        self.assertTrue(get_user_model().objects.filter(pk=self.user.pk).exists())
        self.assertEqual(Service.objects.count(),1)
        self.assertTrue(WeddingGuest.objects.filter(owner_key=self.other_key).exists())

    def test_invalid_confirmation_scope_or_active_processing_prevents_erase(self):
        for data in [{'scope':'all','confirmation':'yes'},{'scope':'unknown','confirmation':'حذف'},{'scope':{},'confirmation':'حذف'}]:
            self.assertEqual(self.post('/accounts/api/privacy/erase/',data).status_code,400)
        self.conversation.processing_token = uuid.uuid4(); self.conversation.processing_started_at = timezone.now(); self.conversation.save()
        self.assertEqual(self.post('/accounts/api/privacy/erase/',{'scope':'all','confirmation':'حذف'}).status_code,409)
        self.assertTrue(WeddingGuest.objects.filter(owner_key=self.key).exists())

    @override_settings(WEDDING_ALLOW_ACCOUNT_DELETION=True)
    def test_account_deletion_requires_password_and_own_confirmation(self):
        for data in [{'confirmation':'حذف حساب','password':'wrong'},{'confirmation':'حذف','password':'test-password-very-long-357'}]:
            self.assertIn(self.post('/accounts/api/account/delete/',data).status_code,(400,403))
        self.assertTrue(get_user_model().objects.filter(pk=self.user.pk).exists())
        response = self.post('/accounts/api/account/delete/',{'confirmation':'حذف حساب','password':'test-password-very-long-357','user_id':self.other.pk})
        self.assertEqual(response.status_code,200)
        self.assertFalse(get_user_model().objects.filter(pk=self.user.pk).exists())
        self.assertTrue(get_user_model().objects.filter(pk=self.other.pk).exists())
        self.assertFalse(Conversation.objects.filter(owner_key=self.key).exists())
        self.assertFalse(WeddingGuest.objects.filter(owner_key=self.key).exists())
        self.assertEqual(Service.objects.count(),1)
        self.assertNotIn('_auth_user_id',self.client.session)

    @override_settings(WEDDING_ALLOW_ACCOUNT_DELETION=False)
    def test_shared_account_deletion_can_be_disabled(self):
        response = self.post('/accounts/api/account/delete/',{'confirmation':'حذف حساب','password':'test-password-very-long-357'})
        self.assertEqual(response.status_code,409)
        self.assertTrue(get_user_model().objects.filter(pk=self.user.pk).exists())

    def test_guest_can_clear_own_data_but_cannot_delete_account(self):
        guest = Client(); guest.get('/accounts/privacy/')
        key = 'guest:' + guest.session['chat_guest_key']
        WeddingGuest.objects.create(owner_key=key,name='نام مهمان')
        self.assertEqual(self.post('/accounts/api/account/delete/',{},guest).status_code,401)
        self.assertEqual(self.post('/accounts/api/privacy/erase/',{'scope':'all','confirmation':'حذف'},guest).status_code,200)
        self.assertFalse(WeddingGuest.objects.filter(owner_key=key).exists())
        self.assertTrue(WeddingGuest.objects.filter(owner_key=self.key).exists())

    def test_privacy_mutations_require_csrf(self):
        client = Client(enforce_csrf_checks=True); client.force_login(self.user)
        self.assertEqual(self.post('/accounts/api/privacy/erase/',{'scope':'all','confirmation':'حذف'},client).status_code,403)
        self.assertEqual(self.post('/accounts/api/account/delete/',{'confirmation':'حذف حساب','password':'test-password-very-long-357'},client).status_code,403)

    def test_feedback_owner_check_and_delete(self):
        path = f'/ai-chat/api/messages/{self.message.pk}/'
        self.assertEqual(self.post(path,{'rating':'helpful'}).status_code,200)
        self.assertEqual(MessageFeedback.objects.get().rating,'helpful')
        other = Client(); other.force_login(self.other)
        self.assertEqual(self.post(path,{'rating':'unhelpful'},other).status_code,404)
        self.assertEqual(self.post(path,{'rating':{}}).status_code,400)
        self.assertEqual(self.post(path,{'rating':'clear'}).status_code,200)
        self.assertFalse(MessageFeedback.objects.exists())

    def test_delete_turn_removes_derived_saved_package_and_resets_memory(self):
        saved = SavedPackage.objects.create(owner_key=self.key,title='از پیام',snapshot={},source_message=self.message)
        response = self.client.delete(f'/ai-chat/api/messages/{self.message.pk}/')
        self.assertEqual(response.status_code,200)
        self.assertFalse(Message.objects.filter(conversation=self.conversation).exists())
        self.assertFalse(SavedPackage.objects.filter(pk=saved.pk).exists())
        self.assertEqual(AssistantMemory.objects.get(owner_key=self.key).facts,{})

    def test_conversation_search_is_owner_scoped(self):
        other = Conversation.objects.create(owner_key=self.other_key,title='اطلاعات خصوصی')
        response = self.client.get('/ai-chat/api/conversations/?q=خصوصی').json()
        self.assertEqual([row['id'] for row in response['conversations']],[str(self.conversation.pk)])
