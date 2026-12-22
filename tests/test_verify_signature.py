import binascii
import json
import os
import shutil
import tempfile
import unittest

import rsa

from ksher.ksher_pay_sdk import KsherPay

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

HERE = os.path.dirname(os.path.abspath(__file__))
MERCHANT_INFO_FIELDS = ('mobile', 'mch_id', 'account_type', 'business_mode', 'nonce_str')


def make_predata(data):
    """The text Ksher signs: sorted key=value, other than a string the value is compact JSON."""
    def to_str(value):
        if isinstance(value, str):
            return value
        return json.dumps(value, separators=(',', ':'), ensure_ascii=False)
    return "".join(sorted("%s=%s" % (k, to_str(v)) for k, v in data.items())).encode('utf8')


class VerifySignatureMockKeyTestCase(unittest.TestCase):
    """Checks __verify_ksher_sign with a temporary key pair made for each run: no real key, no network."""

    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp()
        cls.pub, cls.priv = rsa.newkeys(1024)
        cls.pubkey = os.path.join(cls.tmpdir, 'ksher_pubkey.pem')
        with open(cls.pubkey, 'wb') as f:
            f.write(cls.pub.save_pkcs1())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def verify(self, signature, data):
        payment_handle = KsherPay('mch12345', '', self.pubkey)
        return payment_handle._KsherPay__verify_ksher_sign(signature, data)

    def sign(self, data, priv=None):
        return binascii.hexlify(rsa.sign(make_predata(data), priv or self.priv, 'MD5')).decode()

    def flat_data(self):
        return {
            "appid": "mch12345",
            "mch_order_no": "MockOrder001",
            "fee_type": "THB",
            "result": "NOTSURE",
            "total_fee": 100,
            "nonce_str": "abc",
            "openid": ""
        }

    def test_flat_data_valid(self):
        data = self.flat_data()
        self.assertTrue(self.verify(self.sign(data), data))

    def test_changed_value_fails(self):
        data = self.flat_data()
        signature = self.sign(data)
        data['total_fee'] = 1
        self.assertFalse(self.verify(signature, data))

    def test_other_key_fails(self):
        data = self.flat_data()
        _, other_priv = rsa.newkeys(1024)
        self.assertFalse(self.verify(self.sign(data, other_priv), data))

    def test_bad_signature_text_fails(self):
        self.assertFalse(self.verify('not-hex', self.flat_data()))
        self.assertFalse(self.verify('', self.flat_data()))

    def test_nested_list_valid(self):
        data = self.flat_data()
        data['refund_orders'] = [
            {"mch_refund_no": "Refund1_MockOrder001", "mch_refund_fee": 20, "refund_state": "REFUNDSUCCESS"},
            {"mch_refund_no": "Refund2_MockOrder001", "mch_refund_fee": 20, "refund_state": "REFUNDSUCCESS"}
        ]
        self.assertTrue(self.verify(self.sign(data), data))

    def test_merchant_info_valid(self):
        # for merchant_info Ksher signs only mobile, mch_id, account_type, business_mode and nonce_str
        data = {
            "mobile": "0800000000",
            "mch_id": "12345",
            "account_type": "Formal",
            "business_mode": "online",
            "nonce_str": "abc",
            "mch_name": {"en": "Mock shop"},
            "operator_list": [{"name": "mock"}]
        }
        signature = self.sign({k: data[k] for k in MERCHANT_INFO_FIELDS})
        self.assertTrue(self.verify(signature, data))


class VerifySignatureSampleTestCase(unittest.TestCase):
    """Real Ksher responses from the Node.js SDK test (test/verifySignature.test.js), checked with the
    Ksher public key: the text in KSHER_PUBKEY_512 (GitHub Actions secret), else the file path in pubkey (tests/.env)."""

    @classmethod
    def setUpClass(cls):
        if load_dotenv:
            load_dotenv(os.path.join(HERE, '.env'))
        cls.pubkey = os.environ.get("pubkey") or ""
        pubkey_text = (os.environ.get("KSHER_PUBKEY_512") or "").strip()
        if pubkey_text:
            # stops here with an error if the secret is not a "BEGIN RSA PUBLIC KEY" text
            rsa.PublicKey.load_pkcs1(pubkey_text.encode('utf8'))
            # KsherPay needs a file path, so write the key to a temporary file
            tmpdir = tempfile.mkdtemp()
            cls.addClassCleanup(shutil.rmtree, tmpdir, ignore_errors=True)
            cls.pubkey = os.path.join(tmpdir, 'ksher_pubkey.pem')
            with open(cls.pubkey, 'w') as f:
                f.write(pubkey_text + '\n')
        with open(os.path.join(HERE, 'verify_samples.json')) as f:
            cls.samples = json.load(f)

    def setUp(self):
        if not self.pubkey or not os.path.isfile(self.pubkey):
            self.skipTest("Ksher public key not found: set KSHER_PUBKEY_512, or pubkey in tests/.env")

    def verify_sample(self, name):
        sample = self.samples[name]
        payment_handle = KsherPay('mch12345', '', self.pubkey)
        return payment_handle._KsherPay__verify_ksher_sign(sample['sign'], sample['data'])

    def test_gateway_pay(self):
        self.assertTrue(self.verify_sample('gateway_pay'))

    def test_gateway_order_query(self):
        self.assertTrue(self.verify_sample('gateway_order_query'))

    def test_native_pay(self):
        self.assertTrue(self.verify_sample('native_pay'))

    def test_refund_query(self):
        self.assertTrue(self.verify_sample('refund_query'))

    def test_changed_sample_fails(self):
        sample = self.samples['gateway_order_query']
        data = dict(sample['data'], total_fee=1)
        payment_handle = KsherPay('mch12345', '', self.pubkey)
        self.assertFalse(payment_handle._KsherPay__verify_ksher_sign(sample['sign'], data))


if __name__ == "__main__":
    unittest.main()
