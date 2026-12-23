"""Gera o OFX 1.02, o Excel e o CSV a partir dos lançamentos conferidos."""
import csv
import datetime as dt
import hashlib
import io
import re
from collections import Counter


def _t(v, n):
    return ' '.join(str(v).split())[:n].replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def ofx(conta, itens, final, agora):
    lanc = [i for i in itens if i['t'] == 'l']
    d = lambda iso: iso.replace('-', '') + '120000[-3:BRT]'
    datas, vistos, linhas = sorted(i['data'] for i in lanc), Counter(), []
    for i in lanc:
        # O mesmo extrato gera sempre os mesmos códigos: importar duas vezes não duplica.
        base = f"{conta.get('banco')}|{conta.get('agencia')}|{conta.get('conta')}|{i['data']}|{i['valor']}|{i['desc']}|{i.get('doc', '')}"
        vistos[base] += 1
        fitid = hashlib.sha256(f'{base}|{vistos[base]}'.encode()).hexdigest()[:24]
        doc = f"\n<CHECKNUM>{_t(i['doc'], 12)}" if i.get('doc') and len(i['doc']) <= 12 else ''
        linhas.append(f"<STMTTRN>\n<TRNTYPE>{'CREDIT' if i['valor'] > 0 else 'DEBIT'}\n<DTPOSTED>{d(i['data'])}\n<TRNAMT>{i['valor'] / 100:.2f}\n<FITID>{fitid}{doc}\n<NAME>{_t(i['desc'], 32)}\n<MEMO>{_t(i['desc'], 200)}\n</STMTTRN>")
    saldo = '' if final is None else f'\n<LEDGERBAL>\n<BALAMT>{final / 100:.2f}\n<DTASOF>{d(datas[-1])}\n</LEDGERBAL>'
    agencia = f"\n<BRANCHID>{_t(conta['agencia'], 22)}" if conta.get('agencia') else ''
    cartao = conta.get('tipo') == 'fatura'
    abre, fecha, origem = ('CREDITCARDMSGSRSV1', 'CCSTMT', f"<CCACCTFROM>\n<ACCTID>{_t(conta.get('conta') or '0', 22)}\n</CCACCTFROM>") if cartao else (
        'BANKMSGSRSV1', 'STMT', f"<BANKACCTFROM>\n<BANKID>{_t(conta.get('banco') or '000', 9)}{agencia}\n<ACCTID>{_t(conta.get('conta') or '0', 22)}\n<ACCTTYPE>CHECKING\n</BANKACCTFROM>")
    corpo = f'''OFXHEADER:100
DATA:OFXSGML
VERSION:102
SECURITY:NONE
ENCODING:USASCII
CHARSET:1252
COMPRESSION:NONE
OLDFILEUID:NONE
NEWFILEUID:NONE

<OFX>
<SIGNONMSGSRSV1>
<SONRS>
<STATUS>
<CODE>0
<SEVERITY>INFO
</STATUS>
<DTSERVER>{agora:%Y%m%d%H%M%S}[-3:BRT]
<LANGUAGE>POR
</SONRS>
</SIGNONMSGSRSV1>
<{abre}>
<{fecha}TRNRS>
<TRNUID>1
<STATUS>
<CODE>0
<SEVERITY>INFO
</STATUS>
<{fecha}RS>
<CURDEF>BRL
{origem}
<BANKTRANLIST>
<DTSTART>{d(datas[0])}
<DTEND>{d(datas[-1])}
{chr(10).join(linhas)}
</BANKTRANLIST>{saldo}
</{fecha}RS>
</{fecha}TRNRS>
</{abre}>
</OFX>
'''
    return corpo.replace('\n', '\r\n').encode('cp1252', 'replace')


def planilha(itens):
    f = io.StringIO()
    w = csv.writer(f, delimiter=';')
    w.writerow(['Data', 'Histórico', 'Documento', 'Valor', 'Saldo impresso'])
    r = lambda c: '' if c is None else f'{c / 100:.2f}'.replace('.', ',')
    for i in itens:
        if i['t'] == 'l':
            # Texto que começa com sinal de fórmula não é executado pela planilha.
            s = lambda v: "'" + v if v[:1] in ('=', '+', '-', '@') else v
            w.writerow(['/'.join(reversed(i['data'].split('-'))), s(i['desc']), s(i.get('doc', '')), r(i['valor']), r(i.get('saldo'))])
    return f.getvalue().encode('utf-8-sig')


def _nome(desc):
    """O histórico sem data, número de documento e parcela, para juntar os lançamentos do mesmo tipo ou lugar."""
    t = re.sub(r'\(?\b(?:parcela|parc)\.? *\d+ *(?:/|de) *\d+\)?|\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|\b\d{1,2}:\d{2}\b', ' ', desc, flags=re.I)
    t = re.sub(r'\b[\d.\-/]*\d[\d.\-/]{3,}\b', ' ', t)
    return re.sub(r'\s+', ' ', t).strip(' -•.*:') or desc


def por_historico(lanc):
    grupos = {}
    for i in lanc:
        n = _nome(i['desc'])
        g = grupos.setdefault(n.casefold(), [n, 0, 0, 0])
        g[1] += 1
        g[2 if i['valor'] > 0 else 3] += i['valor']
    return sorted(grupos.values(), key=lambda g: (-max(g[2], -g[3]), g[0]))


def excel(conta, itens, resumo):
    """Planilha com data e valor de verdade, filtro e uma aba com a conferência."""
    import xlsxwriter
    f = io.BytesIO()
    w = xlsxwriter.Workbook(f, {'in_memory': True, 'strings_to_formulas': False, 'strings_to_urls': False, 'strings_to_numbers': False})
    data, valor, forte, total = (w.add_format(x) for x in ({'num_format': 'dd/mm/yyyy', 'align': 'left'}, {'num_format': '#,##0.00;[Red]-#,##0.00'}, {'bold': True, 'bg_color': '#E8EEFF', 'bottom': 1}, {'bold': True, 'num_format': '#,##0.00;[Red]-#,##0.00', 'top': 1}))
    p, lanc = w.add_worksheet('Lançamentos'), [i for i in itens if i['t'] == 'l']
    for c, (t, largura) in enumerate((('Data', 12), ('Histórico', 58), ('Documento', 16), ('Entrada', 15), ('Saída', 15), ('Valor', 15), ('Saldo impresso', 16))):
        p.write_string(0, c, t, forte)
        p.set_column(c, c, largura)
    for n, i in enumerate(lanc, 1):
        p.write_datetime(n, 0, dt.datetime.fromisoformat(i['data']), data)
        p.write_string(n, 1, i['desc'])
        p.write_string(n, 2, i.get('doc') or '')
        p.write_number(n, 3 if i['valor'] > 0 else 4, i['valor'] / 100, valor)
        p.write_number(n, 5, i['valor'] / 100, valor)
        if i.get('saldo') is not None:
            p.write_number(n, 6, i['saldo'] / 100, valor)
    n = len(lanc)
    p.autofilter(0, 0, n, 6)
    p.freeze_panes(1, 0)
    p.write_string(n + 1, 1, 'Total', forte)
    for c, soma in ((3, resumo['creditos']), (4, resumo['debitos']), (5, resumo['creditos'] + resumo['debitos'])):
        p.write_formula(n + 1, c, f'=SUBTOTAL(9,{"ABCDEFG"[c]}2:{"ABCDEFG"[c]}{n + 1})', total, soma / 100)
    abas = [('Por histórico', 'Histórico', 58, por_historico(lanc))]
    meses = {}
    for i in lanc:
        g = meses.setdefault(i['data'][:7], ['/'.join(reversed(i['data'][:7].split('-'))), 0, 0, 0])
        g[1] += 1
        g[2 if i['valor'] > 0 else 3] += i['valor']
    if len(meses) > 1:
        abas.append(('Por mês', 'Mês', 14, [meses[k] for k in sorted(meses)]))
    for nome, titulo, largura, grupos in abas:
        a = w.add_worksheet(nome)
        for c, (t, l) in enumerate(((titulo, largura), ('Lançamentos', 14), ('Entradas', 15), ('Saídas', 15), ('Diferença', 15))):
            a.write_string(0, c, t, forte)
            a.set_column(c, c, l)
        for n, (t, q, e, s) in enumerate(grupos, 1):
            a.write_string(n, 0, t)
            a.write_number(n, 1, q)
            for c, v in ((2, e), (3, s), (4, e + s)):
                a.write_number(n, c, v / 100, valor)
        a.freeze_panes(1, 0)
        if grupos:
            a.autofilter(0, 0, len(grupos), 4)
    q = w.add_worksheet('Conferência')
    q.set_column(0, 0, 24)
    q.set_column(1, 1, 44)
    fala = {'confere': 'O saldo bate em todo o extrato', 'parcial': f"Bate onde há saldo impresso: {resumo['cobertos']} de {resumo['lancamentos']} lançamentos", 'sem-saldo': 'O extrato não imprime saldo', 'diverge': f"{len(resumo['erros'])} trecho(s) não fecham com o saldo"}
    if conta.get('tipo') == 'fatura':
        fala = {**fala, 'confere': 'A soma bate com o total da fatura', 'sem-saldo': 'O total da fatura não foi encontrado', 'diverge': 'A soma não bate com o total da fatura'}
    linhas = [('Banco', conta.get('banco') or ''), ('Agência', conta.get('agencia') or ''), ('Conta', conta.get('conta') or ''), ('Lançamentos', resumo['lancamentos']), ('Saldo inicial', resumo['inicial']), ('Entradas', resumo['creditos']), ('Saídas', resumo['debitos']), ('Saldo final', resumo['final']), ('Conferência', fala[resumo['situacao']])]
    if conta.get('tipo') == 'fatura':
        de = {'Agência': None, 'Conta': 'Final do cartão', 'Saldo inicial': 'Fatura anterior', 'Entradas': 'Pagamentos e estornos', 'Saídas': 'Compras e encargos', 'Saldo final': 'Total da fatura'}
        linhas = [(de.get(a, a), -b if a.startswith('Saldo') and b is not None else b) for a, b in linhas if de.get(a, a)]
    for n, (a, b) in enumerate(linhas):
        q.write_string(n, 0, a, forte)
        if a == 'Lançamentos':
            q.write_number(n, 1, b)
        elif isinstance(b, int):
            q.write_number(n, 1, b / 100, valor)
        else:
            q.write_string(n, 1, b or 'não impresso')
    w.close()
    return f.getvalue()
