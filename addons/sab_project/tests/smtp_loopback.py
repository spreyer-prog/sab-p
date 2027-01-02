"""Local-only SMTP capture for native Odoo integration tests; never relays mail."""
from contextlib import contextmanager
from socketserver import StreamRequestHandler, TCPServer
from threading import Thread


@contextmanager
def capture_smtp(recipient):
    if not recipient.endswith('@example.invalid'):
        raise ValueError('Only synthetic test recipients are permitted')
    messages = []

    class Handler(StreamRequestHandler):
        def handle(self):
            self.connection.settimeout(5)
            self.wfile.write(b'220 localhost test capture\r\n')
            sender = None
            recipients = []
            while line := self.rfile.readline(65537):
                command = line.strip()
                upper = command.upper()
                if upper.startswith((b'EHLO ', b'HELO ')) or upper == b'NOOP':
                    reply = b'250 localhost\r\n'
                elif upper.startswith(b'MAIL FROM:'):
                    sender = command[10:].split(b' ', 1)[0].strip(b'<>')
                    recipients = []
                    reply = b'250 sender OK\r\n'
                elif upper.startswith(b'RCPT TO:'):
                    target = command[8:].split(b' ', 1)[0].strip(b'<>')
                    if sender and target == recipient.encode('ascii') and not recipients:
                        recipients.append(target)
                        reply = b'250 recipient OK\r\n'
                    else:
                        reply = b'550 synthetic recipient only\r\n'
                elif upper == b'DATA' and sender and recipients:
                    self.wfile.write(b'354 End with dot\r\n')
                    payload = bytearray()
                    while chunk := self.rfile.readline(65537):
                        if chunk == b'.\r\n':
                            break
                        payload.extend(chunk[1:] if chunk.startswith(b'..') else chunk)
                        if len(payload) > 20 * 1024 * 1024:
                            return
                    else:
                        return
                    messages.append((sender, tuple(recipients), bytes(payload)))
                    sender, recipients = None, []
                    reply = b'250 accepted locally\r\n'
                elif upper == b'RSET':
                    sender, recipients = None, []
                    reply = b'250 reset\r\n'
                elif upper == b'QUIT':
                    self.wfile.write(b'221 closing\r\n')
                    return
                else:
                    reply = b'503 invalid command\r\n'
                self.wfile.write(reply)

    with TCPServer(('127.0.0.1', 0), Handler) as server:
        server.timeout = 5
        worker = Thread(target=server.handle_request, daemon=True)
        worker.start()
        try:
            yield server.server_address[1], messages
        finally:
            worker.join(timeout=7)
            if worker.is_alive():
                raise RuntimeError('SMTP capture did not terminate')
