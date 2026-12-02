import datetime
import logging
import json
import os
import sys
import threading
import time
import unittest
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse

from ksher.ksher_pay_sdk import KsherPay

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

logging.root.setLevel('INFO')


class CallbackHandler(BaseHTTPRequestHandler):
    """Local page for the redirect and notify urls, reached through ngrok."""
    hits = []

    def do_GET(self):
        path = urlparse(self.path).path
        CallbackHandler.hits.append(path)
        page = "<h2>Ksher test: {}</h2><p>You can go back to the test now.</p>".format(path.strip('/'))
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(page.encode('utf8'))

    def do_POST(self):
        path = urlparse(self.path).path
        self.rfile.read(int(self.headers.get('Content-Length') or 0))
        CallbackHandler.hits.append(path)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"result": "SUCCESS", "msg": "OK"}).encode('utf8'))

    def log_message(self, format, *args):
        logging.info("callback %s", format % args)


class RedirectOrderCreateTestCase(unittest.TestCase):

    def setUp(self):
        """Read the test settings from .env. Keys stay on your machine, never in this repo."""
        if load_dotenv:
            # the test settings live in tests/.env, not in the project root
            load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env'))
        self.appid = os.environ.get("appid")
        self.privatekey = os.environ.get("privatekey")  # path of your private key file
        # optional: path of the Ksher public key file (please contact Ksher to get it).
        # Without it the tests still run, the response sign is just not checked.
        self.pubkey = os.environ.get("pubkey") or ""
        if not self.appid or not self.privatekey:
            self.skipTest("set appid and privatekey in tests/.env (see tests/.env.example)")
        for path in (self.privatekey, self.pubkey):
            if path and not os.path.isfile(path):
                self.skipTest("key file not found: {}".format(path))
        # optional: your ngrok https url (forwarding to NGROK_PORT), so the pay page can redirect back to the test
        self.ngrok_url = (os.environ.get("NGROK_URL") or "").rstrip('/')
        self.ngrok_port = int(os.environ.get("NGROK_PORT") or 8000)
        self.base_url = self.ngrok_url or "http://127.0.0.1:{}".format(self.ngrok_port)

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
            "refer_url": self.base_url,
            "mch_redirect_url": self.base_url + "/success",
            "mch_redirect_url_fail": self.base_url + "/fail",
            "mch_notify_url": self.base_url + "/notify",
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
            "mch_redirect_url": self.base_url + "/success",
            "mch_redirect_url_fail": self.base_url + "/fail"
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
            "refer_url": self.base_url,
            "mch_redirect_url": self.base_url + "/success",
            "mch_redirect_url_fail": self.base_url + "/fail",
            "mch_notify_url": self.base_url + "/notify",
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
        # without NGROK_URL it waits for Enter, so it needs a terminal
        if os.environ.get("MANUAL_PAY_TEST") != "1" or not (self.ngrok_url or sys.stdin.isatty()):
            self.skipTest("manual test: set MANUAL_PAY_TEST=1 and run it in a terminal (or set NGROK_URL)")
        logging.info("============ START test case: test_pay_success ============")
        # needs a person to pay the order in the browser, then refunds it
        payment_handle = KsherPay(self.appid, self.privatekey, self.pubkey)
        payment_amount = "100"
        server = None
        if self.ngrok_url:
            # start the local page before creating the order, so the redirect and notify can reach it
            CallbackHandler.hits = []
            server = HTTPServer(("127.0.0.1", self.ngrok_port), CallbackHandler)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        mch_order_no, pay_url = self.create_order(payment_handle, total_fee=payment_amount)

        # write to the real terminal, so the prompt is shown even when unittest buffers the output (-b)
        sys.__stdout__.write("\nPay link: {}\n".format(pay_url))
        if server:
            sys.__stdout__.write("Please pay by the above link. The test goes on when the pay page redirects back (max 10 minutes)...\n")
        else:
            sys.__stdout__.write("Please pay by the above link. AFTER the payment is made, press Enter to continue...")
        sys.__stdout__.flush()
        webbrowser.open(pay_url)
        if server:
            deadline = time.time() + 600
            while time.time() < deadline and not {"/success", "/fail"} & set(CallbackHandler.hits):
                time.sleep(1)
            logging.info("callbacks received: %s", CallbackHandler.hits)
            self.assertIn("/success", CallbackHandler.hits, "pay page did not redirect back to /success")
        else:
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
