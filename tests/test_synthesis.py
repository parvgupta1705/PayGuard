import json,unittest
from unittest.mock import patch
from ledgerguard.synthesis import synthesize,SynthesisError

class TestSynthesis(unittest.TestCase):
    def test_reference_validation_and_fallback(self):
        packet={'summary':'One case','findings':[{'text':'Mismatch','source':'AP-02'}],'recommendations':[]}
        def reply(ref):return {'choices':[{'message':{'content':json.dumps({'points':[{'text':'Verify amount','sources':[ref]}]})}}]}
        with patch.dict('os.environ',{'LEDGER_LLM_ENDPOINT':'https://example.invalid/chat','LEDGER_LLM_MODEL':'mock'}):
            self.assertEqual(synthesize(packet,lambda body:reply('AP-02'))['points'][0]['sources'],['AP-02'])
            with self.assertRaises(SynthesisError):synthesize(packet,lambda body:reply('INVENTED'))
            with self.assertRaises(SynthesisError):synthesize(packet,lambda body:None)
