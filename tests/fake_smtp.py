"""Tiny in-process SMTP server for tests (stdlib only). Records accepted messages and RCPT results."""
import socketserver, threading

class _H(socketserver.StreamRequestHandler):
    def reply(self, s): self.wfile.write((s + "\r\n").encode()); self.wfile.flush()
    def handle(self):
        srv = self.server; self.reply("220 fake ESMTP")
        mail_to = []
        while True:
            line = self.rfile.readline().decode("utf-8", "replace").strip()
            if not line: return
            cmd = line.upper()
            if cmd.startswith(("EHLO", "HELO")): self.reply("250 fake")
            elif cmd.startswith("MAIL FROM"): mail_to = []; self.reply("250 ok")
            elif cmd.startswith("RCPT TO"):
                addr = line.split(":", 1)[1].strip().strip("<>")
                if srv.catch_all or addr in srv.mailboxes: mail_to.append(addr); self.reply("250 ok")
                else: self.reply("550 no such user")
            elif cmd == "DATA":
                self.reply("354 go"); buf = []
                while True:
                    l = self.rfile.readline().decode("utf-8", "replace")
                    if l.strip() == ".": break
                    buf.append(l)
                srv.messages.append({"to": mail_to, "data": "".join(buf)}); self.reply("250 queued")
            elif cmd == "QUIT": self.reply("221 bye"); return
            else: self.reply("250 ok")

class FakeSMTP(socketserver.ThreadingTCPServer):
    allow_reuse_address = True; daemon_threads = True
    def __init__(self, mailboxes=(), catch_all=False):
        super().__init__(("127.0.0.1", 0), _H); self.messages = []; self.mailboxes = set(mailboxes); self.catch_all = catch_all
        threading.Thread(target=self.serve_forever, daemon=True).start()
    @property
    def port(self): return self.server_address[1]
