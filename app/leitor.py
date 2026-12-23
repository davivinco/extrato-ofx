"""Lê um extrato bancário em PDF e devolve os lançamentos com a conferência de saldo.
Uso isolado: python -m app.leitor, com a senha na primeira linha da entrada e o PDF em seguida."""
import datetime as dt
import itertools
import json
import re
import sys
import time
import unicodedata
from collections import Counter

MAX_PAGINAS, MAX_IMAGENS, MAX_LINHAS = 150, 20, 8000
BANCOS = {'001': ('Banco do Brasil', r'banco do brasil|\bbb rf\b|sisbb|bb\.com\.br'), '104': ('Caixa', r'govconta|caixa economica|cartoes caixa|\bcaixa\b.*sac'), '341': ('Itaú', r'\bitau(card)?\b'),
          '237': ('Bradesco', r'bradesco|invest facil'), '033': ('Santander', r'santander|contamax'), '260': ('Nubank', r'nu pagamentos|nubank'), '077': ('Inter', r'banco inter\b'),
          '756': ('Sicoob', r'sicoob|\bsisbr\b'), '748': ('Sicredi', r'sicredi'), '336': ('C6 Bank', r'c6 ?bank|banco c6'), '208': ('BTG Pactual', r'btg pactual'), '290': ('PagBank', r'pagseguro|pagbank'),
          '323': ('Mercado Pago', r'mercado ?pago'), '197': ('Stone', r'stone instituicao|stone pagamentos'), '403': ('Cora', r'cora sociedade|\bcora scd\b'), '041': ('Banrisul', r'banrisul'),
          '422': ('Safra', r'banco safra'), '070': ('BRB', r'banco de brasilia|\bbrb\b'), '004': ('Banco do Nordeste', r'banco do nordeste')}
MESES = {m: i for i, m in enumerate('jan fev mar abr mai jun jul ago set out nov dez'.split(), 1)}
_M = r'(jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)[a-z]*\.?'
_SEM = r'^(?:(?:\S{1,2} )?(?:segunda|terca|quarta|quinta|sexta|sabado|domingo)(?:-feira)?,? )?'
FORMATOS = {'completa': re.compile(r'^(\d{2})[/.-](\d{2})[/.-](20\d{2})\b'), 'curta': re.compile(r'^(\d{2})/(\d{2})/(\d{2})\b(?!\d)'),
            'extenso': re.compile(_SEM + r'(\d{1,2}) ?(?:de |/)?' + _M + r'(?: ?(?:de |/)? ?(20\d{2}))?\b'), 'dia': re.compile(r'^(\d{2})/(\d{2})\b(?!/)')}
VALOR = re.compile(r'(?<![\d.,/])([-+(] ?)?(?:R\$ ?)?([-+] ?)?(\d{1,3}(?:\.\d{3})+|\d+),(\d{2})(?!\d|,|%)( ?[-+)](?!\S)| ?[CD](?![A-Za-z]))?')
SALDO = re.compile(r'^\W*s ?a ?l ?d ?o\b(?! (?:aplic|em invest|de invest|bloq|disponivel para|disponivel de|provis|minimo|medio|devedor de))')
CONHECIDO = re.compile(r'^\W*s ?a ?l ?d ?o(?: em conta(?: corrente)?)?\W*(?:$|\d|anterior|inicial|final|atual|total|do dia|dia\b|em \d|do periodo|disponivel|parcial|conta corrente|contabil)')
FIM = re.compile(r'entenda a composicao|saldo em investimentos|bloqueio dia|central de atendimento|ouvidoria|^sac\b|resumo do|^totais|^total\b|posicao em:|saldos por periodo|saldo por transacao')
# Encerram a tabela, mas também aparecem em lançamentos de verdade, como "juros cheque especial 12,00-".
TALVEZ = re.compile(r'limite de credito|limite contratado|cheque especial|taxa de juros')
CUSTO = re.compile(r'^\W*(juros|iof|tar\b|tarifa|encargos?|multa|mora|cobranca|deb|pag|enc\b)')
FUTURO = re.compile(r'^(lancamentos futuros|saidas futuras|entradas futuras|debitos futuros|agendamentos)')


class ErroLeitura(Exception):
    pass


def simples(t):
    return ''.join(c for c in unicodedata.normalize('NFD', t) if not unicodedata.combining(c)).lower()


def _palavras(pagina):
    """Palavras com posição, contadas do alto da página como ela é vista."""
    from pypdfium2 import raw
    camada = pagina.get_textpage()
    x0, base, x1, topo = pagina.get_mediabox()
    giro, letras = pagina.get_rotation(), []
    r = raw.FS_RECTF()
    for i in range(camada.count_chars()):
        c = chr(raw.FPDFText_GetUnicode(camada, i))
        if c.isspace() or c in '\x00\ufffe\ufeff' or '\ue000' <= c <= '\uf8ff' or not raw.FPDFText_GetLooseCharBox(camada, i, r):
            letras.append(None)
            continue
        e, d, b, t = r.left, r.right, min(r.top, r.bottom), max(r.top, r.bottom)
        caixa = {0: (e, topo - t, d, topo - b), 90: (b, e, t, d), 180: (x1 - d, b, x1 - e, t), 270: (topo - t, x1 - d, topo - b, x1 - e)}[giro]
        letras.append((c, *caixa, round(raw.FPDFText_GetCharAngle(camada, i), 1)))
    camada.close()
    angulos = Counter(x[5] for x in letras if x)
    if not angulos:
        return []
    certo, palavras, atual = angulos.most_common(1)[0][0], [], None
    for x in letras:
        if x is None or x[5] != certo:
            atual = None
            continue
        c, e0, t0, d0, b0, _ = x
        if atual and -.4 * atual['alto'] < e0 - atual['x1'] < max(.8, .13 * atual['alto']) and abs(t0 + b0 - atual['top'] - atual['bottom']) < atual['alto']:
            atual.update(text=atual['text'] + c, x1=max(atual['x1'], d0), top=min(atual['top'], t0), bottom=max(atual['bottom'], b0))
        else:
            atual = {'text': c, 'x0': e0, 'x1': d0, 'top': t0, 'bottom': b0, 'alto': max(b0 - t0, 5)}
            palavras.append(atual)
        atual['alto'] = max(atual['alto'], b0 - t0)
    return palavras


def _linhas(pagina, palavras=None):
    """Junta as palavras em linhas e guarda a posição de cada trecho."""
    grupos = []
    for w in sorted(_palavras(pagina) if palavras is None else palavras, key=lambda w: (w['top'] + w['bottom']) / 2):
        meio = (w['top'] + w['bottom']) / 2
        for g in grupos[-3:]:
            if abs(meio - g[0]) <= max(1.5, min(w['alto'], g[2]) * .4):
                g[1].append(w)
                g[2] = max(g[2], w['alto'])
                break
        else:
            grupos.append([meio, [w], w['alto']])
    for _, g, _ in grupos:
        g.sort(key=lambda w: w['x0'])
        texto, pos = '', []
        for w in g:
            if texto:
                texto += ' '
                pos.append(w['x0'])
            t = re.sub('[–−\u00ad]', '-', w['text'])
            passo = (w['x1'] - w['x0']) / max(len(t), 1)
            pos += [w['x0'] + passo * (i + .5) for i in range(len(t))]
            texto += t
        yield texto, pos


def _cabecalho(texto, pos):
    """Centro das colunas de valor, quando a linha é o cabeçalho da tabela."""
    s = simples(texto)
    if len(s) != len(texto) or VALOR.search(texto) or len(s) > 160:
        return None
    if not re.search(r'\b(data|dt\.?|dia)\b', s) and not re.search(r'historico|lancamento|descricao', s):
        return None
    col = {}
    for nome, padrao in (('credito', r'credito|entrada'), ('debito', r'debito|saida'), ('saldo', r'\bsaldo'), ('valor', r'\bvalor')):
        if m := re.search(padrao, s):
            col[nome] = (pos[m.start()] + pos[m.end() - 1]) / 2
    return col if len(col) >= 1 and ('valor' in col or 'credito' in col or 'saldo' in col) else None


def _numero(m):
    n = int(m[3].replace('.', '') + m[4])
    # O que vem depois do número manda: em "JOAO - 100,00 C" o traço só separa o nome.
    marca = (m[5] or '').strip() or ((m[1] or '') + (m[2] or '')).strip()
    if re.search(r'[-()D]', marca):
        return -n, True
    return n, bool(re.search(r'[+C]', marca))


def _data(m, tipo, periodo):
    try:
        d, mes = int(m[1]), int(m[2]) if m[2].isdigit() else MESES[m[2]]
        ano = m[3] if tipo != 'dia' else None
        if ano:
            return dt.date(int(ano) + (2000 if len(ano) == 2 else 0), mes, d)
        ini, fim = periodo
        for a in range((fim + dt.timedelta(days=5)).year, ini.year - 1, -1):
            if dt.date(a, mes, d) <= fim + dt.timedelta(days=5):
                return dt.date(a, mes, d)
    except (ValueError, KeyError):
        pass
    return None


def _periodo(texto):
    datas = []
    for d, m, a in re.findall(r'\b(\d{2})/(\d{2})/(20\d{2})\b', texto):
        try:
            datas.append(dt.date(int(a), int(m), int(d)))
        except ValueError:
            pass
    if m := re.search(r'(\d{2})/(\d{2})/(20\d{2})\s*(?:a|ate|e|-|à)\s*(\d{2})/(\d{2})/(20\d{2})', simples(texto)):
        try:
            return dt.date(int(m[3]), int(m[2]), int(m[1])), dt.date(int(m[6]), int(m[5]), int(m[4]))
        except ValueError:
            pass
    # O mês do extrato, no alto da página. Data com dia, como a de emissão, não serve de mês.
    alto = re.findall(r'(?<!\d )(?<!\d de )(?<!\d/)\b' + _M + r' ?(?:de |/)? ?(20\d{2})\b', simples(texto)[:2500])
    if meses := [dt.date(int(a), MESES[m], 1) for m, a in alto]:
        return min(meses), (max(meses) + dt.timedelta(days=31)).replace(day=1) - dt.timedelta(days=1)
    if datas:  # pode ser só a data de emissão: os lançamentos vêm antes dela
        hoje = dt.date.today()
        datas = [d for d in datas if d <= hoje + dt.timedelta(days=1)] or datas
        return min(datas) - dt.timedelta(days=366), max(datas)
    anos = [int(a) for a in re.findall(r'\b20[1-4]\d\b', texto)] or [dt.date.today().year]
    return dt.date(min(anos), 1, 1), dt.date(max(anos), 12, 31)


def _limpa(t):
    t = re.sub(r'\s+', ' ', re.sub(r'(?:R\$|\(cid:\d+\))', ' ', t)).strip(' -|*')
    return t


def interpretar(linhas):
    """linhas: [(texto, posições)] na ordem do papel. Devolve os itens em ordem cronológica."""
    tudo = '\n'.join(t for t, _ in linhas)
    periodo = _periodo(tudo)
    votos = {k: 0 for k in FORMATOS}
    for t, _ in linhas:
        for k, p in FORMATOS.items():
            if p.match(simples(t.strip())):
                votos[k] += 1 + bool(VALOR.search(t))
                break
    tipo = max(votos, key=votos.get)
    if not votos[tipo]:
        raise ErroLeitura('Não encontrei datas de lançamentos neste PDF.')
    itens, col, data, sinal, solto = [], {}, None, 0, []

    def anexar():
        """Texto sem valor completa o lançamento anterior."""
        if solto and itens and itens[-1]['t'] == 'l':
            itens[-1]['desc'] = _limpa(' '.join([itens[-1]['desc'], *solto]))[:200]
        solto.clear()

    for texto, pos in linhas:
        c = _cabecalho(texto, pos)
        if c:
            col = c if len(c) >= len(col) or 'valor' in c else col
            solto.clear()
            continue
        s = simples(texto)
        if len(s) != len(texto):
            s = texto.lower()
        recuo = len(s) - len(s.lstrip())
        if FUTURO.match(s.strip()):
            break
        if m := re.search(r'total de (entradas|saidas)', s):
            anexar()
            if d := FORMATOS[tipo].match(s.strip()):
                data, sinal = _data(d, tipo, periodo) or data, 1 if m[1] == 'entradas' else -1
            elif data:
                sinal = 1 if m[1] == 'entradas' else -1
            continue
        ini, m = 0, FORMATOS[tipo].match(s[recuo:])
        if m and (nova := _data(m, tipo, periodo)):
            data, ini, dono = nova, recuo + m.end(), True
            if n := re.match(r'\s*' + FORMATOS[tipo].pattern.lstrip('^'), s[ini:]):  # segunda coluna de data
                ini += n.end()
        else:
            dono = False
        achados = [m for m in VALOR.finditer(texto) if m.start() >= ini]
        if not achados:
            resto = _limpa(texto[ini:])
            if dono:
                anexar()
                sinal = 0
            if FIM.search(s) or TALVEZ.search(s):
                anexar()
                data = None
            elif resto and data and len(resto) < 120 and not re.match(r'(pagina|pag\.?|folha) ?\d|https?:', simples(resto)) and not re.fullmatch(r'[\d/ :.-]+', resto):
                solto.append(resto)
            continue
        desc, doc = _limpa(texto[ini:achados[0].start()]), ''
        if m := re.match(r'((?:[\d./-]+ )+)(?=[^\W\d])', desc + ' '):
            doc, desc = m[1].split()[-1] if len(m[1].split()) == 1 else '', desc[m.end():].strip()
        base = simples(desc)
        if SALDO.match(base) or (not base and re.match(r'\W*saldo', s[ini:])):
            anexar()
            if CONHECIDO.match(base) and (data or 'anterior' in base or 'inicial' in base):
                v, _ = _numero(achados[-1])
                itens.append({'t': 's', 'data': data, 'desc': desc, 'valor': v})
            elif not dono:
                data = None
            continue
        if not dono and (FIM.search(s) or TALVEZ.search(s) and not (CUSTO.match(base) and any(_numero(m)[1] for m in achados))):
            anexar()
            data = None
            continue
        if not data:
            continue
        # A que coluna pertence cada número
        valor = saldo = None
        for i, m in enumerate(achados):
            n, marcado = _numero(m)
            x = (pos[m.start(3)] + pos[m.end(4) - 1]) / 2
            perto = min(col, key=lambda k: abs(col[k] - x)) if col else None
            if len(achados) > 1 and i == len(achados) - 1 and (not col or 'saldo' in col):
                perto = 'saldo'
            elif perto == 'saldo' and len(achados) == 1 and len(col) == 1:
                perto = 'valor'
            if perto == 'saldo':
                saldo = n
            elif valor is None or valor[0] == 0:
                valor = (-n if perto == 'debito' and n > 0 else n), marcado or perto in ('debito', 'credito')
        if valor is None:
            if saldo is not None and itens and not desc:  # saldo sozinho na linha
                itens.append({'t': 's', 'data': data, 'desc': 'Saldo', 'valor': saldo})
            continue
        if valor[0] == 0:
            continue
        if m := re.search(r'(?:^| )((?=[\d.\-/]*\d{3})[\d.\-/]{4,24}|\d{4,})$', desc):
            doc, desc = m[1], desc[:m.start()].strip()
        if not re.search(r'[A-Za-z]{2}', desc) and solto:
            proprio = solto.pop()
            anexar()
            desc = _limpa(f'{proprio} {desc}')
        else:
            anexar()
        n, certo = valor
        if sinal and not certo:
            n, certo = abs(n) * sinal, True
        fim = _limpa(texto[achados[-1].end():])
        if len(fim) > 2 and re.search(r'[A-Za-z]{3}', fim):
            desc = _limpa(f'{desc} {fim}')
        itens.append({'t': 'l', 'data': data, 'desc': desc[:200] or 'Lançamento', 'doc': doc, 'valor': n, 'certo': certo, **({'saldo': saldo} if saldo is not None else {})})
        if len(itens) > MAX_LINHAS:
            raise ErroLeitura('O extrato tem mais lançamentos do que o limite.')
    anexar()
    lanc = [i for i in itens if i['t'] == 'l']
    if not lanc:
        raise ErroLeitura('Não encontrei lançamentos neste PDF.')
    if lanc[0]['data'] > lanc[-1]['data']:
        itens.reverse()
    elif itens[0]['t'] == 's':
        _ordenar_saldos(itens)
    primeira = next(i['data'] for i in itens if i['data'])
    for i in itens:
        i['data'] = (i['data'] or primeira).isoformat()
    if not all([i.pop('certo') for i in lanc]):
        _acertar_sinais(itens)
    if lanc[0]['data'] == lanc[-1]['data'] and conferir(itens)['erros'] and not conferir(itens[::-1])['erros']:
        itens.reverse()  # extrato de um dia só, do mais novo para o mais antigo
    return itens


def _ordenar_saldos(itens):
    """Alguns bancos imprimem o saldo final antes dos lançamentos: no alto do dia (Inter) ou do extrato (Nubank)."""
    n = next(k for k, i in enumerate(itens) if i['t'] == 'l')
    for k in [k for k in range(n) if re.search('final|do periodo', simples(itens[k]['desc']))]:
        itens.append({**itens.pop(k), 'data': itens[-1]['data']})
        n -= 1
    dia = lambda i: i['t'] == 's' and 'do dia' in simples(i['desc'])
    if n and dia(itens[n - 1]) and not dia(itens[-1]):
        saida, guardado = [], None
        for i in itens:
            if dia(i):
                saida += [guardado] if guardado else []
                guardado = i
            else:
                saida.append(i)
        itens[:] = saida + [guardado]


def _acertar_sinais(itens):
    """Sem sinal no papel, o saldo diz o que é débito. Só inverte quando há uma única combinação possível."""
    saldo, trecho = None, []
    for i in itens:
        if i['t'] == 'l':
            trecho.append(i)
        alvo = i['valor'] if i['t'] == 's' else i.get('saldo')
        if alvo is None:
            continue
        soma = sum(x['valor'] for x in trecho)
        if saldo is not None and trecho and saldo + soma != alvo and len(trecho) <= 14:
            achou = [c for c in itertools.product((1, -1), repeat=len(trecho)) if saldo + sum(a * abs(x['valor']) for a, x in zip(c, trecho)) == alvo]
            if len(achou) == 1:
                for a, x in zip(achou[0], trecho):
                    x['valor'] = a * abs(x['valor'])
        saldo, trecho = alvo, []


def conferir(itens):
    """Refaz a conta entre os saldos impressos. Devolve o resumo e os índices dos trechos que não batem."""
    saldo = inicial = None
    trecho, erros, pontos, certos, cobertos = [], [], 0, 0, 0
    for n, i in enumerate(itens):
        if i['t'] == 'l':
            trecho.append(n)
        alvo = i['valor'] if i['t'] == 's' else i.get('saldo')
        if alvo is None:
            continue
        soma = sum(itens[k]['valor'] for k in trecho)
        if i['t'] == 's' and not trecho and re.search('anterior|inicial', simples(i['desc'])):
            inicial = alvo if inicial is None else inicial  # começo de outro extrato no mesmo PDF
        elif saldo is None:
            inicial = alvo - soma
            if i['t'] == 'l' and len(trecho) == 1:
                cobertos += 1
        elif trecho or saldo != alvo:
            pontos += 1
            if saldo + soma == alvo:
                certos += 1
                cobertos += len(trecho)
            else:
                erros.append({'linhas': trecho or [n], 'data': i['data'], 'esperado': alvo, 'calculado': saldo + soma})
        saldo, trecho = alvo, []
    lanc = [i['valor'] for i in itens if i['t'] == 'l']
    final = None if saldo is None else saldo + sum(itens[k]['valor'] for k in trecho)
    return {'lancamentos': len(lanc), 'creditos': sum(v for v in lanc if v > 0), 'debitos': sum(v for v in lanc if v < 0), 'inicial': inicial, 'final': final,
            'pontos': pontos, 'certos': certos, 'cobertos': cobertos, 'erros': erros,
            'situacao': 'diverge' if erros else 'confere' if pontos and cobertos == len(lanc) else 'parcial' if pontos else 'sem-saldo'}


def _pontos(itens):
    """Saldos na ordem: (índice do item, valor, data, se a conta fecha desde o saldo anterior)."""
    ruins = {n for e in conferir(itens)['erros'] for n in e['linhas']}
    r, ini = [], 0
    for n, i in enumerate(itens):
        alvo = i['valor'] if i['t'] == 's' else i.get('saldo')
        if alvo is not None:
            r.append((n, alvo, i['data'], not ruins & set(range(ini, n + 1))))
            ini = n + 1
    return r


def remendar(a, b):
    """Onde a conta de `a` não fecha, usa o trecho de `b` entre os mesmos dois saldos, se nele a conta fecha."""
    pa, pb, saida, ini, k = _pontos(a), _pontos(b), [], 0, 1
    while k < len(pa):
        if pa[k][3]:
            k += 1
            continue
        fim = k
        while fim + 1 < len(pa) and not pa[fim + 1][3]:
            fim += 1
        de, ate = pa[k - 1], pa[fim]
        achou = next(((p, q) for p in range(len(pb)) if pb[p][1:3] == de[1:3] for q in range(p + 1, min(p + 40, len(pb))) if pb[q][1:3] == ate[1:3] and all(x[3] for x in pb[p + 1:q + 1])), None)
        if achou:
            saida += a[ini:de[0] + 1] + b[pb[achou[0]][0] + 1:pb[achou[1]][0] + 1]
            ini = ate[0] + 1
        k = fim + 1
    return saida + a[ini:]


def _acertar_saldos(itens):
    """Se a conta fecha pulando um saldo, o erro está na leitura desse saldo, e não nos lançamentos."""
    pontos = _pontos(itens)
    for k in range(1, len(pontos) - 1):
        if pontos[k][3]:
            continue
        soma, certo = pontos[k - 1][1], {}
        for q in range(k, min(k + 12, len(pontos))):
            soma += sum(i['valor'] for i in itens[pontos[q - 1][0] + 1:pontos[q][0] + 1] if i['t'] == 'l')
            if q > k and soma == pontos[q][1]:
                for n, v in certo.items():
                    itens[n]['valor' if itens[n]['t'] == 's' else 'saldo'] = v
                return _acertar_saldos(itens)
            certo[pontos[q][0]] = soma
    return itens


def _duvidas(itens, leituras):
    """Valores que aparecem em uma das leituras e não no resultado. Só o papel resolve."""
    fecha = conferir(itens)['situacao'] == 'confere'
    tem = Counter((i['data'], abs(i['valor'])) for i in itens if i['t'] == 'l')
    fora = Counter()
    for x in leituras:
        # Onde o resultado fecha, o trecho que não fechou na outra leitura é erro dela.
        ruins = {n for e in conferir(x)['erros'] for n in e['linhas']} if fecha else ()
        fora |= Counter((i['data'], abs(i['valor'])) for n, i in enumerate(x) if i['t'] == 'l' and n not in ruins) - tem
    return [{'data': d, 'valor': v} for d, v in sorted(fora)][:30]


def conta(texto):
    s = simples(texto)
    # O nome do banco aparece no alto e no rodapé; no meio, aparece o banco de quem pagou ou recebeu.
    linhas = s.split('\n')
    pontas = '\n'.join(linhas[:15] + linhas[-12:])
    pontos = {k: 100 * len(re.findall(p, pontas)) + len(re.findall(p, s)) for k, (_, p) in BANCOS.items()}
    banco = max(pontos, key=pontos.get)
    ag = re.search(r'\bag(?:encia)?\.?:? *(\d{3,5}(?:-[\dx])?)\b', s)
    cc = re.search(r'\b(?:conta(?: corrente| referencia)?|c/c|cc):? *((?:\d{2,4}/\d{3}/)?\d[\d.]{3,}(?:-[\dx])?)', s)
    partes = cc[1].split('/') if cc else []
    if len(partes) == 3:
        return {'banco': banco if pontos[banco] else '', 'agencia': partes[0], 'conta': partes[2].lstrip('0').upper()}
    return {'banco': banco if pontos[banco] else '', 'agencia': ag[1].upper() if ag else '', 'conta': cc[1].replace('.', '').upper() if cc else ''}


def _entender(paginas):
    """Fatura de cartão tem leitor próprio. O que só parece fatura volta para o leitor de extrato."""
    from . import fatura
    linhas = [x for _, p in paginas for x in p]
    if fatura.e_fatura('\n'.join(t for t, _ in linhas)):
        try:
            itens = fatura.interpretar(paginas)
            if conferir(itens)['situacao'] != 'confere':
                # Um extrato que cita a fatura do cartão continua sendo extrato.
                try:
                    r = conferir(outro := interpretar(linhas))
                    if r['situacao'] == 'confere' and r['pontos'] > 1:
                        return outro, 'extrato'
                except ErroLeitura:
                    pass
            return itens, 'fatura'
        except ErroLeitura as e:
            try:
                return interpretar(linhas), 'extrato'
            except ErroLeitura:
                raise e from None
    return interpretar(linhas), 'extrato'


def _conta(texto, tipo):
    c = conta(texto)
    if tipo == 'fatura':
        # O arquivo leva só o fim do número do cartão, que é o que a fatura imprime.
        n = re.search(r'(?:\bfinal|[*x•.]{3,})\W{0,3}(\d{4})\b', simples(texto)) or re.search(r'\bcartao\W{0,3}(\d{4})\b', simples(texto))
        c = {'banco': c['banco'], 'agencia': '', 'conta': n[1] if n else '', 'tipo': 'fatura'}
    return c


def _imagens(dados, senha, numeros, tentativa):
    """Lê várias páginas digitalizadas ao mesmo tempo."""
    from concurrent.futures import ProcessPoolExecutor

    from . import imagem
    with ProcessPoolExecutor(min(4, len(numeros))) as grupo:
        return {n: list(_linhas(None, w)) for n, w in zip(numeros, grupo.map(imagem.da_pagina, [(dados, senha, n, tentativa) for n in numeros]))}


def _ler_imagens(dados, senha, paginas, numeros):
    """paginas: linhas de cada página, com as digitalizadas vazias. Lê estas e confere pela conta do saldo."""
    juntar = lambda lidas: [(n, lidas.get(n) or p) for n, p in paginas]
    linhas, itens, erro, leituras, inicio, tipo = [], None, None, [], time.monotonic(), 'extrato'
    peso = lambda x: (r := conferir(x))['cobertos'] - sum(len(e['linhas']) for e in r['erros']) + r['lancamentos'] / 1000
    for tentativa in (1, 2, 3):
        if tentativa > 1 and time.monotonic() - inicio > 35:
            break
        lidas = juntar(_imagens(dados, senha, numeros, tentativa))
        try:
            novos, tipo = _entender(lidas)
            novos = _acertar_saldos(novos)
        except ErroLeitura as e:
            erro = erro or e
            linhas = linhas or lidas
            continue
        leituras.append(json.loads(json.dumps(novos)))
        if not itens:
            itens, linhas = novos, lidas
        elif peso(novos) > peso(itens):
            itens, linhas = remendar(novos, itens), lidas
        else:
            itens = remendar(itens, novos)
        itens = _acertar_saldos(itens)
        # Uma linha perdida na ponta não muda a conta entre os saldos: só a segunda leitura mostra.
        if len(leituras) > 1 and conferir(itens)['situacao'] == 'confere':
            break
    if itens is None:
        raise ErroLeitura('Não consegui ler esta digitalização. Escaneie a folha reta, em 200 dpi ou mais, ou baixe o PDF no site do banco.') from erro
    return [x for _, p in linhas for x in p], itens, _duvidas(itens, leituras), tipo


def ler(dados, senha=None):
    import pypdfium2 as pdfium
    if dados[:3] == b'\xff\xd8\xff' or dados[:8] == b'\x89PNG\r\n\x1a\n':
        linhas, itens, duvidas, tipo = _ler_imagens(dados, None, [(None, [])], [None])
        return {'conta': _conta('\n'.join(t for t, _ in linhas), tipo), 'itens': itens, 'paginas': 1, 'imagens': 1, 'duvidas': duvidas}
    try:
        pdf = pdfium.PdfDocument(dados, password=senha or None)
    except pdfium.PdfiumError as e:
        raise ErroLeitura('senha' if 'password' in str(e).lower() else 'O arquivo não é um PDF válido.') from e
    paginas = len(pdf)
    if paginas > MAX_PAGINAS:
        raise ErroLeitura(f'O PDF tem {paginas} páginas. O limite é {MAX_PAGINAS}.')
    lidas, numeros = [], []
    for n, p in enumerate(pdf):
        lidas.append((n, list(_linhas(p))))
        # Folha só com desenho: digitalizada. Um carimbo ou número de página por cima não muda isso.
        if sum(len(t) for t, _ in lidas[-1][1]) < 80 and any(True for _ in p.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE], max_depth=4)):
            numeros.append(n)
        p.close()
    pdf.close()
    if len(numeros) > MAX_IMAGENS:
        raise ErroLeitura(f'O PDF tem {len(numeros)} páginas digitalizadas. O limite é {MAX_IMAGENS} por arquivo. Divida e envie em partes.')
    duvidas = []
    if numeros:
        linhas, itens, duvidas, tipo = _ler_imagens(dados, senha, lidas, numeros)
    else:
        linhas = [x for _, p in lidas for x in p]
        if not linhas:
            raise ErroLeitura('Este PDF não tem texto nem imagem que dê para ler.')
        itens, tipo = _entender(lidas)
    return {'conta': _conta('\n'.join(t for t, _ in linhas), tipo), 'itens': itens, 'paginas': paginas, 'imagens': len(numeros), 'duvidas': duvidas}


if __name__ == '__main__':
    import resource

    from app.leitor import ErroLeitura, conferir, ler  # as mesmas classes que o leitor de fatura usa
    resource.setrlimit(resource.RLIMIT_AS, (900_000_000, 900_000_000))
    senha, _, pdf = sys.stdin.buffer.read().partition(b'\n')
    try:
        saida = ler(pdf, senha.decode() or None)
        saida['resumo'] = conferir(saida['itens'])
    except ErroLeitura as e:
        saida = {'erro': str(e)}
    except Exception as e:
        saida = {'erro': 'Não consegui ler este PDF.', 'tecnico': type(e).__name__}
    print(json.dumps(saida))
