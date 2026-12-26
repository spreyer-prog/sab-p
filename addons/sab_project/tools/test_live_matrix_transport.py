import copy
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from check_live_matrix_transport import isolated_target, loopback_proxy, wait_for_login


class TestTransport(unittest.TestCase):
    def setUp(self):
        self.container = {'Name': '/test-odoo', 'Id': 'c1', 'State': {'Running': True},
                          'NetworkSettings': {'Ports': {'8069/tcp': None}, 'Networks': {
                              'test-ci': {'NetworkID': 'n1', 'IPAddress': '172.20.0.5'}}}}
        self.network = {'Name': 'test-ci', 'Id': 'n1', 'Driver': 'bridge', 'Internal': True,
                        'Containers': {'c1': {'Name': 'test-odoo', 'IPv4Address': '172.20.0.5/16'}}}

    def target(self, container=None, network=None):
        return isolated_target(container or self.container, network or self.network, 'test-odoo', 'test-ci')

    def test_isolated_target(self):
        self.assertEqual(self.target(), ('172.20.0.5', 8069))

    def test_network_rejects_noninternal(self):
        self.network['Internal'] = False
        with self.assertRaises(RuntimeError):
            self.target()

    def test_network_rejects_second_interface(self):
        self.container['NetworkSettings']['Networks']['external'] = {}
        with self.assertRaises(RuntimeError):
            self.target()

    def test_rejects_published_port(self):
        self.container['NetworkSettings']['Ports']['8069/tcp'] = [{'HostIp': '0.0.0.0'}]
        with self.assertRaises(RuntimeError):
            self.target()

    def test_rejects_wrong_membership(self):
        self.network['Containers']['c1']['IPv4Address'] = '172.20.0.6/16'
        with self.assertRaises(RuntimeError):
            self.target()

    def test_rejects_public_or_loopback_target(self):
        for ip in ('8.8.8.8', '127.0.0.1'):
            with self.subTest(ip=ip):
                c, n = copy.deepcopy(self.container), copy.deepcopy(self.network)
                c['NetworkSettings']['Networks']['test-ci']['IPAddress'] = ip
                n['Containers']['c1']['IPv4Address'] = ip + '/24'
                with self.assertRaises(RuntimeError):
                    self.target(c, n)

    def test_real_http_relay_and_readiness(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200 if self.path == '/web/login?db=sab_ci' else 404)
                self.end_headers()
                self.wfile.write(b'synthetic')
            def log_message(self, *args):
                pass
        with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as origin:
            worker = threading.Thread(target=origin.serve_forever, daemon=True)
            worker.start()
            try:
                with loopback_proxy(origin.server_address) as address:
                    self.assertEqual(address[0], '127.0.0.1')
                    self.assertNotEqual(address[1], origin.server_port)
                    wait_for_login(address, attempts=1, delay=0)
            finally:
                origin.shutdown()
                worker.join()

    def test_readiness_failure_is_not_success(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(503)
                self.end_headers()
            def log_message(self, *args):
                pass
        with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as origin:
            worker = threading.Thread(target=origin.serve_forever, daemon=True)
            worker.start()
            try:
                with loopback_proxy(origin.server_address) as address:
                    with self.assertRaises(RuntimeError):
                        wait_for_login(address, attempts=1, delay=0)
            finally:
                origin.shutdown()
                worker.join()


if __name__ == '__main__':
    unittest.main()
