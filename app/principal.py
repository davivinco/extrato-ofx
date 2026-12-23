import asyncio
import datetime as dt
import hashlib
import hmac
import io
import ipaddress
import json
import logging
import os
import re
import secrets
import signal
import sys
import time
import uuid
import weakref
import zipfile
from collections import Counter, defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

import asyncpg
import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse

from . import banco, leitor, pagamento, paginas, saida
from .pagamento import PACOTES

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
logging.getLogger('httpx').setLevel(logging.ERROR)
log = logging.getLogger('extrato')
MAX_JUNTOS = 8  # envios recebidos ao mesmo tempo: cada um ocupa memória até ser lido
DURACAO, GUARDA = 7 * 86400, 7  # segundos da sessão; dias em que o extrato fica disponível
MAX_PDF, MAX_ESPERA = 15_000_000, 85  # a Cloudflare desiste em 100 segundos


async def _faxina(pool):
    while True:
        try:
            await pool.execute("DELETE FROM extratos WHERE criado < now() - $1 * interval '1 day'", GUARDA)
        except (asyncpg.PostgresError, OSError) as e:
            log.error('faxina falhou: %s', type(e).__name__)
        await asyncio.sleep(3600)


@asynccontextmanager
async def vida(app):
    pagamento.conferir()
    app.state.banco = await banco.abrir()
    app.state.lendo = asyncio.Semaphore(3)
    app.state.avisos, app.state.enviando = set(), 0
    faxina = asyncio.create_task(_faxina(app.state.banco))
    yield
    faxina.cancel()
    await app.state.banco.close()


app = FastAPI(lifespan=vida, docs_url=None, redoc_url=None, openapi_url=None)
_tentativas = defaultdict(deque)
_NINGUEM = banco.embaralhar('ninguem')
_travas = weakref.WeakValueDictionary()


@app.middleware('http')
async def cabecalhos(req, seguir):
    if req.method == 'POST' and 'multipart' in req.headers.get('content-type', '') and (req.headers.get('x-vinco') != '1'):
        return JSONResponse({'erro': 'Pedido recusado.'}, 403)
    if req.method == 'POST' and req.url.path == '/api/extratos':
        if app.state.enviando >= MAX_JUNTOS:
            return JSONResponse({'erro': 'Muitos extratos sendo lidos agora. Tente de novo em um minuto.'}, 503)
        app.state.enviando += 1
        try:
            r = await seguir(req)
        finally:
            app.state.enviando -= 1
    else:
        r = await seguir(req)
    r.headers.setdefault('Content-Security-Policy', "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self';"
                         " connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
    r.headers['X-Content-Type-Options'] = 'nosniff'
    if req.url.path.startswith('/api'):
        r.headers['Cache-Control'] = 'no-store'
    return r


@app.exception_handler(HTTPException)
async def erro_http(req, e):
    return JSONResponse({'erro': e.detail}, e.status_code)


@app.exception_handler(404)
async def nao_achou(req, e):
    if req.url.path.startswith(('/api', '/interno', '/webhook')):
        return JSONResponse({'erro': getattr(e, 'detail', 'Não encontrado.')}, 404)
    return paginas.resposta('404', 404)


def _assinar(texto):
    return hmac.new(os.environ['SESSAO_SEGREDO'].encode(), texto.encode(), hashlib.sha256).hexdigest()


def _abrir_sessao(res, cliente, versao):
    texto = f'{cliente}.{versao}.{int(time.time()) + DURACAO}'
    res.set_cookie('sessao', f'{texto}.{_assinar(texto)}', max_age=DURACAO, httponly=True, secure=True, samesite='strict')


async def logado(req: Request):
    texto, _, marca = req.cookies.get('sessao', '').rpartition('.')
    if not texto or not hmac.compare_digest(marca.encode(), _assinar(texto).encode()):
        raise HTTPException(401, 'Entre para continuar.')
    cliente, versao, prazo = texto.split('.')
    c = await req.app.state.banco.fetchrow('SELECT * FROM clientes WHERE id = $1 AND versao = $2', uuid.UUID(cliente), int(versao))
    if not c or int(prazo) < time.time():
        raise HTTPException(401, 'Entre para continuar.')
    if req.method != 'GET' and req.headers.get('x-vinco') != '1':
        raise HTTPException(403, 'Pedido recusado.')
    return c


Cliente = Annotated[asyncpg.Record, Depends(logado)]


async def administrador(c: Cliente):
    if c['id'] != banco.ADMIN:
        raise HTTPException(403, 'Só o administrador pode fazer isso.')


def interno(req: Request):
    if not hmac.compare_digest(req.headers.get('x-interno-token', '').encode(), os.environ['TOKEN_INTERNO'].encode()):
        raise HTTPException(403, 'Pedido recusado.')


def _origem(req):
    """Em IPv6, quem ataca tem uma rede inteira à disposição: conta a rede, não o endereço."""
    v = req.headers.get('x-real-ip') or req.client.host
    try:
        return str(ipaddress.ip_network(f'{v}/64', strict=False)) if ':' in v else v
    except ValueError:
        return v


def _limitar(req, assunto, maximo):
    chave = assunto, _origem(req)
    agora, fila = time.time(), _tentativas[chave]
    while fila and fila[0] < agora - 900:
        fila.popleft()
    if len(fila) >= maximo:
        raise HTTPException(429, 'Muitas tentativas. Espere 15 minutos.')
    if len(_tentativas) > 10000:
        for k in [k for k, f in _tentativas.items() if not f or f[-1] < agora - 900]:
            del _tentativas[k]
    fila = _tentativas[chave]
    fila.append(agora)
    return fila


def proprio(req: Request):
    """Outro site consegue enviar um formulário para cá, mas não com este cabeçalho."""
    if req.headers.get('x-vinco') != '1':
        raise HTTPException(403, 'Pedido recusado.')


async def _dados(req, maximo=400_000):
    corpo = b''
    async for parte in req.stream():
        corpo += parte
        if len(corpo) > maximo:
            raise HTTPException(413, 'Texto grande demais.')
    try:
        d = json.loads(corpo)
    except ValueError as e:
        raise HTTPException(400, 'Pedido inválido.') from e
    if not isinstance(d, dict):
        raise HTTPException(400, 'Pedido inválido.')
    return d


def _texto(d, campo, maximo=500):
    v = d.get(campo)
    return re.sub(r'[\x00-\x08\x0b-\x1f]', '', v).strip()[:maximo] if isinstance(v, str) else ''


def _uuid(v):
    try:
        return uuid.UUID(str(v))
    except ValueError as e:
        raise HTTPException(404, 'Não encontrado.') from e


def _senha_nova(d, campo='senha'):
    s = d.get(campo)
    if not isinstance(s, str) or not 10 <= len(s) <= 200:
        raise HTTPException(400, 'A senha precisa ter de 10 a 200 caracteres.')
    return s


def avisar(app, evento, **dados):
    async def enviar():
        try:
            async with httpx.AsyncClient(timeout=10) as c:
                (await c.post(os.environ.get('N8N_URL', 'http://n8n:5678') + '/webhook/extrato', json={'evento': evento, **dados},
                              headers={'X-Vinco-Token': os.environ['TOKEN_WEBHOOK']})).raise_for_status()
        except httpx.HTTPError as e:
            log.warning('n8n não recebeu %s: %s', evento, type(e).__name__)
    t = asyncio.create_task(enviar())
    app.state.avisos.add(t)
    t.add_done_callback(app.state.avisos.discard)


@app.get('/saude')
async def saude(req: Request):
    await req.app.state.banco.fetchval('SELECT 1')
    return {'situacao': 'ok'}


# Contas

@app.post('/api/cadastrar', dependencies=[Depends(proprio)])
async def cadastrar(req: Request, res: Response):
    _limitar(req, 'cadastro', 10)
    d = await _dados(req)
    email, nome = _texto(d, 'email', 200).lower(), _texto(d, 'nome', 120)
    if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
        raise HTTPException(400, 'Confira o e-mail.')
    if not nome:
        raise HTTPException(400, 'Informe seu nome.')
    if d.get('aceite') is not True:
        raise HTTPException(400, 'Leia e aceite os termos para criar a conta.')
    senha, ident = await asyncio.to_thread(banco.embaralhar, _senha_nova(d)), uuid.uuid4()
    try:
        await req.app.state.banco.execute('INSERT INTO clientes (id, email, nome, telefone, senha, origem) VALUES ($1, $2, $3, $4, $5, $6)',
                                          ident, email, nome, _texto(d, 'telefone', 40), senha, _texto(d, 'origem', 60))
    except asyncpg.UniqueViolationError as e:
        raise HTTPException(409, 'Já existe uma conta com este e-mail.') from e
    await _adotar(req, ident)
    _abrir_sessao(res, ident, 1)
    avisar(req.app, 'cadastro', cliente=str(ident))
    return {'ok': True}


@app.post('/api/entrar', dependencies=[Depends(proprio)])
async def entrar(req: Request, res: Response):
    # Conta antes de conferir: pedidos simultâneos não escapam do limite. Acertar devolve só a própria tentativa.
    fila, d = _limitar(req, 'entrar', 8), await _dados(req)
    c = await req.app.state.banco.fetchrow('SELECT * FROM clientes WHERE email = $1', _texto(d, 'email', 200).lower())
    certa = await asyncio.to_thread(banco.senha_confere, str(d.get('senha', ''))[:200], c['senha'] if c else _NINGUEM)
    if not c or not certa:
        raise HTTPException(401, 'E-mail ou senha incorretos.')
    if fila:
        fila.pop()
    await _adotar(req, c['id'])
    _abrir_sessao(res, c['id'], c['versao'])
    return {'ok': True}


@app.post('/api/sair', dependencies=[Depends(proprio)])
async def sair(res: Response):
    res.delete_cookie('sessao')
    return {'ok': True}


async def _conferir_senha(req, eu, senha):
    fila = _limitar(req, 'entrar', 8)
    if not await asyncio.to_thread(banco.senha_confere, str(senha or '')[:200], eu['senha']):
        raise HTTPException(400, 'A senha não confere.')
    if fila:
        fila.pop()


@app.post('/api/senha')
async def trocar_senha(req: Request, res: Response, eu: Cliente):
    d = await _dados(req)
    await _conferir_senha(req, eu, d.get('atual'))
    nova = await asyncio.to_thread(banco.embaralhar, _senha_nova(d, 'nova'))
    _abrir_sessao(res, eu['id'], await req.app.state.banco.fetchval('UPDATE clientes SET senha = $2, versao = versao + 1 WHERE id = $1 RETURNING versao', eu['id'], nova))
    return {'ok': True}


# A chave da tarefa traz o código do cliente ou o de um pedido dele.
DO_CLIENTE = ' WHERE strpos(chave, $1) > 0 OR EXISTS (SELECT 1 FROM pedidos p WHERE p.cliente::text = $1 AND strpos(chave, p.id::text) > 0)'


async def _desistir(b, p):
    if p['externo']:
        try:
            await pagamento.cancelar(p['externo'])
        except (httpx.HTTPError, RuntimeError, KeyError) as e:
            log.error('cancelamento falhou: %s', e)
            raise HTTPException(502, 'Não conseguimos cancelar a cobrança agora. Tente de novo em alguns minutos.') from e
    await b.execute("UPDATE pedidos SET situacao = 'cancelado', link = NULL WHERE id = $1 AND situacao = 'pendente'", p['id'])


@app.post('/api/apagar-conta')
async def apagar_conta(req: Request, res: Response, eu: Cliente):
    if eu['id'] == banco.ADMIN:
        raise HTTPException(400, 'A conta do administrador não pode ser apagada.')
    await _conferir_senha(req, eu, (await _dados(req)).get('senha'))
    for p in await req.app.state.banco.fetch("SELECT * FROM pedidos WHERE cliente = $1 AND situacao = 'pendente'", eu['id']):
        await _desistir(req.app.state.banco, p)
    await req.app.state.banco.execute('DELETE FROM tarefas' + DO_CLIENTE, str(eu['id']))
    await req.app.state.banco.execute('DELETE FROM clientes WHERE id = $1', eu['id'])
    res.delete_cookie('sessao')
    return {'ok': True}


def _anexo(nome):
    limpo = re.sub(r'[^A-Za-z0-9._-]+', '-', nome.encode('ascii', 'ignore').decode()) or 'arquivo'
    return {'Content-Disposition': f'attachment; filename="{limpo}"'}


# Extratos

def _visitante(req):
    texto, _, marca = req.cookies.get('visitante', '').rpartition('.')
    return uuid.UUID(texto) if texto and hmac.compare_digest(marca.encode(), _assinar('v' + texto).encode()) else None


async def _adotar(req, cliente):
    """O extrato lido antes do cadastro passa a ser da conta."""
    if v := _visitante(req):
        await req.app.state.banco.execute('UPDATE extratos SET cliente = $1 WHERE visitante = $2 AND cliente IS NULL', cliente, v)


async def talvez(req: Request):
    if req.method != 'GET' and req.headers.get('x-vinco') != '1':
        raise HTTPException(403, 'Pedido recusado.')
    try:
        return await logado(req)
    except HTTPException:
        return None


Talvez = Annotated[asyncpg.Record | None, Depends(talvez)]


async def _ler(app, pdf, senha):
    async with app.state.lendo:
        p = await asyncio.create_subprocess_exec(sys.executable, '-m', 'app.leitor', stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                                                 stderr=asyncio.subprocess.DEVNULL, start_new_session=True, env={'PATH': os.environ.get('PATH', ''), 'TESSDATA_PREFIX': os.environ.get('TESSDATA_PREFIX', ''), 'TZ': 'America/Sao_Paulo', 'PYTHONDONTWRITEBYTECODE': '1'})
        try:
            texto, _ = await asyncio.wait_for(p.communicate(senha.replace('\n', '').encode() + b'\n' + pdf), MAX_ESPERA)
            return json.loads(texto)
        except asyncio.TimeoutError:
            return {'erro': 'A leitura demorou demais. Tente um período menor.', 'tecnico': 'tempo'}
        except ValueError:
            return {'erro': 'Não consegui ler este PDF.', 'tecnico': f'saiu com {p.returncode}'}
        finally:
            # A leitura de imagem abre processos filhos: o grupo inteiro sai junto.
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            await p.wait()


async def _guardar(req, res, eu, nome, lido, exemplo=False):
    ident, v = uuid.uuid4(), _visitante(req)
    v = v or uuid.uuid4()
    # Renova a cada envio, para o cookie não vencer antes do extrato.
    res.set_cookie('visitante', f"{v}.{_assinar('v' + str(v))}", max_age=GUARDA * 86400, httponly=True, secure=True, samesite='strict')
    await req.app.state.banco.execute('INSERT INTO extratos (id, cliente, visitante, nome, conta, itens, liberado, exemplo, imagem) VALUES ($1, $2, $3, $4, $5, $6, $7, $7, $8)',
                                      ident, eu['id'] if eu else None, v, nome, lido['conta'], lido['itens'], exemplo,
                                      {'paginas': lido['imagens'], 'duvidas': lido['duvidas']} if lido.get('imagens') else None)
    return {'id': str(ident)}


@app.post('/api/extratos')
async def enviar_extrato(req: Request, res: Response, eu: Talvez, arquivo: UploadFile):
    _limitar(req, 'extrato', 40)
    pdf = await arquivo.read(MAX_PDF + 1)
    if len(pdf) > MAX_PDF:
        raise HTTPException(413, 'O arquivo precisa ter até 15 MB.')
    if b'%PDF-' not in pdf[:1024] and pdf[:3] != b'\xff\xd8\xff' and pdf[:8] != b'\x89PNG\r\n\x1a\n':
        raise HTTPException(400, 'Envie o extrato em PDF, JPG ou PNG.')
    lido = await _ler(req.app, pdf, str((await req.form()).get('senha') or '')[:100])
    if lido.get('erro') == 'senha':
        raise HTTPException(422, 'Este PDF tem senha. Digite a senha e envie de novo.')
    b = req.app.state.banco
    if 'erro' in lido:
        await b.execute("INSERT INTO leituras (banco, situacao, detalhe) VALUES ('', 'recusado', $1)", lido['erro'] + (f" ({lido['tecnico']})" if lido.get('tecnico') else ''))
        raise HTTPException(422, lido['erro'])
    await b.execute('INSERT INTO leituras (banco, situacao, detalhe) VALUES ($1, $2, $3)', lido['conta']['banco'], lido['resumo']['situacao'], ' '.join(x for x in (lido['conta'].get('tipo'), lido.get('imagens') and 'digitalizado') if x))
    nome = re.sub(r'[\x00-\x1f/\\]', '', arquivo.filename or 'extrato.pdf')[-120:]
    return await _guardar(req, res, eu, nome, lido)


@app.post('/api/exemplo')
async def exemplo(req: Request, res: Response, eu: Talvez):
    _limitar(req, 'exemplo', 20)
    lido = await _ler(req.app, (paginas.TELA / 'extrato-exemplo.pdf').read_bytes(), '')
    return await _guardar(req, res, eu, 'extrato-exemplo.pdf', lido, True)


async def _extrato(req, eu, ident):
    e = await req.app.state.banco.fetchrow('SELECT * FROM extratos WHERE id = $1 AND ((cliente IS NULL AND visitante = $2) OR cliente = $3)', _uuid(ident), _visitante(req), eu['id'] if eu else None)
    if not e:
        raise HTTPException(404, 'Extrato não encontrado. Ele pode ter passado dos 7 dias, ou você precisa entrar na sua conta.')
    return e


VISIVEL = '((cliente IS NULL AND visitante = $1) OR cliente = $2)'


@app.get('/api/extratos')
async def listar(req: Request, eu: Talvez):
    b, r = req.app.state.banco, []
    for e in await b.fetch(f'SELECT id, nome, conta, itens, liberado, exemplo FROM extratos WHERE {VISIVEL} AND NOT exemplo ORDER BY criado DESC LIMIT 60', _visitante(req), eu['id'] if eu else None):
        datas, c = [i['data'] for i in e['itens'] if i['t'] == 'l'], leitor.conferir(e['itens'])
        r.append({'id': e['id'], 'nome': e['nome'], 'banco': leitor.BANCOS.get(e['conta'].get('banco'), ('',))[0], 'de': min(datas), 'ate': max(datas), 'lancamentos': c['lancamentos'], 'cobertos': c['cobertos'], 'erros': len(c['erros']), 'situacao': c['situacao'], 'liberado': e['liberado'], 'fatura': e['conta'].get('tipo') == 'fatura'})
    return {'extratos': r, 'logado': bool(eu), 'creditos': eu['creditos'] if eu else 0}


@app.get('/api/extratos.zip')
async def baixar_todos(req: Request, eu: Talvez):
    _limitar(req, 'zip', 30)
    lista = await req.app.state.banco.fetch(f'SELECT nome, conta, itens FROM extratos WHERE {VISIVEL} AND liberado AND NOT exemplo ORDER BY criado LIMIT 60', _visitante(req), eu['id'] if eu else None)
    if not lista:
        raise HTTPException(404, 'Nenhum extrato liberado para baixar.')
    return Response(await asyncio.to_thread(_pacote, lista, dt.datetime.now(ZoneInfo('America/Sao_Paulo'))), media_type='application/zip', headers=_anexo('extratos.zip'))


def _pacote(lista, agora):
    saiu, vistos = io.BytesIO(), Counter()
    with zipfile.ZipFile(saiu, 'w', zipfile.ZIP_DEFLATED) as z:
        for e in lista:
            nome = _sem_ponta(e['nome']) or 'extrato'
            vistos[nome.lower()] += 1
            if vistos[nome.lower()] > 1:
                nome += f" ({vistos[nome.lower()]})"
            r = leitor.conferir(e['itens'])
            z.writestr(f'OFX/{nome}.ofx', saida.ofx(e['conta'], e['itens'], r['final'], agora))
            z.writestr(f'Excel/{nome}.xlsx', saida.excel(e['conta'], e['itens'], r))
    return saiu.getvalue()


def _sem_ponta(nome):
    return re.sub(r'\.(pdf|jpe?g|png)$', '', nome, flags=re.I)


@app.get('/api/extratos/{ident}')
async def ver_extrato(ident: str, req: Request, eu: Talvez):
    e = await _extrato(req, eu, ident)
    return {'id': e['id'], 'marca': _marca(e), 'nome': e['nome'], 'conta': e['conta'], 'itens': e['itens'], 'resumo': leitor.conferir(e['itens']), 'liberado': e['liberado'], 'exemplo': e['exemplo'], 'imagem': e['imagem'],
            'ate': e['criado'] + dt.timedelta(days=GUARDA), 'logado': bool(eu), 'creditos': eu['creditos'] if eu else 0, 'bancos': {k: v[0] for k, v in leitor.BANCOS.items()}}


def _marca(e):
    """Muda quando os lançamentos mudam: evita que uma aba antiga apague a correção de outra."""
    return hashlib.sha256(json.dumps(json.loads(banco._texto_json([e['itens'], e['conta']])), sort_keys=True).encode()).hexdigest()[:16]


def _mesmo(antes, depois):
    """Depois de liberado, dá para corrigir linhas, mas não para trocar por outro extrato."""
    a, b = (Counter(abs(i['valor']) for i in x if i['t'] == 'l') for x in (antes, depois))
    n = sum(a.values())
    return sum((a & b).values()) >= .7 * n and sum(b.values()) <= 1.3 * n + 3


def _itens(v):
    if not isinstance(v, list) or not 0 < len(v) <= leitor.MAX_LINHAS:
        raise HTTPException(400, 'Lista de lançamentos inválida.')
    r = []
    for i in v:
        try:
            tipo, valor, data = i['t'], i['valor'], dt.date.fromisoformat(i['data']).isoformat()
            certo = tipo in ('l', 's') and type(valor) is int and abs(valor) < 10**13 and (i.get('saldo') is None or type(i['saldo']) is int and abs(i['saldo']) < 10**15)
        except (TypeError, KeyError, ValueError, AttributeError) as e:
            raise HTTPException(400, 'Confira as datas e os valores.') from e
        if not certo or (tipo == 'l' and not valor):
            raise HTTPException(400, 'Confira as datas e os valores.')
        r.append({'t': tipo, 'data': data, 'desc': _texto(i, 'desc', 200) or 'Lançamento', 'valor': valor, **({'doc': _texto(i, 'doc', 40)} if tipo == 'l' else {}),
                  **({'saldo': i['saldo']} if i.get('saldo') is not None else {})})
    if not any(i['t'] == 'l' for i in r):
        raise HTTPException(400, 'O extrato precisa ter pelo menos um lançamento.')
    return r


@app.put('/api/extratos/{ident}')
async def salvar_extrato(ident: str, req: Request, eu: Talvez):
    e, d = await _extrato(req, eu, ident), await _dados(req, 4_000_000)
    itens, c = _itens(d.get('itens')), d.get('conta') if isinstance(d.get('conta'), dict) else {}
    conta = {'banco': c.get('banco') if c.get('banco') in leitor.BANCOS else re.sub(r'\D', '', _texto(c, 'banco', 3)), 'agencia': _texto(c, 'agencia', 20), 'conta': _texto(c, 'conta', 22)}
    if e['conta'].get('tipo'):
        conta['tipo'] = e['conta']['tipo']
    if d.get('marca') and not e['exemplo'] and d['marca'] != _marca(e):
        raise HTTPException(409, 'Este extrato mudou em outra aba ou aparelho. Recarregue a página antes de editar.')
    if e['original'] and not _mesmo(e['original'], itens):
        raise HTTPException(409, 'Este arquivo já foi liberado e a mudança troca quase todo o extrato. Para outro extrato, envie o PDF dele.')
    if not e['exemplo']:  # o exemplo sai de graça: a edição é só demonstração e não muda o arquivo
        await req.app.state.banco.execute('UPDATE extratos SET itens = $2, conta = $3 WHERE id = $1', e['id'], itens, conta)
    return {'resumo': leitor.conferir(itens), 'marca': _marca(e if e['exemplo'] else {'itens': itens, 'conta': conta})}


@app.delete('/api/extratos/{ident}')
async def apagar_extrato(ident: str, req: Request, eu: Talvez):
    await req.app.state.banco.execute('DELETE FROM extratos WHERE id = $1', (await _extrato(req, eu, ident))['id'])
    return {'ok': True}


async def _liberar(req, eu, ids):
    achados = [(await _extrato(req, eu, i))['id'] for i in ids]
    async with req.app.state.banco.acquire() as c, c.transaction():
        # Os 7 dias para baixar contam da liberação. Quem chega primeiro muda a linha; um segundo clique não gasta outro crédito.
        n = len(await c.fetch('UPDATE extratos SET liberado = true, original = itens, criado = now(), cliente = $2 WHERE id = ANY($1) AND NOT liberado RETURNING 1', achados, eu['id']))
        # Ou libera todos os escolhidos, ou nenhum.
        if n and not await c.fetchval('UPDATE clientes SET creditos = creditos - $2 WHERE id = $1 AND creditos >= $2 RETURNING 1', eu['id'], n):
            raise HTTPException(402, 'Você não tem extratos disponíveis. Compre um para baixar.' if n == 1 else f'Faltam extratos no seu saldo para liberar os {n}. Escolha menos ou compre mais.')
    return {'ok': True, 'liberados': n}


@app.post('/api/extratos/{ident}/liberar')
async def liberar_extrato(ident: str, req: Request, eu: Cliente):
    return await _liberar(req, eu, [ident])


@app.post('/api/liberar')
async def liberar_varios(req: Request, eu: Cliente):
    ids = (await _dados(req)).get('ids')
    if not isinstance(ids, list) or not 0 < len(ids) <= 60 or not all(isinstance(i, str) for i in ids):
        raise HTTPException(400, 'Escolha os extratos.')
    return await _liberar(req, eu, ids)


@app.get('/api/extratos/{ident}/extrato.{formato}')
async def baixar(ident: str, formato: str, req: Request, eu: Talvez):
    e = await _extrato(req, eu, ident)
    if formato not in ('ofx', 'csv', 'xlsx'):
        raise HTTPException(404, 'Formato não disponível.')
    if not e['liberado']:
        raise HTTPException(402, 'Libere este extrato para baixar.')
    nome = _sem_ponta(e['nome'])
    if formato == 'xlsx':
        return Response(await asyncio.to_thread(saida.excel, e['conta'], e['itens'], leitor.conferir(e['itens'])), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', headers=_anexo(nome + '.xlsx'))
    if formato == 'csv':
        return Response(saida.planilha(e['itens']), media_type='text/csv; charset=utf-8', headers=_anexo(nome + '.csv'))
    agora = dt.datetime.now(ZoneInfo('America/Sao_Paulo'))
    return Response(saida.ofx(e['conta'], e['itens'], leitor.conferir(e['itens'])['final'], agora), media_type='application/x-ofx', headers=_anexo(nome + '.ofx'))


# Compra

@app.get('/api/estado')
async def estado(req: Request, eu: Cliente):
    b = req.app.state.banco
    return {'nome': eu['nome'], 'email': eu['email'], 'creditos': eu['creditos'], 'admin': eu['id'] == banco.ADMIN, 'teste': eu['teste'], 'modo': pagamento.MODO,
            'pacotes': [{'id': k, 'nome': v[0], 'centavos': v[2]} for k, v in PACOTES.items()],
            'pedidos': [dict(p) for p in await b.fetch("SELECT id, pacote, creditos, centavos, situacao, link, criado FROM pedidos WHERE cliente = $1 ORDER BY criado DESC LIMIT 20", eu['id'])],
            'extratos': [dict(e) for e in await b.fetch('SELECT id, nome, liberado, exemplo, criado FROM extratos WHERE cliente = $1 ORDER BY criado DESC LIMIT 100', eu['id'])]}


def _documento_valido(n):
    if len(n) == 11 and n != n[0] * 11:
        pesos = [range(10, 1, -1), range(11, 1, -1)]
    elif len(n) == 14 and n != n[0] * 14:
        pesos = [[5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]]
    else:
        return False
    for p in pesos:
        resto = sum(int(a) * b for a, b in zip(n, p)) % 11
        if int(n[len(p)]) != (0 if resto < 2 else 11 - resto):
            return False
    return True


@app.post('/api/comprar')
async def comprar(req: Request, eu: Cliente):
    _limitar(req, 'comprar', 15)
    d = await _dados(req)
    pacote = d.get('pacote')
    if pacote not in PACOTES:
        raise HTTPException(400, 'Escolha um pacote.')
    async with _travas.setdefault(eu['id'], asyncio.Lock()):  # duas abas não criam duas cobranças
        return await _comprar(req, eu, pacote, d)


async def _comprar(req, eu, pacote, d):
    b = req.app.state.banco
    real = pagamento.MODO == 'asaas' and not eu['teste']
    aberto = await b.fetchrow("SELECT * FROM pedidos WHERE cliente = $1 AND situacao = 'pendente' ORDER BY criado DESC LIMIT 1", eu['id'])
    if aberto and aberto['pacote'] == pacote and (aberto['link'] or not real):
        return {'id': aberto['id'], 'link': aberto['link']}
    if aberto:
        await _desistir(b, aberto)
    documento = re.sub(r'\D', '', _texto(d, 'documento', 30))
    if real and not _documento_valido(documento):
        raise HTTPException(400, 'Confira o CPF ou o CNPJ de quem vai pagar.')
    ident, externo, link = uuid.uuid4(), None, None
    if real:
        try:
            externo, link = await pagamento.criar(eu, ident, pacote, documento)
        except (httpx.HTTPError, RuntimeError, KeyError) as e:
            log.error('cobrança falhou: %s', e)
            raise HTTPException(502, 'O meio de pagamento não respondeu. Tente de novo em alguns minutos.') from e
    _, creditos, centavos = PACOTES[pacote]
    await b.execute('INSERT INTO pedidos (id, cliente, pacote, creditos, centavos, modo, externo, link) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)',
                    ident, eu['id'], pacote, creditos, centavos, 'teste' if eu['teste'] else 'asaas' if real else 'manual', externo, link)
    avisar(req.app, 'pedido', pedido=str(ident))
    return {'id': str(ident), 'link': link}


async def _pagar(app, ident):
    async with app.state.banco.acquire() as c, c.transaction():
        # Pago depois de cancelado também vale: o dinheiro entrou.
        p = await c.fetchrow("UPDATE pedidos SET situacao = 'pago', pago = now() WHERE id = $1 AND situacao IN ('pendente', 'cancelado') RETURNING *", ident)
        if p:
            await c.execute('UPDATE clientes SET creditos = creditos + $2 WHERE id = $1', p['cliente'], p['creditos'])
    if p:
        avisar(app, 'pagamento', pedido=str(ident))
    return bool(p)


async def _estornar(b, ident):
    async with b.acquire() as c, c.transaction():
        p = await c.fetchrow("UPDATE pedidos SET situacao = 'estornado' WHERE id = $1 AND situacao = 'pago' RETURNING *", ident)
        if p:
            await c.execute('UPDATE clientes SET creditos = greatest(creditos - $2, 0) WHERE id = $1', p['cliente'], p['creditos'])
    return bool(p)


async def _pedido(req, eu, ident):
    p = await req.app.state.banco.fetchrow("SELECT * FROM pedidos WHERE id = $1 AND cliente = $2 AND situacao = 'pendente'", _uuid(ident), eu['id'])
    if not p:
        raise HTTPException(404, 'Não há pedido aguardando pagamento.')
    return p


@app.post('/api/pedidos/{ident}/cancelar')
async def cancelar(ident: str, req: Request, eu: Cliente):
    await _desistir(req.app.state.banco, await _pedido(req, eu, ident))
    return {'ok': True}


@app.post('/api/pedidos/{ident}/simular')
async def simular(ident: str, req: Request, eu: Cliente):
    if not eu['teste']:
        raise HTTPException(403, 'Só contas de teste podem simular pagamento.')
    await _pagar(req.app, (await _pedido(req, eu, ident))['id'])
    return {'ok': True}


@app.post('/webhook/asaas')
async def webhook(req: Request):
    if pagamento.MODO != 'asaas' or not hmac.compare_digest(req.headers.get('asaas-access-token', '').encode(), os.environ.get('ASAAS_WEBHOOK_TOKEN', '').encode()):
        raise HTTPException(403, 'Pedido recusado.')
    d, b = await _dados(req), req.app.state.banco
    p, evento = d.get('payment') or {}, d.get('event')
    ident = await b.fetchval('SELECT id FROM pedidos WHERE externo = $1', str(p.get('id') or ''))
    if ident and evento in pagamento.PAGO:
        await _pagar(req.app, ident)
    elif ident and evento in pagamento.DESFEITO:
        await _estornar(b, ident)
    elif ident and evento == 'PAYMENT_OVERDUE':
        avisar(req.app, 'atraso', pedido=str(ident))
    await b.execute("INSERT INTO eventos (tipo, dados) VALUES ('asaas', $1)", {'evento': evento, 'cobranca': p.get('id'), 'conhecida': bool(ident)})
    return {'ok': True}


# Contatos, visitas e rotinas de venda

@app.post('/api/contato')
async def contato(req: Request):
    _limitar(req, 'contato', 6)
    d = await _dados(req)
    nome, meio = _texto(d, 'nome', 120), _texto(d, 'contato', 200)
    if not nome or len(meio) < 6:
        raise HTTPException(400, 'Informe seu nome e um e-mail ou WhatsApp.')
    if d.get('site'):  # campo invisível, só robôs preenchem
        return {'ok': True}
    ident = await req.app.state.banco.fetchval('INSERT INTO contatos (nome, contato, mensagem, origem) VALUES ($1, $2, $3, $4) RETURNING id',
                                               nome, meio, _texto(d, 'mensagem', 3000), _texto(d, 'origem', 60))
    avisar(req.app, 'contato', contato=ident)
    return {'ok': True}


@app.post('/api/visita')
async def visita(req: Request):
    _limitar(req, 'visita', 200)
    d = await _dados(req)
    pagina, origem = _texto(d, 'pagina', 80), re.sub(r'[^a-z0-9._-]', '', _texto(d, 'origem', 60).lower())
    if pagina in paginas.ENDERECOS:
        await req.app.state.banco.execute('INSERT INTO visitas (dia, pagina, origem) VALUES ($1, $2, $3) ON CONFLICT (dia, pagina, origem) DO UPDATE SET n = visitas.n + 1',
                                          pagamento.hoje(), pagina, origem or 'direto')
    return {'ok': True}


MENSAGENS = {
    'contato': ('Responder contato', 'Olá, {nome}. Recebi sua mensagem pelo site do Extrato em OFX. Como posso ajudar?'),
    'pedido': ('Enviar o Pix e liberar', 'Olá, {nome}. Recebi seu pedido de {pacote} no Extrato em OFX, por {valor}. Envio os dados do Pix e libero assim que o pagamento entrar.'),
    'pagamento': ('Confirmar o pagamento', 'Olá, {nome}. Pagamento confirmado: {pacote} já está disponível na sua conta. Se o arquivo não importar no seu sistema, responda aqui que eu ajusto ou devolvo o valor.'),
    'atraso': ('Recuperar pagamento', 'Olá, {nome}. O pedido de {pacote} ficou em aberto. Seu extrato fica guardado por 7 dias. Quer que eu reenvie a fatura?'),
    'parado': ('Ajudar quem leu e não baixou', 'Olá, {nome}. Vi que você leu um extrato no Extrato em OFX e não baixou o arquivo. Algum lançamento saiu errado? Se me disser o banco, eu ajusto a leitura.'),
}


async def _tarefa(b, chave, tipo, nome, contato, **extra):
    titulo, texto = MENSAGENS[tipo]
    await b.execute('INSERT INTO tarefas (chave, titulo, contato, texto) VALUES ($1, $2, $3, $4) ON CONFLICT DO NOTHING', chave, titulo, contato, texto.format(nome=nome.split(' ')[0], **extra))


async def _tarefa_pedido(b, tipo, ident):
    p = await b.fetchrow('SELECT p.*, c.nome, c.email, c.telefone FROM pedidos p JOIN clientes c ON c.id = p.cliente WHERE p.id = $1 AND NOT c.teste', ident)
    if p and not (tipo == 'pedido' and p['modo'] == 'asaas'):
        await _tarefa(b, f'{tipo}-{ident}', tipo, p['nome'], ' | '.join(v for v in (p['telefone'], p['email']) if v), pacote=PACOTES[p['pacote']][0], valor=f"R$ {p['centavos'] / 100:.2f}".replace('.', ','))


@app.post('/interno/evento', dependencies=[Depends(interno)])
async def evento(req: Request):
    d, b = await _dados(req), req.app.state.banco
    tipo = d.get('evento')
    if tipo == 'contato':
        c = await b.fetchrow('SELECT * FROM contatos WHERE id = $1 AND NOT teste', int(d['contato']))
        if c:
            await _tarefa(b, f"contato-{c['id']}", tipo, c['nome'], c['contato'])
    elif tipo in ('pedido', 'pagamento', 'atraso'):
        await _tarefa_pedido(b, tipo, _uuid(d.get('pedido')))
    elif tipo != 'cadastro':
        raise HTTPException(400, 'Evento desconhecido.')
    return {'ok': True}


@app.post('/interno/rotina', dependencies=[Depends(interno)])
async def rotina(req: Request):
    """Chamada todo dia pelo n8n: encontra pedido em aberto e quem leu um extrato e não baixou."""
    b = req.app.state.banco
    antes = await b.fetchval('SELECT count(*) FROM tarefas')
    for p in await b.fetch("SELECT id FROM pedidos WHERE situacao = 'pendente' AND criado BETWEEN now() - interval '10 days' AND now() - interval '1 day'"):
        await _tarefa_pedido(b, 'atraso', p['id'])
    for c in await b.fetch("SELECT DISTINCT c.* FROM clientes c JOIN extratos e ON e.cliente = c.id WHERE NOT c.teste AND NOT e.exemplo AND e.criado < now() - interval '1 day'"
                           ' AND NOT EXISTS (SELECT 1 FROM extratos x WHERE x.cliente = c.id AND x.liberado AND NOT x.exemplo) AND NOT EXISTS (SELECT 1 FROM pedidos p WHERE p.cliente = c.id)'):
        await _tarefa(b, f"parado-{c['id']}", 'parado', c['nome'], ' | '.join(v for v in (c['telefone'], c['email']) if v))
    novas = await b.fetchval('SELECT count(*) FROM tarefas') - antes
    # Contato resolvido e tarefa feita saem depois de seis meses.
    await b.execute("DELETE FROM contatos WHERE resolvido AND criado < now() - interval '180 days'")
    await b.execute("DELETE FROM tarefas WHERE feita AND criado < now() - interval '180 days'")
    return {'novas': novas}


@app.post('/interno/erro', dependencies=[Depends(interno)])
async def erro_n8n(req: Request):
    await req.app.state.banco.execute("INSERT INTO eventos (tipo, dados) VALUES ('erro_n8n', $1)", await _dados(req))
    return {'ok': True}


@app.get('/api/admin', dependencies=[Depends(administrador)])
async def admin(req: Request):
    b = req.app.state.banco
    n, linhas = b.fetchval, lambda r: [dict(i) for i in r]
    real = "FROM pedidos WHERE situacao = 'pago' AND modo <> 'teste'"
    return {'numeros': {
        'visitas': await n('SELECT coalesce(sum(n), 0) FROM visitas'), 'leituras': await n('SELECT count(*) FROM leituras WHERE NOT exemplo'),
        'cadastros': await n('SELECT count(*) FROM clientes WHERE NOT teste'), 'pedidos': await n("SELECT count(*) FROM pedidos WHERE modo <> 'teste'"),
        'vendas': await n('SELECT count(*) ' + real), 'receita': await n('SELECT coalesce(sum(centavos), 0) ' + real), 'custo': int(os.environ.get('CUSTO_CENTAVOS', '0'))},
        'origens': linhas(await b.fetch('SELECT origem, pagina, sum(n)::int AS n FROM visitas GROUP BY 1, 2 ORDER BY 3 DESC LIMIT 20')),
        'leituras': linhas(await b.fetch('SELECT banco, situacao, detalhe, count(*)::int AS n FROM leituras WHERE NOT exemplo GROUP BY 1, 2, 3 ORDER BY 4 DESC LIMIT 30')),
        'pedidos': linhas(await b.fetch("SELECT p.id, p.pacote, p.centavos, p.modo, p.situacao, p.criado, c.nome, c.email, c.telefone FROM pedidos p JOIN clientes c ON c.id = p.cliente WHERE p.situacao IN ('pendente', 'pago') ORDER BY p.criado DESC LIMIT 100")),
        'tarefas': linhas(await b.fetch('SELECT id, titulo, contato, texto, criado FROM tarefas WHERE NOT feita ORDER BY criado DESC LIMIT 100')),
        'contatos': linhas(await b.fetch('SELECT id, nome, contato, mensagem, origem, criado FROM contatos WHERE NOT resolvido ORDER BY criado DESC LIMIT 100')),
        'clientes': linhas(await b.fetch('SELECT id, nome, email, telefone, creditos, teste, criado FROM clientes WHERE id <> $1 ORDER BY criado DESC LIMIT 200', banco.ADMIN))}


@app.post('/api/admin/pedido', dependencies=[Depends(administrador)])
async def resolver_pedido(req: Request):
    """Registra um Pix recebido por fora, ou uma devolução já feita."""
    d = await _dados(req)
    ident = _uuid(d.get('pedido'))
    feito = await _pagar(req.app, ident) if d.get('acao') == 'pago' else await _estornar(req.app.state.banco, ident) if d.get('acao') == 'estornado' else False
    if not feito:
        raise HTTPException(409, 'Este pedido não aceita essa mudança.')
    return {'ok': True}


@app.post('/api/admin/senha', dependencies=[Depends(administrador)])
async def senha_provisoria(req: Request):
    """Sem envio de e-mail configurado, o administrador gera uma senha provisória e a entrega ao cliente."""
    cliente, nova = _uuid((await _dados(req)).get('cliente')), secrets.token_urlsafe(12)
    if cliente == banco.ADMIN or not await req.app.state.banco.fetchval('UPDATE clientes SET senha = $2, versao = versao + 1 WHERE id = $1 RETURNING 1', cliente, await asyncio.to_thread(banco.embaralhar, nova)):
        raise HTTPException(404, 'Cliente não encontrado.')
    return {'senha': nova}


@app.post('/api/admin/teste', dependencies=[Depends(administrador)])
async def marcar_teste(req: Request):
    d = await _dados(req)
    await req.app.state.banco.execute('UPDATE clientes SET teste = $2 WHERE id = $1 AND id <> $3', _uuid(d.get('cliente')), d.get('teste') is True, banco.ADMIN)
    if d.get('teste') is True:
        await req.app.state.banco.execute('UPDATE tarefas SET feita = true' + DO_CLIENTE, str(_uuid(d.get('cliente'))))
    return {'ok': True}


@app.post('/api/admin/feito', dependencies=[Depends(administrador)])
async def feito(req: Request):
    d = await _dados(req)
    q = {'tarefa': 'UPDATE tarefas SET feita = true WHERE id = $1', 'contato': 'UPDATE contatos SET resolvido = true WHERE id = $1', 'contato-teste': 'UPDATE contatos SET teste = true, resolvido = true WHERE id = $1'}.get(d.get('tipo'))
    if not q or not isinstance(d.get('id'), int):
        raise HTTPException(400, 'Pedido inválido.')
    await req.app.state.banco.execute(q, d['id'])
    return {'ok': True}


app.include_router(paginas.rotas)
