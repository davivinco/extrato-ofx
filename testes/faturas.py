"""Cria faturas de cartão fictícias no leiaute conhecido de cada banco. Uso: faturas.py pasta (precisa do WeasyPrint)."""
import sys

from weasyprint import HTML

CSS = '''@page{size:A4;margin:12mm}body{font:7.5pt "Liberation Sans"}table{width:100%;border-collapse:collapse}td,th{padding:3px 4px;text-align:left;white-space:nowrap}
td:last-child,th:last-child{text-align:right}h1{font-size:13pt}.dois{display:flex;gap:10mm}.dois>div{flex:1}'''


def tab(cab, linhas):
    f = lambda c, t: '<tr>' + ''.join(f'<{t}>{x}</{t}>' for x in c) + '</tr>'
    return '<table>' + (f(cab, 'th') if cab else '') + ''.join(f(l, 'td') for l in linhas) + '</table>'


E = {
    # Total 1.284,37: valores com o sinal de menos tipográfico, parcela no nome e pagamento no meio.
    'nubank': '<h1>Olá, Empresa Exemplo.</h1><p>Esta é a sua fatura de novembro, no valor de R$ 1.284,37</p><p>Data de vencimento: 12 NOV 2026</p><p>Período vigente: 05 OUT a 05 NOV</p><p>Limite total do cartão de crédito: R$ 8.000,00</p><p>RESUMO DA FATURA ATUAL</p>' + tab(None, [
        ['Fatura anterior', 'R$ 912,40'], ['Pagamento recebido', '−R$ 912,40'], ['Total de compras de todos os cartões, 05 OUT a 05 NOV', 'R$ 1.339,27'], ['Outros lançamentos', '−R$ 54,90'], ['Total a pagar', 'R$ 1.284,37'], ['Pagamento mínimo para não ficar em atraso', 'R$ 192,65']]) +
        '<p style="break-before:page">TRANSAÇÕES DE 05 OUT A 05 NOV</p>' + tab(None, [['06 OUT', '•••• 4321 Papelaria Modelo', 'R$ 89,90'], ['11 OUT', 'Pagamento em 11 OUT', '−R$ 912,40'], ['15 OUT', '•••• 4321 Loja de Teste - Parcela 2/6', 'R$ 349,50'], ['19 OUT', '•••• 4321 Assinatura Exemplo', 'R$ 54,90'],
        ['21 OUT', 'Estorno de "Assinatura Exemplo"', '−R$ 54,90'], ['30 OUT', '•••• 4321 Posto Ficticio', 'R$ 250,00'], ['02 NOV', '•••• 4321 Servidor Nuvem', 'R$ 590,00'], ['', 'USD 100.00', ''], ['03 NOV', 'IOF de "Servidor Nuvem"', 'R$ 4,97']]) + '<p>Nu Pagamentos S.A. - Instituição de Pagamento</p>',
    # Total 1.710,13: duas colunas, IOF sem data e parcelas futuras que não contam.
    'itau': '<h1>Itaucard Empresas</h1><p>Cartão 5500.XXXX.XXXX.1122</p><p>Vencimento: 15/11/2026</p><p>Limite total de crédito R$ 20.000,00</p>' + tab(None, [['Total da fatura anterior', '2.000,00'], ['Pagamento efetuado em 15/10/2026', '-2.000,00'], ['Total desta fatura', '1.710,13'], ['Pagamento mínimo', '256,52']]) +
        '<div style="break-before:page" class="dois"><div><p>Pagamentos efetuados</p>' + tab(['DATA', 'VALOR EM R$'], [['15/10 PAGAMENTO EFETUADO', '-2.000,00']]) + '<p>Lançamentos: compras e saques</p>' + tab(['DATA ESTABELECIMENTO', 'VALOR EM R$'], [
        ['17/10 POSTO MODELO 01/03', '150,00'], ['18/10 MERCADO TESTE', '432,18'], ['20/10 LOJA FICTICIA 02/10', '99,90'], ['22/10 GRAFICA EXEMPLO', '310,00']]) + '</div><div><p>Lançamentos internacionais</p>' + tab(['DATA ESTABELECIMENTO', 'US$ R$'], [['25/10 CLOUD SAMPLE 100,00', '590,00'], ['28/10 APP SAMPLE 20,00', '119,00']]) +
        tab(None, [['Repasse de IOF em R$', '9,05']]) + '<p>Compras parceladas - próximas faturas</p>' + tab(['DATA ESTABELECIMENTO', 'VALOR EM R$'], [['17/10 POSTO MODELO 02/03', '150,00'], ['20/10 LOJA FICTICIA 03/10', '99,90']]) + '<p>Próxima fatura 249,90</p></div></div>',
    # Total 655,25: crédito com o menos no fim, e o total no quadro, abaixo do rótulo.
    'bradesco': '<h1>Bradesco Cartões</h1><p>Número do Cartão 4066 XXXX XXXX 7788</p>' + tab(['Vencimento', 'Limite de compras', 'Total da fatura'], [['20/11/2026', '10.000,00', 'R$ 655,25']]) + '<p>Pagamento Mínimo R$ 98,29</p>' + tab(['Data', 'Histórico de Lançamentos', 'Cidade', 'US$', 'R$'], [
        ['', 'SALDO ANTERIOR', '', '', '480,10'], ['20/10', 'PAGTO. POR DEB EM C/C', '', '', '480,10-'], ['23/10', 'RESTAURANTE MODELO', 'SAO PAULO', '', '85,25'], ['27/10', 'HOTEL TESTE', 'CURITIBA', '', '600,00'], ['01/11', 'CREDITO LOJA', 'CURITIBA', '', '30,00-'], ['', 'Total para EMPRESA EXEMPLO', '', '', '655,25']]),
    # Total 838,20: leiaute do folheto "Entenda sua Fatura" do banco, com duas colunas, "Saldo Desta Fatura" e a cotação do dólar com data.
    'santander': '<h1>Santander FLEX INTERNACIONAL</h1><p>Nº DO CARTÃO 4258 XXXX XXXX 9900 | MASTERCARD NOVEMBRO 2026</p><p>Vencimento 10/11/2026 Limite R$ 15.000,00</p><p>Pagamento Mínimo R$ 125,73</p><div style="break-before:page"><p>Histórico das Despesas</p><div class="dois"><div>' + tab(['Data', 'Descrição', '', 'R$', 'US$'], [
        ['', 'EMPRESA EXEMPLO', '9900', '', ''], ['', 'Transações Nacionais', '', '', ''], ['10/10', 'PAGAMENTO DE FATURA-INTERNET', '', '-1.000,00', ''], ['12/10', 'NOTEBOOK TESTE', 'PARC 03/12', '410,00', ''], ['14/09', 'CADEIRA MODELO', 'PARC 02/04', '125,00', '']]) + '</div><div>' + tab(['Data', 'Descrição', '', 'R$', 'US$'], [
        ['', 'Transações Nacionais', '', '', ''], ['16/10', 'MATERIAL ESCRITORIO', 'PARC 01/02', '203,20', ''], ['19/10', 'CAFE EXEMPLO', '', '100,00', ''], ['', '(+) Despesas/Débitos no Brasil', '', '838,20', ''], ['', '(+) Despesas/Débitos no Exterior', '', '0,00', '0,00'], ['', '(=) Saldo deste cartão', '', '838,20', '0,00'],
        ['', 'Saldo Anterior', '', '1.000,00', ''], ['', '(+) Encargos', '', '0,00', ''], ['', '(+) Total despesas/Débitos no Brasil', '', '838,20', ''], ['', '(-) Total de pagamentos', '', '1.000,00', ''], ['', '(-) Total de créditos', '', '0,00', ''], ['', '(=) Saldo Desta Fatura', '', '838,20', '']]) + '<p>19/10 Cotação Dólar R$ 5,58</p><p>IOF incidente de compras no exterior 3,50%</p></div></div></div>',
    # Total 418,30: a compra vem com menos e o pagamento, com mais.
    'inter': '<h1>Banco Inter</h1><p>Fatura do cartão final 5566</p><p>Data de Vencimento 18/11/2026</p><p>Total da sua fatura R$ 418,30</p><p>Limite de crédito total R$ 5.000,00</p><p>Pagamento mínimo R$ 62,75</p><p>Despesas da fatura</p>' + tab(['Data', 'Movimentação', 'Beneficiário', 'Valor'], [
        ['18 de out. 2026', 'PAGAMENTO ON LINE', '-', '+ R$ 300,00'], ['21 de out. 2026', 'FARMACIA MODELO', '-', '- R$ 118,30'], ['24 de out. 2026', 'LOJA TESTE (Parcela 01 de 03)', '-', '- R$ 200,00'], ['03 de nov. 2026', 'APLICATIVO EXEMPLO', '-', '- R$ 100,00']]),
}
for n, h in E.items():
    HTML(string=f'<style>{CSS}</style>{h}').write_pdf(f'{sys.argv[1]}/f-{n}.pdf')
