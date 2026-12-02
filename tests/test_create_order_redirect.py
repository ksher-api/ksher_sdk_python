import datetime
import logging
import os
import sys
import time
import unittest
import webbrowser

from ksher.ksher_pay_sdk import KsherPay

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

logging.root.setLevel('INFO')


class RedirectOrderCreateTestCase(unittest.TestCase):

    def setUp(self):
        """Read the test settings from .env. Keys stay on your machine, never in this repo."""
        if load_dotenv:
            load_dotenv()
        self.appid = os.environ.get("appid")
        self.privatekey = os.environ.get("privatekey")  # path of your private key file
        # optional: path of the Ksher public key file (please contact Ksher to get it).
        # Without it the tests still run, the response sign is just not checked.
        self.pubkey = os.environ.get("pubkey") or ""
        if not self.appid or not self.privatekey:
            self.skipTest("set appid and privatekey in .env (see .env.example)")
        for path in (self.privatekey, self.pubkey):
            if path and not os.path.isfile(path):
                self.skipTest("key file not found: {}".format(path))

    def tearDown(self):
        """Executed after each test"""
        pass

    def generate_order_id(self, orderName='OrderAt'):
        curTime = datetime.datetime.now()
        timeStr = curTime.strftime('%Y%m%dT%H%M%S')
        orderName = '{}{}'.format(orderName, timeStr)
        return orderName

    def test_success_create(self):
        logging.info("============ START test case: test_success_create ============")
        payment_handle = KsherPay(self.appid, self.privatekey, self.pubkey)
        data = {
            "total_fee": "100",
            "fee_type": "THB",
            "mch_code": "",
            "refer_url": "http://www.example.com",
            "mch_redirect_url": "http://www.example.com/success",
            "mch_redirect_url_fail": "http://www.example.com/fail",
            "mch_notify_url": "http://www.example.com/notify",
            "product_name": "",
            "channel_list": "promptpay,linepay,airpay,truemoney,atome,card,ktc_instal,kbank_instal,kcc_instal,kfc_instal,scb_easy,bbl_deeplink,baybank_deeplink,kplus,alipay,wechat"
        }
        # make sure time will be different for at least 1 second
        time.sleep(1)
        data['mch_order_no'] = self.generate_order_id()
        resp = payment_handle.gateway_pay(data)
        self.assertEqual(resp['code'], 0)
        self.assertEqual(resp['msg'], 'SUCCESS')
        self.assertIn('gateway.ksher.com', resp['data']['pay_content'])
        logging.info("successfully created order %s", data['mch_order_no'])
        logging.info("============ END test case: test_success_create ============")

    def test_fail_create(self):
        logging.info("============ START test case: test_fail_create ============")
        payment_handle = KsherPay(self.appid, self.privatekey, self.pubkey)
        # missing required parameters
        data = {
            "mch_redirect_url": "http://www.example.com/success",
            "mch_redirect_url_fail": "http://www.example.com/fail"
        }
        time.sleep(1)
        data['mch_order_no'] = self.generate_order_id()
        resp = payment_handle.gateway_pay(data)
        self.assertEqual(resp['code'], -1000)
        logging.info("============ END test case: test_fail_create ============")


    def create_order(self, payment_handle, total_fee="100"):
        data = {
            "total_fee": total_fee,
            "fee_type": "THB",
            "mch_code": "",
            "refer_url": "http://www.example.com",
            "mch_redirect_url": "http://www.example.com/success",
            "mch_redirect_url_fail": "http://www.example.com/fail",
            "mch_notify_url": "http://www.example.com/notify",
            "product_name": "",
            "channel_list": "promptpay,linepay,airpay,truemoney,atome,card,ktc_instal,kbank_instal,kcc_instal,kfc_instal,scb_easy,bbl_deeplink,baybank_deeplink,kplus,alipay,wechat"
        }
        # make sure time will be different for at least 1 second
        time.sleep(1)
        data['mch_order_no'] = self.generate_order_id()
        resp = payment_handle.gateway_pay(data)
        self.assertEqual(resp['code'], 0)
        self.assertIn('gateway.ksher.com', resp['data']['pay_content'])
        logging.info("successfully created order %s", data['mch_order_no'])
        return data['mch_order_no'], resp['data']['pay_content']

    def test_create_query_pending(self):
        logging.info("============ START test case: test_create_query_pending ============")
        # create an order and not pay, the query result must not be SUCCESS
        payment_handle = KsherPay(self.appid, self.privatekey, self.pubkey)
        mch_order_no, _ = self.create_order(payment_handle)

        resp = payment_handle.gateway_order_query({"mch_order_no": mch_order_no})
        self.assertEqual(resp['code'], 0)
        logging.info("query result of unpaid order: %s", resp['data'].get('result'))
        self.assertNotEqual(resp['data'].get('result'), 'SUCCESS')
        logging.info("============ END test case: test_create_query_pending ============")

    def test_pay_success(self):
        # checked here, not as a decorator, so MANUAL_PAY_TEST in .env (loaded in setUp) is seen
        if os.environ.get("MANUAL_PAY_TEST") != "1" or not sys.stdin.isatty():
            self.skipTest("manual test: set MANUAL_PAY_TEST=1 and run it in a terminal")
        logging.info("============ START test case: test_pay_success ============")
        # needs a person to pay the order in the browser, then refunds it
        payment_handle = KsherPay(self.appid, self.privatekey, self.pubkey)
        payment_amount = "100"
        mch_order_no, pay_url = self.create_order(payment_handle, total_fee=payment_amount)

        # write to the real terminal, so the prompt is shown even when unittest buffers the output (-b)
        sys.__stdout__.write("\nPay link: {}\n".format(pay_url))
        sys.__stdout__.write("Please pay by the above link. AFTER the payment is made, press Enter to continue...")
        sys.__stdout__.flush()
        webbrowser.open(pay_url)
        input()

        resp = payment_handle.gateway_order_query({"mch_order_no": mch_order_no})
        self.assertEqual(resp['code'], 0)
        self.assertEqual(resp['data'].get('result'), 'SUCCESS')
        pay_mch_order_no = resp['data'].get('pay_mch_order_no')
        self.assertTrue(pay_mch_order_no)

        logging.info('the order is successfully paid. now testing refund ......')
        resp = payment_handle.order_refund({
            "mch_order_no": pay_mch_order_no,
            "mch_refund_no": "Refund_" + mch_order_no,
            "total_fee": payment_amount,
            "fee_type": "THB",
            "refund_fee": payment_amount
        })
        self.assertEqual(resp['code'], 0)
        logging.info("refund result: %s", resp['data'].get('result'))
        self.assertNotEqual(resp['data'].get('result'), 'FAIL')
        logging.info("============ END test case: test_pay_success ============")


# Make the tests conveniently executable
if __name__ == "__main__":
    unittest.main()
