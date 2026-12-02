import binascii
import os
import shutil
import tempfile
import unittest
from unittest import mock

import rsa

from ksher.ksher_pay_sdk import KsherPay


class GatewayPayOfflineTestCase(unittest.TestCase):
    """Runs without real keys or network: a temporary key pair is created for each run
    and the Ksher API is replaced by a fake response, so it can run in GitHub Actions."""

    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp()
        pub, priv = rsa.newkeys(1024)
        cls.pub = pub
        cls.privatekey = os.path.join(cls.tmpdir, 'mch_privkey.pem')
        cls.pubkey = os.path.join(cls.tmpdir, 'ksher_pubkey.pem')
        with open(cls.privatekey, 'wb') as f:
            f.write(priv.save_pkcs1())
        with open(cls.pubkey, 'wb') as f:
            f.write(pub.save_pkcs1())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def fake_response(self, body):
        resp = mock.Mock()
        resp.status_code = 200
        resp.text = str(body)
        resp.json.return_value = body
        return resp

    def test_gateway_pay_request_and_response(self):
        payment_handle = KsherPay('mch12345', self.privatekey, self.pubkey)
        data = {
            "mch_order_no": "OfflineTest001",
            "total_fee": "100",
            "fee_type": "THB",
            "mch_code": "",
            "refer_url": "http://www.example.com",
            "mch_redirect_url": "http://www.example.com/success",
            "mch_redirect_url_fail": "http://www.example.com/fail",
            "mch_notify_url": "http://www.example.com/notify",
            "product_name": "",
            "channel_list": "promptpay,card"
        }
        body = {
            "code": 0,
            "msg": "SUCCESS",
            "sign": "",
            "data": {"pay_content": "https://gateway.ksher.com/mindex?order_uuid=test"}
        }
        with mock.patch('ksher.ksher_pay_sdk.requests.post', return_value=self.fake_response(body)) as post:
            resp = payment_handle.gateway_pay(dict(data))

        self.assertEqual(resp['code'], 0)
        self.assertIn('gateway.ksher.com', resp['data']['pay_content'])

        url, sent = post.call_args[0][0], dict(post.call_args[0][1])
        self.assertEqual(url, 'https://gateway.ksher.com/api/gateway_pay')
        self.assertEqual(sent['appid'], 'mch12345')
        self.assertEqual(sent['mch_order_no'], 'OfflineTest001')
        self.assertTrue(sent['nonce_str'])
        self.assertTrue(sent['time_stamp'])

        # the sign must be made with the merchant private key over the sorted parameters
        sign = sent.pop('sign')
        predata = "".join(sorted("%s=%s" % (k, v) for k, v in sent.items())).encode('utf8')
        self.assertEqual(rsa.verify(predata, binascii.unhexlify(sign), self.pub), 'MD5')

    def test_gateway_pay_http_error(self):
        payment_handle = KsherPay('mch12345', self.privatekey, self.pubkey)
        resp = mock.Mock()
        resp.status_code = 502
        resp.text = 'Bad Gateway'
        with mock.patch('ksher.ksher_pay_sdk.requests.post', return_value=resp):
            result = payment_handle.gateway_pay({"mch_order_no": "OfflineTest002", "total_fee": "100", "fee_type": "THB"})
        self.assertEqual(result, 'Bad Gateway')

    def check_sign(self, sent):
        sent = dict(sent)
        sign = sent.pop('sign')
        predata = "".join(sorted("%s=%s" % (k, v) for k, v in sent.items())).encode('utf8')
        self.assertEqual(rsa.verify(predata, binascii.unhexlify(sign), self.pub), 'MD5')

    def test_gateway_order_query_pending(self):
        payment_handle = KsherPay('mch12345', self.privatekey, self.pubkey)
        body = {
            "code": 0,
            "msg": "SUCCESS",
            "sign": "",
            "data": {"mch_order_no": "OfflineTest003", "result": "NOTSURE", "total_fee": 100}
        }
        with mock.patch('ksher.ksher_pay_sdk.requests.get', return_value=self.fake_response(body)) as get:
            resp = payment_handle.gateway_order_query({"mch_order_no": "OfflineTest003"})

        self.assertEqual(resp['code'], 0)
        self.assertNotEqual(resp['data']['result'], 'SUCCESS')

        url, sent = get.call_args[0][0], get.call_args[1]['params']
        self.assertEqual(url, 'https://gateway.ksher.com/api/gateway_order_query')
        self.assertEqual(sent['appid'], 'mch12345')
        self.assertEqual(sent['mch_order_no'], 'OfflineTest003')
        self.check_sign(sent)

    def test_order_refund_request(self):
        payment_handle = KsherPay('mch12345', self.privatekey, self.pubkey)
        body = {
            "code": 0,
            "msg": "SUCCESS",
            "sign": "",
            "data": {"mch_refund_no": "Refund_OfflineTest004", "result": "SUCCESS"}
        }
        params = {
            "mch_order_no": "OfflineTest004",
            "mch_refund_no": "Refund_OfflineTest004",
            "total_fee": "100",
            "fee_type": "THB",
            "refund_fee": "100"
        }
        with mock.patch('ksher.ksher_pay_sdk.requests.get', return_value=self.fake_response(body)) as get:
            resp = payment_handle.order_refund(dict(params))

        self.assertEqual(resp['code'], 0)

        url, sent = get.call_args[0][0], get.call_args[1]['params']
        self.assertEqual(url, 'https://api.mch.ksher.net/KsherPay/order_refund')
        self.assertEqual(sent['appid'], 'mch12345')
        for k, v in params.items():
            self.assertEqual(sent[k], v)
        self.check_sign(sent)


if __name__ == "__main__":
    unittest.main()
