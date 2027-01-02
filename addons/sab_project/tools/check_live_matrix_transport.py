"""Host-loopback bridge to the isolated, synthetic CI Odoo server."""
import ipaddress
import json
import os
import select
import socket
import socketserver
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path


PRIVATE_NETWORKS = tuple(ipaddress.ip_network(n) for n in (
    '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))


def isolated_target(container, network, container_name, network_name):
    """Reject other containers, external networks and published interfaces."""
    if (container['Name'] != '/' + container_name or not container['State']['Running']
            or network['Name'] != network_name or network['Driver'] != 'bridge'
            or network['Internal'] is not True):
        raise RuntimeError('Expected running server on the private CI bridge')
    settings = container['NetworkSettings']
    links = settings['Networks']
    if set(links) != {network_name} or any(settings['Ports'].values()):
        raise RuntimeError('Unexpected server network or published port')
    link = links[network_name]
    membership = network['Containers'][container['Id']]
    address = ipaddress.IPv4Address(link['IPAddress'])
    if (link['NetworkID'] != network['Id'] or membership['Name'] != container_name
            or ipaddress.IPv4Interface(membership['IPv4Address']).ip != address
            or not any(address in n for n in PRIVATE_NETWORKS)):
        raise RuntimeError('Inconsistent CI network membership')
    return str(address), 8069


class Relay(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            with socket.create_connection(self.server.target, timeout=5) as upstream:
                self.request.settimeout(120)
                upstream.settimeout(120)
                peers = {self.request: upstream, upstream: self.request}
                readers = list(peers)
                while readers:
                    ready, _, _ = select.select(readers, [], [], 120)
                    if not ready:
                        break
                    for source in ready:
                        data = source.recv(65536)
                        destination = peers[source]
                        if data:
                            destination.sendall(data)
                        else:
                            readers.remove(source)
                            destination.shutdown(socket.SHUT_WR)
        except OSError:
            # Browser retries closed connections; readiness and GUI gate fail explicitly.
            return


class LoopbackRelay(socketserver.ThreadingTCPServer):
    daemon_threads = True


@contextmanager
def loopback_proxy(target):
    with LoopbackRelay(('127.0.0.1', 0), Relay) as server:
        server.target = target
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield server.server_address
        finally:
            server.shutdown()
            worker.join()


def wait_for_login(address, attempts=60, delay=2):
    for _ in range(attempts):
        connection = HTTPConnection(*address, timeout=5)
        try:
            connection.request('GET', '/web/login?db=sab_ci')
            response = connection.getresponse()
            if response.status == 200:
                return
        except OSError:
            pass
        finally:
            connection.close()
        time.sleep(delay)
    raise RuntimeError('Synthetic Odoo login did not become ready through loopback')


def main(fixture_path, evidence):
    if (os.environ.get('SAB_GUI_DISPOSABLE_CI') != 'yes'
            or os.environ.get('GITHUB_ACTIONS') != 'true'
            or os.environ.get('GITHUB_REF') != 'refs/heads/agent/leitfaden-gesamtstand'):
        raise RuntimeError('Only disposable SAB-P branch CI is permitted')
    suffix = '-'.join(os.environ[k] for k in ('GITHUB_RUN_ID', 'GITHUB_RUN_ATTEMPT'))
    if not all(part.isdecimal() for part in suffix.split('-')) or len(suffix.split('-')) != 2:
        raise RuntimeError('Invalid CI identity')
    container_name = 'sab-ci-odoo-' + suffix
    network_name = 'sab-ci-' + suffix
    container = json.loads(subprocess.check_output(['docker', 'container', 'inspect', container_name]))[0]
    network = json.loads(subprocess.check_output(['docker', 'network', 'inspect', network_name]))[0]
    target = isolated_target(container, network, container_name, network_name)
    with loopback_proxy(target) as address:
        wait_for_login(address)
        subprocess.run([sys.executable, str(Path(__file__).with_name('check_live_matrix_gui.py')),
                        f'http://{address[0]}:{address[1]}', fixture_path, evidence], check=True)


if __name__ == '__main__':
    main(*sys.argv[1:])
