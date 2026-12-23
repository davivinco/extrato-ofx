import json
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

pedidos, falha = [], 0


class Falso(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def atende(self):
        corpo = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or '{}')
        pedidos.append((self.command, self.path.split('?')[0], corpo, self.headers.get('access_token')))
        r = {'data': []} if self.command == 'GET' and 'customers' in self.path else {'id': 'cus_1'} if 'customers' in self.path else \
            {'deleted': True} if self.command == 'DELETE' else {'id': f'pay_{len(pedidos)}', 'invoiceUrl': f'https://sandbox.asaas.com/i/{len(pedidos)}'}
        self.send_response(200); self.end_headers(); self.wfile.write(json.dumps(r).encode())
    do_GET = do_POST = do_PUT = do_DELETE = atende


threading.Thread(target=HTTPServer(('127.0.0.1', 9000), Falso).serve_forever, daemon=True).start()
cookie = ''


def pede(m, c, d=None, **h):
    global cookie
    q = urllib.request.Request('http://127.0.0.1:8000' + c, json.dumps(d).encode() if d is not None else None, {'x-vinco': '1', 'Cookie': cookie, 'Content-Type': 'application/json', **h}, method=m)
    try:
        with urllib.request.urlopen(q) as r:
            if r.headers.get('Set-Cookie'):
                cookie = r.headers['Set-Cookie'].split(';')[0]
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def ok(n, c, x=''):
    global falha
    falha += not c
    print('OK    ' if c else 'FALHA ', n, '' if c else x)


T = {'asaas-access-token': '0123456789012345678901234567890123'}
def aviso(evento, ident, token=T): return pede('POST', '/webhook/asaas', {'id': 'evt', 'event': evento, 'payment': {'id': ident}}, **token)[0]
def est(): return pede('GET', '/api/estado')[1]
def cobranca(): return 'pay_' + est()['pedidos'][0]['link'].rsplit('/', 1)[1]


pede('POST', '/api/cadastrar', {'nome': 'Ana', 'email': 'a@b.co', 'senha': '1234567890', 'aceite': True})
ok('documento inválido é recusado', pede('POST', '/api/comprar', {'pacote': 'um', 'documento': '111.111.111-11'})[0] == 400)
s, d = pede('POST', '/api/comprar', {'pacote': 'um', 'documento': '529.982.247-25'})
ok('comprar devolve o link da fatura', s == 200 and '/i/' in d['link'], d)
c = next(p for p in pedidos if p[:2] == ('POST', '/v3/payments'))
ok('valor, forma e chave certos', c[2]['value'] == 9.9 and c[2]['billingType'] == 'UNDEFINED' and c[3] == 'chave-falsa', c)
n, um = len(pedidos), cobranca()
ok('clicar de novo reusa a cobrança', pede('POST', '/api/comprar', {'pacote': 'um', 'documento': '529.982.247-25'})[1]['link'] == d['link'] and len(pedidos) == n)
ok('trocar de pacote cancela a primeira', pede('POST', '/api/comprar', {'pacote': 'dez', 'documento': '529.982.247-25'})[0] == 200 and ('DELETE', f'/v3/payments/{um}') in [p[:2] for p in pedidos])
dez = cobranca()
ok('não credita antes de pagar', est()['creditos'] == 0)
ok('webhook com token errado é recusado', aviso('PAYMENT_RECEIVED', dez, {'asaas-access-token': 'x'}) == 403 and est()['creditos'] == 0)
ok('pagamento credita 10', aviso('PAYMENT_CONFIRMED', dez) == 200 and est()['creditos'] == 10)
ok('aviso repetido não credita de novo', aviso('PAYMENT_RECEIVED', dez) == 200 and est()['creditos'] == 10)
ok('cobrança desconhecida não quebra', aviso('PAYMENT_RECEIVED', 'pay_999') == 200 and est()['creditos'] == 10)
ok('estorno tira os créditos', aviso('PAYMENT_REFUNDED', dez) == 200 and est()['creditos'] == 0)
print(f'falhas: {falha}'); raise SystemExit(bool(falha))
