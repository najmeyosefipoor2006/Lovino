import json
from unittest.mock import MagicMock, patch
from django.test import SimpleTestCase, override_settings
from ai_chat.model_client import ask_model, NoRedirect
from ai_chat.ollama_client import OllamaUnavailableError
from ai_chat.prompts import RESPONSE_SCHEMA


@override_settings(WEDDING_AI_PROVIDER='compatible',WEDDING_AI_ENABLED=True,WEDDING_AI_API_URL='https://example.invalid/v1/chat/completions',WEDDING_AI_API_KEY='test-secret',WEDDING_AI_API_MODEL='configured-model')
class RemoteModelTests(SimpleTestCase):
    def mock_provider(self,content):
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value.read.return_value = json.dumps(content).encode()
        return opener

    def test_structured_request_credentials_and_storage(self):
        opener = self.mock_provider({'choices':[{'finish_reason':'stop','message':{'content':'{"intent":"advice","facts":[],"reply":"پاسخ"}'}}]})
        with patch('ai_chat.model_client.urllib.request.build_opener',return_value=opener):
            reply = ask_model([{'role':'user','content':'سوال'}],RESPONSE_SCHEMA)
        request = opener.open.call_args.args[0]
        data = json.loads(request.data)
        self.assertEqual(request.get_header('Authorization'),'Bearer test-secret')
        self.assertNotIn('test-secret',request.data.decode())
        self.assertFalse(data['store'])
        self.assertEqual(data['response_format']['type'],'json_object')
        self.assertEqual(json.loads(reply)['reply'],'پاسخ')

    @override_settings(WEDDING_AI_STRICT_SCHEMA=True)
    def test_strict_schema_optional(self):
        opener = self.mock_provider({'choices':[{'finish_reason':'stop','message':{'content':'{}'}}]})
        with patch('ai_chat.model_client.urllib.request.build_opener',return_value=opener):
            ask_model([],RESPONSE_SCHEMA)
        data = json.loads(opener.open.call_args.args[0].data)
        self.assertTrue(data['response_format']['json_schema']['strict'])
        self.assertEqual(data['response_format']['json_schema']['schema'],RESPONSE_SCHEMA)

    def test_invalid_or_truncated_output(self):
        for body in ({'choices':[]},{'choices':[{'finish_reason':'length','message':{'content':'partial'}}]},{'choices':[{'message':{'content':None,'refusal':'no'}}]}):
            opener = self.mock_provider(body)
            with patch('ai_chat.model_client.urllib.request.build_opener',return_value=opener), self.assertRaises(OllamaUnavailableError):
                ask_model([])

    def test_insecure_or_credential_url_rejected(self):
        for url in ['http://external.example/chat','file:///secret','https://user:password@example.com/chat','https://example.com/chat#fragment']:
            with override_settings(WEDDING_AI_API_URL=url), self.assertRaises(OllamaUnavailableError):
                ask_model([])

    @override_settings(WEDDING_AI_API_KEY='')
    def test_missing_key_rejected(self):
        with self.assertRaises(OllamaUnavailableError):
            ask_model([])

    def test_redirect_not_followed_with_credentials(self):
        self.assertIsNone(NoRedirect().redirect_request(None,None,302,'redirect',{},'https://other.example/'))

    @override_settings(WEDDING_AI_PROVIDER='ollama')
    def test_local_provider_remains_default_path(self):
        with patch('ai_chat.model_client.ask_ollama',return_value='local') as local:
            self.assertEqual(ask_model([{'role':'user','content':'test'}],RESPONSE_SCHEMA),'local')
            local.assert_called_once()
