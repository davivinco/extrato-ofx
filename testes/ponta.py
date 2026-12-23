"""Teste de ponta a ponta. Uso: ponta.py URL PASTA_COM_PDFS. Roda no servidor, só com a biblioteca padrão."""
import concurrent.futures as cf
import datetime as dt
import io
import json
import pathlib
import re
import secrets
import sys
import urllib.error
import urllib.request
import zipfile

BASE, PDFS = sys.argv[1], pathlib.Path(sys.argv[2])
env = dict(l.split('=', 1) for l in open('/root/vinco/produtos/extrato/.env', encoding='utf-8').read().splitlines() if '=' in l and l[0] != '#')
IP = '' if BASE.startswith('https') else f'192.0.2.{secrets.randbelow(250) + 1}'
falhas = total = 0


def ok(nome, certo, extra=''):
    global falhas, total
    total += 1
    falhas += not certo
    print('OK    ' if certo else 'FALHA ', nome, '' if certo else str(extra)[:300], flush=True)


class Gente:
    def __init__(self):
        self.cookies, self.email, self.senha = {}, f'c-{secrets.token_hex(5)}@teste.vinco.dev.br', secrets.token_hex(8)

    def pede(self, metodo, caminho, corpo=None, cab=None):
        h = {'x-vinco': '1', 'User-Agent': 'teste-vinco', 'X-Real-IP': IP, 'Cookie': '; '.join(f'{k}={v}' for k, v in self.cookies.items())}
        if isinstance(corpo, (dict, list)):
            corpo, h['Content-Type'] = json.dumps(corpo).encode(), 'application/json'
        h.update(cab or {})
        try:
            r = urllib.request.urlopen(urllib.request.Request(BASE + caminho, corpo, {k: v for k, v in h.items() if v}, method=metodo), timeout=90)
        except urllib.error.HTTPError as e:
            r = e
        with r:
            self.cab, t = r.headers, r.read()
            for c in r.headers.get_all('Set-Cookie') or []:
                k, v = c.split(';')[0].split('=', 1)
                self.cookies[k] = v
            return r.status, json.loads(t) if t[:1] in b'{[' and 'json' in (r.headers.get('Content-Type') or '') else t

    def envia(self, pdf, nome='extrato.pdf', senha=''):
        b = secrets.token_hex(12)
        corpo = f'--{b}\r\nContent-Disposition: form-data; name="senha"\r\n\r\n{senha}\r\n--{b}\r\nContent-Disposition: form-data; name="arquivo"; filename="{nome}"\r\nContent-Type: application/pdf\r\n\r\n'.encode() + pdf + f'\r\n--{b}--\r\n'.encode()
        return self.pede('POST', '/api/extratos', corpo, {'Content-Type': f'multipart/form-data; boundary={b}'})

    def cadastra(self):
        return self.pede('POST', '/api/cadastrar', {'nome': 'Conta de Teste', 'email': self.email, 'senha': self.senha, 'aceite': True})


a, b, adm = Gente(), Gente(), Gente()
s, _ = adm.pede('POST', '/api/entrar', {'email': 'admin@vinco.dev.br', 'senha': env['ACESSO_SENHA']})
ok('administrador entra', s == 200, s)
antes = adm.pede('GET', '/api/admin')[1]['numeros']
mapa = a.pede('GET', '/sitemap.xml')[1].decode()
for u in re.findall('<loc>(.*?)</loc>', mapa):
    s, t = a.pede('GET', u.split('.br', 1)[1])
    if s != 200 or t.count(b'<h1') != 1:
        ok('página ' + u, False, s)
ok('todas as páginas do mapa abrem com um título', mapa.count('<loc>') == 22, mapa.count('<loc>'))
ok('página inexistente dá 404', a.pede('GET', '/nada')[0] == 404)
ok('rota interna fechada', a.pede('POST', '/interno/rotina', {})[0] in (403, 404))
ok('sem o cabeçalho próprio é recusado', a.pede('POST', '/api/exemplo', cab={'x-vinco': ''})[0] == 403)
pdf = (PDFS / 'x-demonstracao.pdf').read_bytes()
s, d = a.envia(pdf, 'novembro.pdf')
ok('lê sem cadastro', s == 200, d)
x = d['id']
s, e = a.pede('GET', f'/api/extratos/{x}')
ok('saldo confere na leitura', e['resumo']['situacao'] == 'confere' and e['resumo']['lancamentos'] == 10 and e['resumo']['final'] == 824537, e['resumo'])
ok('outra pessoa não vê o extrato', b.pede('GET', f'/api/extratos/{x}')[0] == 404)
ok('não baixa sem pagar', a.pede('GET', f'/api/extratos/{x}/extrato.ofx')[0] == 402)
ok('liberar exige conta', a.pede('POST', f'/api/extratos/{x}/liberar')[0] == 401)
itens = e['itens']
ruim = json.loads(json.dumps(itens))
k = next(i for i, l in enumerate(ruim) if l['desc'] == 'BOLETO ENERGIA')
ruim[k]['valor'] = -ruim[k]['valor']
s, d = a.pede('PUT', f'/api/extratos/{x}', {'itens': ruim, 'conta': e['conta']})
ok('sinal trocado é apontado', d['resumo']['situacao'] == 'diverge' and k in d['resumo']['erros'][0]['linhas'], d)
ok('correção faz voltar a conferir', a.pede('PUT', f'/api/extratos/{x}', {'itens': itens, 'conta': {'banco': '001', 'agencia': '1234', 'conta': '5678-9'}})[1]['resumo']['situacao'] == 'confere')
for nome, mau in (('data', {'t': 'l', 'data': '2026-13-01', 'desc': 'x', 'valor': 1}), ('valor quebrado', {'t': 'l', 'data': '2026-11-01', 'desc': 'x', 'valor': 1.5}), ('tipo', {'t': 'z', 'data': '2026-11-01', 'desc': 'x', 'valor': 1})):
    ok(f'recusa {nome} inválido', a.pede('PUT', f'/api/extratos/{x}', {'itens': [mau]})[0] == 400)
ok('recusa arquivo que não é PDF', a.envia(b'nada')[0] == 400)
ok('PDF quebrado dá erro claro', a.envia(b'%PDF-1.4 quebrado')[0] == 422)
ok('cadastro', a.cadastra()[0] == 200)
ok('extrato lido antes acompanha a conta', [i['id'] for i in a.pede('GET', '/api/estado')[1]['extratos']] == [x])
ok('sem saldo de extratos, não libera', a.pede('POST', f'/api/extratos/{x}/liberar')[0] == 402)
s, d = a.pede('POST', '/api/comprar', {'pacote': 'um'})
ok('faz pedido', s == 200, d)
p1 = d['id']
ok('repetir reusa o pedido', a.pede('POST', '/api/comprar', {'pacote': 'um'})[1]['id'] == p1)
ok('cliente real não simula pagamento', a.pede('POST', f'/api/pedidos/{p1}/simular')[0] == 403)
ok('cancela o pedido', a.pede('POST', f'/api/pedidos/{p1}/cancelar')[0] == 200)
ident = next(c['id'] for c in adm.pede('GET', '/api/admin')[1]['clientes'] if c['email'] == a.email)
adm.pede('POST', '/api/admin/teste', {'cliente': ident, 'teste': True})
p2 = a.pede('POST', '/api/comprar', {'pacote': 'dez'})[1]['id']
ok('cliente comum não usa o painel', a.pede('POST', '/api/admin/pedido', {'pedido': p2, 'acao': 'pago'})[0] in (403, 404))
ok('conta de teste simula o pagamento', a.pede('POST', f'/api/pedidos/{p2}/simular')[0] == 200 and a.pede('GET', '/api/estado')[1]['creditos'] == 10)
with cf.ThreadPoolExecutor(5) as ex:
    r = list(ex.map(lambda _: a.pede('POST', f'/api/extratos/{x}/liberar')[0], range(5)))
ok('cinco cliques gastam um só', set(r) == {200} and a.pede('GET', '/api/estado')[1]['creditos'] == 9, r)
s, o1 = a.pede('GET', f'/api/extratos/{x}/extrato.ofx')
ofx = o1.decode('cp1252')
val = [round(float(v) * 100) for v in re.findall(r'<TRNAMT>(.*)\r', ofx)]
ok('OFX tem todos os lançamentos e fecha com o saldo', s == 200 and len(val) == 10 and 1245030 + sum(val) == 824537 and '<BALAMT>8245.37' in ofx, val)
ok('OFX leva banco, agência e conta', all(v in ofx for v in ('<BANKID>001', '<BRANCHID>1234', '<ACCTID>5678-9', '<DTPOSTED>20261103120000[-3:BRT]')))
alheio = [{**i, 'valor': i['valor'] + 777} if i['t'] == 'l' else i for i in itens]
um = json.loads(json.dumps(itens))
um[k]['desc'] = 'CONTA DE LUZ'
dados = {'banco': '001', 'agencia': '1234', 'conta': '5678-9'}
ok('liberado: corrige uma linha, mas não troca o extrato', a.pede('PUT', f'/api/extratos/{x}', {'itens': alheio, 'conta': dados})[0] == 409 and a.pede('PUT', f'/api/extratos/{x}', {'itens': um, 'conta': dados})[0] == 200)
ok('aba antiga não apaga a correção de outra', a.pede('PUT', f'/api/extratos/{x}', {'itens': itens, 'conta': dados, 'marca': 'velha'})[0] == 409)
a.pede('PUT', f'/api/extratos/{x}', {'itens': itens, 'conta': dados})
fit = re.findall(r'<FITID>(.*)\r', ofx)
y = a.envia(pdf, 'de-novo.pdf')[1]['id']
a.pede('PUT', f'/api/extratos/{y}', {'itens': itens, 'conta': {'banco': '001', 'agencia': '1234', 'conta': '5678-9'}}); a.pede('POST', f'/api/extratos/{y}/liberar')
ok('mesmo extrato gera os mesmos códigos, sem repetição', re.findall(r'<FITID>(.*)\r', a.pede('GET', f'/api/extratos/{y}/extrato.ofx')[1].decode('cp1252')) == fit and len(set(fit)) == 10)
s, c = a.pede('GET', f'/api/extratos/{x}/extrato.csv')
ok('CSV abre no Excel brasileiro', s == 200 and c[:3] == b'\xef\xbb\xbf' and '03/11/2026;BOLETO ENERGIA;100232;-845,17;14805,13' in c.decode('utf-8-sig'), c[:200])
s, c = a.pede('GET', f'/api/extratos/{x}/extrato.xlsx')
folha = zipfile.ZipFile(io.BytesIO(c)).read('xl/worksheets/sheet1.xml').decode() if s == 200 else ''
ok('Excel traz valor e data de verdade', '<v>-845.17</v>' in folha and '<v>46329</v>' in folha and 'SUBTOTAL(9,F2:F11)' in folha, (s, folha[:300]))
livro = zipfile.ZipFile(io.BytesIO(c)).read('xl/workbook.xml').decode()
ok('Excel soma por histórico', 'Por histórico' in livro and 'Conferência' in livro, livro[:400])
s, c = a.pede('GET', f'/api/extratos/{x}/extrato.csv')
ok('nome do arquivo', 'novembro.csv' in a.cab.get('Content-Disposition', ''), a.cab.get('Content-Disposition'))
ok('estorno devolve o saldo de extratos', adm.pede('POST', '/api/admin/pedido', {'pedido': p2, 'acao': 'estornado'})[0] == 200 and a.pede('GET', '/api/estado')[1]['creditos'] == 0)
s, d = b.pede('POST', '/api/exemplo')
ok('exemplo é livre para baixar', s == 200 and b.pede('GET', f"/api/extratos/{d['id']}/extrato.ofx")[0] == 200)
w = d['id']
antes_x = b.pede('GET', f'/api/extratos/{w}/extrato.csv')[1]
b.pede('PUT', f'/api/extratos/{w}', {'itens': alheio, 'conta': {'banco': '341'}})
ok('editar o exemplo não gera outro arquivo de graça', b.pede('GET', f'/api/extratos/{w}/extrato.csv')[1] == antes_x)
certos = sorted((i['data'], i['valor']) for i in b.pede('GET', f'/api/extratos/{w}')[1]['itens'] if i['t'] == 'l')
for nome, arq in (('PDF digitalizado', 'd-folha.pdf'), ('foto em JPG', 'd-foto.jpg'), ('folha virada', 'd-virada.pdf')):
    s, d = b.envia(open(f'{sys.argv[2]}/{arq}', 'rb').read(), arq)
    e = b.pede('GET', f"/api/extratos/{d['id']}")[1] if s == 200 else d
    ok(f'lê {nome}', s == 200 and e['imagem']['paginas'] == 1 and e['resumo']['situacao'] == 'confere' and sorted((i['data'], i['valor']) for i in e['itens'] if i['t'] == 'l') == certos, e.get('resumo', e))
s, d = b.envia(open(f'{sys.argv[2]}/d-branca.pdf', 'rb').read(), 'd-branca.pdf')
ok('folha em branco dá erro claro', s == 422 and 'digitaliza' in d['erro'], d)
ok('entrada vinda de outro site é recusada', b.pede('POST', '/api/entrar', {}, {'x-vinco': ''})[0] == 403)
for f in sorted(PDFS.glob('x-*.pdf')):
    s, d = b.envia(f.read_bytes(), f.name)
    r = b.pede('GET', f"/api/extratos/{d['id']}")[1]['resumo'] if s == 200 else d
    ok(f'leiaute {f.stem[2:]}', s == 200 and r['situacao'] == 'confere', r)
TOTAIS = {'nubank': (8, 128437), 'itau': (8, 171013), 'bradesco': (4, 65525), 'santander': (5, 83820), 'inter': (4, 41830)}
for f in sorted(PDFS.glob('f-*.pdf')):
    s, d = b.envia(f.read_bytes(), f.name)
    e = b.pede('GET', f"/api/extratos/{d['id']}")[1] if s == 200 else {'conta': {}, 'resumo': d}
    r = e['resumo']
    ok(f'fatura {f.stem[2:]}', s == 200 and e['conta'].get('tipo') == 'fatura' and r['situacao'] == 'confere' and (r['lancamentos'], -r['final']) == TOTAIS[f.stem[2:]], r)
itens = [i for i in e['itens'] if 'CAFE' not in i['desc']]
s, r = b.pede('PUT', f"/api/extratos/{e['id']}", {'itens': itens, 'conta': {'banco': '033', 'conta': '9900'}})
r2 = b.pede('GET', f"/api/extratos/{e['id']}")[1]
ok('fatura sem uma linha mostra a diferença e continua fatura', s == 200 and r['resumo']['situacao'] == 'diverge' and abs(r['resumo']['erros'][0]['esperado'] - r['resumo']['erros'][0]['calculado']) == 10000 and r2['conta']['tipo'] == 'fatura', r)
ok('extrato não vira fatura', not any(x['fatura'] for x in b.pede('GET', '/api/extratos')[1]['extratos'] if x['nome'].startswith('x-')))
ok('página de fatura de cartão', b'bate com o total' in b.pede('GET', '/fatura-de-cartao')[1])
with cf.ThreadPoolExecutor(6) as ex:
    t0 = dt.datetime.now()
    r = list(ex.map(lambda _: b.envia(pdf)[0], range(6)))
    ok(f'seis envios juntos ({(dt.datetime.now() - t0).total_seconds():.1f} s)', set(r) == {200}, r)
v = Gente()
um_pdf = (PDFS / 'x-demonstracao.pdf').read_bytes()
ids = [v.envia(um_pdf, f'mes-{i % 2}.pdf')[1]['id'] for i in range(3)]
s, l = v.pede('GET', '/api/extratos')
ok('lista os extratos enviados juntos', s == 200 and {e['id'] for e in l['extratos']} == set(ids) and not l['logado'] and all(e['situacao'] == 'confere' for e in l['extratos']), l)
ok('outra pessoa não vê a lista', Gente().pede('GET', '/api/extratos')[1]['extratos'] == [])
ok('sem liberar, não há ZIP', v.pede('GET', '/api/extratos.zip')[0] == 404)
ok('liberar vários exige conta', v.pede('POST', '/api/liberar', {'ids': ids})[0] == 401)
for _ in range(3):
    a.pede('POST', f"/api/pedidos/{a.pede('POST', '/api/comprar', {'pacote': 'um'})[1]['id']}/simular")
saldo = a.pede('GET', '/api/estado')[1]['creditos']
ok('três compras de 1 somam no saldo', saldo >= 3, saldo)
meus = [a.envia(um_pdf, 'mes.pdf')[1]['id'] for _ in range(2)]
ok('não libera o extrato de outra pessoa', a.pede('POST', '/api/liberar', {'ids': [meus[0], ids[0]]})[0] == 404 and a.pede('GET', '/api/estado')[1]['creditos'] == saldo)
ok('lista inválida é recusada', all(a.pede('POST', '/api/liberar', {'ids': z})[0] == 400 for z in ([], 'x', [1], ids * 30)))
s, r = a.pede('POST', '/api/liberar', {'ids': meus})
ok('libera vários e desconta um por extrato', s == 200 and r['liberados'] == len(meus) and a.pede('GET', '/api/estado')[1]['creditos'] == saldo - len(meus), (s, r))
ok('repetir não desconta de novo', a.pede('POST', '/api/liberar', {'ids': meus})[1]['liberados'] == 0 and a.pede('GET', '/api/estado')[1]['creditos'] == saldo - len(meus))
resto = saldo - len(meus)
mais = [a.envia(um_pdf, 'sobra.pdf')[1]['id'] for _ in range(resto + 1)]
ok('sem saldo para todos, não libera nenhum', a.pede('POST', '/api/liberar', {'ids': mais})[0] == 402 and a.pede('GET', '/api/estado')[1]['creditos'] == resto and not a.pede('GET', f'/api/extratos/{mais[0]}')[1]['liberado'])
s, z = a.pede('GET', '/api/extratos.zip')
nomes = zipfile.ZipFile(io.BytesIO(z)).namelist() if s == 200 else []
ok('ZIP traz OFX e Excel só dos liberados, sem nome repetido', len(nomes) == len(set(nomes)) and {'OFX/mes.ofx', 'Excel/mes.xlsx'} <= set(nomes) and not any('sobra' in n for n in nomes), nomes)
ok('apaga o extrato', a.pede('DELETE', f'/api/extratos/{y}')[0] == 200 and a.pede('GET', f'/api/extratos/{y}')[0] == 404)
ok('apaga a conta', a.pede('POST', '/api/apagar-conta', {'senha': a.senha})[0] == 200 and a.pede('GET', '/api/estado')[0] == 401 and a.pede('GET', f'/api/extratos/{x}')[0] == 404)
agora = adm.pede('GET', '/api/admin')[1]['numeros']
ok('teste não conta como venda', agora['vendas'] == antes['vendas'] and agora['receita'] == antes['receita'], agora)
a.pede('GET', '/')
ok('política de conteúdo sem script embutido', "script-src 'self'" in (a.cab.get('Content-Security-Policy') or '') or "default-src 'self'" in (a.cab.get('Content-Security-Policy') or ''), a.cab.get('Content-Security-Policy'))
print(f'{total} verificações, {falhas} falhas')
raise SystemExit(bool(falhas))
