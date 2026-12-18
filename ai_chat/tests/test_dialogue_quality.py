import json
from unittest.mock import patch
from django.test import TestCase, override_settings
from ai_chat.engine import process_message
from ai_chat.knowledge import find_guidance


def interviewed(facts):
    return {**facts, 'package_brief': {key: True for key in ('brief_services','brief_features','brief_priorities','brief_lower')}}


@override_settings(WEDDING_AI_ENABLED=False)
class DialogueQualityTests(TestCase):
    facts = {'budget':500_000_000,'guest_count':300,'city':'تهران'}

    def test_thanks_do_not_ask_for_budget(self):
        for text in ['مرسی','ممنونم','دمت گرم']:
            reply = process_message(text,{})
            self.assertNotIn('بودجه',reply.content)
            self.assertNotIn('package',reply.payload)

    def test_delete_intent_never_claims_deletion(self):
        reply = process_message('همه اطلاعاتم رو پاک کن',self.facts)
        self.assertEqual(reply.payload['mode'],'privacy')
        self.assertIn('چیزی حذف نشده',reply.content)
        self.assertEqual(reply.facts,self.facts)

    def test_economy_advice_without_profile_is_useful(self):
        reply = process_message('عروسی اقتصادی یعنی چی؟',{})
        self.assertEqual(reply.payload['mode'],'economy')
        self.assertNotIn('package',reply.payload)
        self.assertIn('اولویت',reply.content)
        self.assertIn('اقتصادی',reply.content)

    def test_economic_package_request_sets_economy_mode(self):
        reply = process_message('یک پکیج اقتصادی برام بچین',self.facts)
        self.assertEqual(reply.facts['selection_mode'],'economy')
        self.assertEqual(reply.pending_field,'brief_services')

    def test_vendor_questions_are_grounded_in_catalog(self):
        for text in ['بهترین عکاس کیه؟','یه آتلیه خوب سراغ داری؟','عکاس خوب می‌خوام']:
            reply = process_message(text,self.facts)
            self.assertNotIn('package',reply.payload)
            self.assertEqual(reply.payload['mode'],'catalog_lookup')
            self.assertIn('type=photographer',reply.payload['catalog_link'])

    def test_advice_not_forced_into_procurement(self):
        for text in ['برای عکاسی چه سوالی بپرسم؟','برای استرس چند پیشنهاد بده','عروسی اقتصادی چطور برگزار کنم؟']:
            reply = process_message(text,{})
            self.assertNotIn('package',reply.payload)
            self.assertEqual(reply.facts,{})

    def test_relative_guest_scenario_preserves_original(self):
        reply = process_message('اگه ۲۰ نفر کمتر دعوت کنم چی؟',interviewed(self.facts))
        self.assertEqual(reply.payload['package']['guest_count'],280)
        self.assertEqual(reply.facts['guest_count'],300)
        self.assertTrue(reply.payload['package']['scenario'])
        reply = process_message('اگه ۴۰۰ نفر کمتر دعوت کنم؟',interviewed(self.facts))
        self.assertNotIn('package',reply.payload)
        self.assertEqual(reply.facts['guest_count'],300)

    def test_explicit_relative_guest_change_uses_current_count(self):
        reply = process_message('۲۰ نفر کمتر دعوت کن و پکیج رو بچین',interviewed(self.facts))
        self.assertEqual(reply.facts['guest_count'],280)
        self.assertFalse(reply.payload['package'].get('scenario',False))

    def test_invalid_combined_input_keeps_all_old_facts(self):
        reply = process_message('بودجه من ۰ تومانه و ۲۰۰ مهمان دارم',self.facts)
        self.assertEqual(reply.facts,self.facts)

    def test_short_topic_words_do_not_match_inside_other_words(self):
        self.assertIsNone(find_guidance('موضوع مهمی دارم'))
        self.assertNotIn('آرایش',find_guidance('مهمون‌ها رو چطور دعوت کنم؟'))

    def test_model_repetition_and_fake_actions_use_fallback(self):
        replies = ['کارها رو مرحله به مرحله انجام بده.\n' * 6,'رزرو تالار برای شما انجام شد.','قیمت پانصد میلیون تومان می‌شود.','زمان مسئول بذaranده را انتخاب کنید.','با پزشک تالار مراسم تماس بگیرید.']
        for text in replies:
            with patch('ai_chat.engine.ask_ollama',return_value=json.dumps({'intent':'advice','facts':[],'reply':text})):
                reply = process_message('درباره زمان‌بندی روز عروسی توضیح بده',{})
                self.assertEqual(reply.payload['mode'],'local')

    def test_model_cannot_override_explicit_extracted_fact(self):
        # An advice question containing personal budget may also include another
        # unrelated amount; model evidence must not replace the deterministic value.
        output = {'intent':'advice','facts':[{'key':'city','value':'تهران','evidence':'تهران یا کرج'}],'reply':'برای مسیر رفت‌وآمد برنامه داشته باش.'}
        with patch('ai_chat.engine.ask_ollama',return_value=json.dumps(output)):
            reply = process_message('تهران یا کرج رو چطور مقایسه کنم؟',{})
        self.assertEqual(reply.facts,{})

    @override_settings(WEDDING_AI_ENABLED=True, WEDDING_AI_GUIDED_ANSWERS=True)
    def test_clear_photo_question_gets_practical_reviewed_answer(self):
        with patch('ai_chat.engine.ask_ollama') as model:
            reply = process_message('برای انتخاب عکاس عروسی چه سوال‌هایی بپرسم؟',self.facts)
        model.assert_not_called()
        self.assertEqual(reply.payload['mode'],'guide')
        for word in ('نور','تحویل','قرارداد'):
            self.assertIn(word,reply.content)

    @override_settings(WEDDING_AI_ENABLED=True, WEDDING_AI_GUIDED_ANSWERS=True)
    def test_family_conflict_is_handled_empathetically(self):
        reply = process_message('خانواده‌ام مراسم بزرگ می‌خوان ولی من پولش رو ندارم',self.facts)
        self.assertEqual(reply.payload['mode'],'guide')
        self.assertIn('همسرت',reply.content)
        self.assertNotIn('package',reply.payload)

    @override_settings(WEDDING_AI_ENABLED=True, WEDDING_AI_GUIDED_ANSWERS=False)
    def test_clear_question_evasive_model_reply_is_rejected(self):
        output = {'intent':'advice','facts':[],'reply':'لطفاً توضیح بفرمایید آیا می‌خواهید عکاسی را انجام دهم؟'}
        with patch('ai_chat.engine.ask_ollama',return_value=json.dumps(output)):
            reply = process_message('برای انتخاب عکاس چه سوالی بپرسم؟',{})
        self.assertEqual(reply.payload['mode'],'local')
