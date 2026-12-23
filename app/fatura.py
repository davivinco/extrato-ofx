"""Lê fatura de cartão de crédito. A compra sai negativa e o pagamento, positivo. A conferência é a soma contra o total impresso."""
import datetime as dt
import itertools
import re
from collections import Counter

from .leitor import _M, MAX_LINHAS, MESES, VALOR, ErroLeitura, _limpa, simples

DATA = re.compile(r'(?<![\d/.,])(?:(\d{2})/(\d{2})(?:/(20\d{2}|\d{2}))?(?![\d/])|(\d{1,2}) ?(?:de )?' + _M + r'(?: ?(?:de )?(20\d{2}))?(?![a-z]))')
TOTAL = re.compile(r'(?:total|saldo) (?:d?esta|da sua|da|dessa) fatura|valor (?:total )?(?:desta|da sua|da) fatura|total a pagar|pagamento total|^\W*total\W*(?:r\$)?\W*[\d.]+,\d\d\W*$|valor total\b')
NAO_TOTAL = re.compile(r'parcel|financ|simul|minimo|entrada|anterior|proxim|\bcet\b|\d ?x\b|credito rotativo|limite')
ANTERIOR = re.compile(r'(?:saldo|total|valor)?\W*(?:da |de )?\W*fatura anterior|saldo anterior')
# Parcelas que ainda vão vencer e simulações não são desta fatura.
PARA = re.compile(r'proximas? faturas?|faturas? (?:futuras?|seguintes?)|(?:lancamentos|parcelas) futur|parcelas? a vencer|parcelamento (?:da|de|desta) (?:sua )?fatura|simulac|opcoes de pagamento|parcele')
VOLTA = re.compile(r'^\W*(?:lancamentos|transac|despesas|extrato|detalh|compras|pagamentos|historico|movimenta)|\bdata\b.*(?:descri|estabelec|histor|moviment|lancamento)')
CABECA = re.compile(r'\bdata\b.*(?:descri|estabelec|histor|moviment|lancamento)')
PAGO = re.compile(r'^\W*(?:pagamentos?|pgto|pagto|pag)\b\W*(?:em\b|efetuad|recebid|debito|deb\b|on ?line|de fatura|da fatura|fatura|via|pix|boleto|obrigad|$)')
COTACAO = re.compile(r'^\W*(?:cotacao|taxa de conversao|conversao)\b')
CUSTO = re.compile(r'^\W*(?:repasse de )?(?:iof|juros|multa|mora|encargos?|anuidade|tarifa|seguro)\b')


def e_fatura(texto):
    s = simples(texto)
    return 'vencimento' in s and 'limite' in s and bool(re.search(r'\bcart(?:ao|oes)\b', s)) and 'fatura' in s and bool(re.search(r'pagamento minimo|total (?:d?esta|da sua|da) fatura|valor da (?:sua )?fatura|melhor d(?:ia|ata) (?:de|para) compra', s))


def _sem_acento(t):
    s = simples(t)
    return s if len(s) == len(t) else t.lower()


def _centavos(m, resto=''):
    """Valor sem sinal e a marca impressa: '-' e C são crédito, '+' fica à parte."""
    marca = ((m[1] or '') + (m[2] or '') + (m[5] or '')).strip()
    n = int(m[3].replace('.', '') + m[4])
    return n, '-' if re.search(r'[-(C]', marca) or re.match(r' ?CR\b', resto) else '+' if '+' in marca else ''


def _fecha(texto):
    s = simples(texto)
    datas = []
    for d, m, a in re.findall(r'vencimento\D{0,60}?(\d{2})/(\d{2})/(20\d{2})', s) or re.findall(r'\b(\d{2})/(\d{2})/(20\d{2})\b', s):
        try:
            datas.append(dt.date(int(a), int(m), int(d)))
        except ValueError:
            pass
    if not datas and (m := re.search(r'vencimento\D{0,60}?(\d{1,2}) (?:de )?' + _M + r' ?(?:de )?(20\d{2})', s)):
        datas = [dt.date(int(m[3]), MESES[m[2]], min(int(m[1]), 28))]
    # O vencimento aparece várias vezes; uma data solta, não.
    return Counter(datas).most_common(1)[0][0] if datas else dt.date.today()


def _dia(m, fim):
    try:
        d, mes, a = (int(m[1]), int(m[2]), m[3]) if m[1] else (int(m[4]), MESES[m[5]], m[6])
        if a:
            return dt.date(int(a) + (2000 if len(a) == 2 else 0), mes, d)
        for ano in (fim.year, fim.year - 1):
            if dt.date(ano, mes, d) <= fim:
                return dt.date(ano, mes, d)
    except ValueError:
        pass
    return None


def _comecos(s):
    """Datas que podem abrir um lançamento: têm nome e valor depois delas, antes da próxima."""
    achadas = [m for m in DATA.finditer(s) if m.start() == 0 or not s[m.start() - 1].isalnum()]
    for n, m in enumerate(achadas):
        trecho = s[m.end():]
        v = VALOR.search(trecho)
        if v and re.search(r'[a-z]{2}', DATA.sub(' ', trecho[:v.start()])):
            # Entre duas datas da mesma linha precisa haver um valor. Sem ele, a segunda é parcela, como 02/05.
            yield m, n > 0 and not VALOR.search(s, achadas[n - 1].end(), m.start())


def _colunas(paginas):
    """Onde cada coluna de lançamentos começa."""
    bons, falsos = [], []
    for _, linhas in paginas:
        for t, pos in linhas:
            for m, falso in _comecos(_sem_acento(t)):
                (falsos if falso else bons).append(pos[m.start()])
    grupos = []
    for x in sorted(bons):
        if grupos and x - grupos[-1][0] < 12:
            grupos[-1].append(x)
        else:
            grupos.append([x])
    minimo = 2 if len(bons) > 2 else 1
    return [min(g) - 3 for g in grupos if len(g) >= minimo and sum(abs(f - g[0]) < 6 for f in falsos) < len(g)]


def _faixas(linhas, cortes):
    """Separa cada coluna, de cima a baixo, na ordem em que se lê."""
    for a, b in zip([-1e9, *cortes], [*cortes, 1e9]):
        for t, pos in linhas:
            k = [i for i, x in enumerate(pos) if a <= x < b]
            if k and t[k[0]:k[-1] + 1].strip():
                ini = k[0] + len(t[k[0]:k[-1] + 1]) - len(t[k[0]:k[-1] + 1].lstrip())
                yield t[ini:k[-1] + 1], pos[ini:k[-1] + 1]


def _abaixo(t, pos):
    """Valores de uma linha que só tem valores e datas."""
    v = list(VALOR.finditer(t))
    return v if v and not re.search(r'[a-z]{3}', DATA.sub(' ', _sem_acento(VALOR.sub(' ', t)))) else []


def interpretar(paginas):
    """paginas: [(número, [(texto, posições)])]. Devolve os itens, com a fatura anterior no começo e o total no fim."""
    tudo = '\n'.join(t for _, p in paginas for t, _ in p)
    fim = _fecha(tudo)
    cortes = _colunas(paginas)
    trechos = [x for _, p in paginas for x in _faixas(p, cortes)]
    achados, avulsos, parado, desde = [], [], False, 99
    for t, pos in trechos:
        s = _sem_acento(t)
        desde += 1
        m = DATA.match(s)
        if not m or not VALOR.search(s, m.end()):
            if PARA.search(s):
                parado, desde = True, 0
            elif VOLTA.search(s) and not (desde <= 3 and CABECA.search(s)):
                parado = False
            elif not parado and achados and not m and CUSTO.match(s) and '%' not in s and len(v := list(VALOR.finditer(t))) == 1:
                n, marca = _centavos(v[0], t[v[0].end():])
                if n:
                    avulsos.append((len(achados), {'data': achados[-1]['data'], 'desc': _limpa(t[:v[0].start()])[:200], 'n': n, 'marca': marca, 'pago': False}))
            continue
        if parado or not (dia := _dia(m, fim)):
            continue
        ini = m.end()
        if n := re.match(r'\s*' + DATA.pattern.replace(r'(?<![\d/.,])', ''), s[ini:]):  # data da compra e data do lançamento
            ini += n.end()
        valores = list(VALOR.finditer(t, ini))
        # Linha só com data e valores é quadro de resumo.
        if valores and re.search(r'[a-z]{2}', VALOR.sub(' ', s[ini:])) and not COTACAO.search(s[ini:]):
            achados.append({'data': dia, 'valores': [(*_centavos(v, t[v.end():]), v.start(), (pos[v.end(4) - 1])) for v in valores], 't': t, 'ini': ini})
        if len(achados) > MAX_LINHAS:
            raise ErroLeitura('A fatura tem mais lançamentos do que o limite.')
    if not achados:
        raise ErroLeitura('Não encontrei lançamentos nesta fatura.')
    # Com dólar e real na mesma linha, ou um quadro ao lado, vale o número da coluna mais comum.
    borda = Counter(round(v[3] / 6) for a in achados for v in a['valores'])
    linhas = []
    for a in achados:
        n, marca, onde, _ = max(a['valores'], key=lambda v: sum(borda[round(v[3] / 6) + k] for k in (-1, 0, 1)))
        desc = _limpa(re.sub(r'(?:[•*·.xX]{3,}\s?)+\d{4}\b', ' ', a['t'][a['ini']:a['valores'][0][2]] if re.search(r'[A-Za-z]{2}', a['t'][a['ini']:a['valores'][0][2]]) else a['t'][a['ini']:onde]))
        s = simples(desc)
        if n and not ANTERIOR.search(s):
            linhas.append({'data': a['data'], 'desc': desc[:200] or 'Lançamento', 'n': n, 'marca': marca, 'pago': bool(PAGO.match(s))})
    compras = [x for x in linhas if not x['pago']]
    # Em alguns bancos a compra vem com '-' e o pagamento com '+'.
    if len(compras) > 1 and sum(x['marca'] == '-' for x in compras) > .6 * len(compras):
        for x in (*linhas, *(a for _, a in avulsos)):
            x['marca'] = {'-': '', '+': '-'}.get(x['marca'], x['marca'])
    valor = lambda x: x['n'] if x['marca'] == '-' or x['pago'] else -x['n']
    pagos, gasto = sum(valor(x) for x in linhas if x['pago']), -sum(valor(x) for x in linhas if not x['pago'])
    totais, anteriores = Counter(), Counter()
    todas = [x for _, p in paginas for x in p]
    for lista in (todas, trechos):
        for k, (t, pos) in enumerate(lista):
            s = _sem_acento(t)
            for alvo, rotulo in ((totais, TOTAL), (anteriores, ANTERIOR)):
                if not (m := rotulo.search(s)):
                    continue
                v = VALOR.search(t, m.start())
                # O que vem depois do valor, como o pagamento mínimo na mesma linha, não muda o rótulo.
                perto = s[:v.start()] if v else s
                if not v and k + 1 < len(lista) and (abaixo := _abaixo(*lista[k + 1])):
                    # Em quadro, o valor fica na linha de baixo, na direção do rótulo.
                    centro = (pos[m.start()] + pos[m.end() - 1]) / 2
                    v = min(abaixo, key=lambda x: abs((lista[k + 1][1][x.start(3)] + lista[k + 1][1][x.end(4) - 1]) / 2 - centro))
                    perto = m[0] if len(abaixo) > 1 else s
                if v and not (alvo is totais and NAO_TOTAL.search(perto)):
                    n, marca = _centavos(v)
                    alvo[-n if marca == '-' else n] += 1
    achou = _fechar(linhas, avulsos, totais, anteriores, gasto, pagos, valor)
    anterior, total, extras = achou or (pagos, totais.most_common(1)[0][0] if totais else None, ())
    for n, (k, x) in enumerate(extras):
        linhas.insert(k + n, x)
    itens = [{'t': 'l', 'data': x['data'].isoformat(), 'desc': x['desc'], 'doc': '', 'valor': valor(x)} for x in linhas]
    if total is None:
        return itens
    datas = sorted(i['data'] for i in itens)
    return [{'t': 's', 'data': max(datas[0], (fim - dt.timedelta(days=45)).isoformat()), 'desc': 'Fatura anterior', 'valor': -anterior}, *itens, {'t': 's', 'data': max(datas[-1], fim.isoformat()), 'desc': 'Total desta fatura', 'valor': -total}]


def _fechar(linhas, avulsos, totais, anteriores, gasto, pagos, valor):
    """Acha a combinação em que a conta fecha: com a fatura anterior impressa ou quitada, e com encargos sem data se faltarem."""
    fora = [(k, x) for k, x in avulsos if not any(y['n'] == x['n'] and simples(y['desc']) == simples(x['desc']) for y in linhas)][:10]
    # Encargo repetido no resumo e no detalhe conta uma vez.
    unicos = list({(simples(x['desc']), x['n']): (k, x) for k, x in fora}.values())
    for total, _ in totais.most_common(6):
        for anterior in (*anteriores, pagos):
            if anterior + gasto - pagos == total:
                return anterior, total, ()
        for q in range(1, min(len(unicos), 5) + 1):
            achou = [c for c in itertools.combinations(unicos, q) for a in {*anteriores, pagos} if a + gasto - pagos - sum(valor(x) for _, x in c) == total]
            if len(achou) == 1:
                extra = -sum(valor(x) for _, x in achou[0])
                return total - gasto + pagos - extra, total, achou[0]
            if achou:
                break
    return None
