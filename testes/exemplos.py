"""Cria extratos fictícios no leiaute conhecido de cada banco. Uso: exemplos.py pasta (precisa do WeasyPrint)."""
import sys

from weasyprint import HTML

CSS = '@page{size:A4;margin:14mm}body{font:7.5pt "Liberation Sans"}table{width:100%;border-collapse:collapse}td,th{padding:3px 4px;text-align:left;white-space:nowrap}.d{text-align:right}h1{font-size:14pt}'


def tab(cab, linhas, dir=()):
    f = lambda c, t: '<tr>' + ''.join(f'<{t}{" class=d" if i in dir else ""}>{x}</{t}>' for i, x in enumerate(c)) + '</tr>'
    return '<table>' + (f(cab, 'th') if cab else '') + ''.join(f(l, 'td') for l in linhas) + '</table>'


E = {
    'itau': '<h1>Itaú Empresas</h1><p>EMPRESA EXEMPLO LTDA agência 1234 conta 56789-0</p><p>extrato conta corrente período: 01/11/2026 até 30/11/2026</p>' + tab(
        ['data', 'lançamentos', 'razão social', 'CNPJ/CPF', 'valor (R$)', 'saldo (R$)'],
        [['31/10/2026', 'SALDO ANTERIOR', '', '', '', '12.450,30'], ['03/11/2026', 'PIX RECEBIDO CLIENTE A', 'CLIENTE A LTDA', '11.222.333/0001-81', '3.200,00', ''],
         ['03/11/2026', 'BOLETO PAGO ENERGIA', '', '', '-845,17', ''], ['03/11/2026', 'SALDO TOTAL DISPONÍVEL DIA', '', '', '', '14.805,13'],
         ['10/11/2026', 'TAR PACOTE SERVICOS', '', '', '-89,90', ''], ['10/11/2026', 'SALDO TOTAL DISPONÍVEL DIA', '', '', '', '14.715,23']], (4, 5)) + '<p>Lançamentos futuros</p>' + tab(None, [['15/12/2026', 'BOLETO AGENDADO', '-500,00']], (2,)),
    'itau-mensal': '<h1>Itaú extrato mensal</h1><p>ag 1234 cc 56789-0 nov 2026</p>' + tab(
        ['data', 'descrição', 'entradas R$ (créditos)', 'saídas R$ (débitos)', 'saldo R$'],
        [['31/10', 'SALDO ANTERIOR', '', '', '1.000,00'], ['03/11', 'PIX TRANSF JOAO03/11', '250,00', '', ''], ['', 'DEB AUT CONTA LUZ', '', '180,55-', '1.069,45'],
         ['12/11', 'TED RECEBIDA', '2.000,00', '', ''], ['', 'PIX QRS PADARIA', '', '35,10-', '3.034,35'], ['30/11', 'SALDO FINAL', '', '', '3.034,35']], (2, 3, 4)),
    'nubank': '<h1>EMPRESA EXEMPLO</h1><p>CNPJ 11.222.333/0001-81 Agência 0001 Conta 1234567-8</p><p>01 DE NOVEMBRO DE 2026 a 30 DE NOVEMBRO DE 2026 VALORES EM R$</p>' + tab(None, [
        ['Saldo inicial', '500,00'], ['Rendimento líquido', '+0,00'], ['Total de entradas', '+1.300,00'], ['Total de saídas', '-420,50'], ['Saldo final do período', '1.379,50']], (1,)) + '<p>Movimentações</p>' + tab(None, [
            ['02 NOV 2026', 'Total de entradas', '', '+ 1.300,00'], ['', 'Transferência recebida pelo Pix', 'CLIENTE B - •••.123.456-•• - BCO DO BRASIL S.A. (0001) Agência: 11 Conta: 22-3', '1.000,00'], ['', 'Transferência Recebida', 'CLIENTE C', '300,00'],
            ['05 NOV 2026', 'Total de saídas', '', '- 420,50'], ['', 'Transferência enviada pelo Pix', 'FORNECEDOR D', '400,00'], ['', 'Compra no débito', 'PADARIA E', '20,50']], (3,)) + '<p>Nu Pagamentos S.A. Ouvidoria 0800 887 0463</p>',
    'inter': '<h1>Banco Inter</h1><p>EMPRESA EXEMPLO Agência: 0001-9 Conta: 12345678-9</p><p>Período: 01/11/2026 a 30/11/2026</p>' + tab(None, [
        ['3 de Novembro de 2026 Saldo do dia: R$ 1.150,00', '', ''], ['Pix recebido: "Cp :18236120-CLIENTE F"', 'R$ 1.200,00', 'R$ 1.200,00'], ['Pagamento efetuado: "Boleto"', '-R$ 50,00', 'R$ 1.150,00'],
        ['4 de Novembro de 2026 Saldo do dia: R$ 1.040,01', '', ''], ['Compra no debito: "No estabelecimento MERCADO"', '-R$ 109,99', 'R$ 1.040,01']], (1, 2)),
    'sicoob': '<h1>SICOOB SISBR EXTRATO CONTA CORRENTE</h1><p>COOP.: 3000 CONTA: 12.345-6 / EMPRESA EXEMPLO</p><p>PERÍODO: 01/11/2026 - 30/11/2026</p><p>HISTÓRICO DE MOVIMENTAÇÃO</p>' + tab(
        ['DATA', 'HISTÓRICO', 'VALOR'], [['31/10', 'SALDO ANTERIOR', '2.000,00C'], ['31/10', 'SALDO BLOQ.ANTERIOR', '0,00*'], ['03/11', 'PIX RECEB.OUTRA IF<br>Recebimento Pix<br>CLIENTE G<br>DOC.: Pix', '780,00C'], ['03/11', 'DÉB.TIT.COMPE<br>DOC.: 1234', '1.200,00D'],
                                        ['03/11', 'SALDO DO DIA', '1.580,00C'], ['20/11', 'TARIFA COBRANÇA', '45,60D'], ['20/11', 'SALDO DO DIA', '1.534,40C']], (2,)) + '<p>RESUMO</p>' + tab(None, [['(+) SALDO EM CONTA:', '1.534,40C'], ['(+) CHEQUE ESPECIAL CONTRATADO:', '5.000,00C']], (1,)),
    'sicredi': '<h1>Sicredi</h1><p>Associado: EMPRESA EXEMPLO Cooperativa: 0101 Conta: 98765-4</p><p>Extrato (Período de 01/11/2026 a 30/11/2026)</p>' + tab(
        ['Data', 'Descrição', 'Documento', 'Valor (R$)', 'Saldo (R$)'], [['', 'SALDO ANTERIOR', '', '', '300,00'], ['04/11/2026', 'RECEBIMENTO PIX 11222333000181 CLIENTE H', 'PIX_CRED', '900,00', '1.200,00'], ['06/11/2026', 'LIQUIDACAO BOLETO 44555666000199 FORNECEDOR I', '0012', '-250,75', '949,25']], (3, 4)),
    'sem-sinal': '<h1>Banco Exemplo</h1><p>Agência 0001 Conta 1111-1 01/11/2026 a 30/11/2026</p>' + tab(['Data', 'Histórico', 'Valor', 'Saldo'], [['01/11/2026', 'Saldo anterior', '', '100,00'], ['02/11/2026', 'Venda', '50,00', '150,00'], ['03/11/2026', 'Aluguel', '70,00', '80,00']], (2, 3)),
    'demonstracao': '<h1>Banco Exemplo</h1><p>EMPRESA EXEMPLO LTDA (dados fictícios) Agência 0001 Conta 12345-6</p><p>Período: 01/11/2026 a 30/11/2026</p>' + tab(['Data', 'Histórico', 'Documento', 'Valor (R$)', 'Saldo (R$)'], [
        ['31/10/2026', 'SALDO ANTERIOR', '', '', '12.450,30'], ['03/11/2026', 'PIX RECEBIDO CLIENTE A', '100231', '3.200,00', '15.650,30'], ['03/11/2026', 'BOLETO ENERGIA', '100232', '-845,17', '14.805,13'], ['05/11/2026', 'PIX RECEBIDO CLIENTE B', '100240', '1.180,00', '15.985,13'],
        ['06/11/2026', 'FOLHA DE PAGAMENTO', '100251', '-6.400,00', '9.585,13'], ['10/11/2026', 'TARIFA PACOTE DE SERVICOS', '100260', '-89,90', '9.495,23'], ['12/11/2026', 'TED FORNECEDOR B', '100266', '-2.300,00', '7.195,23'], ['17/11/2026', 'PIX RECEBIDO CLIENTE C', '100271', '4.750,50', '11.945,73'],
        ['20/11/2026', 'DAS SIMPLES NACIONAL', '100280', '-1.212,44', '10.733,29'], ['25/11/2026', 'ALUGUEL', '100291', '-2.500,00', '8.233,29'], ['30/11/2026', 'RENDIMENTO', '100299', '12,08', '8.245,37']], (3, 4)),
}
for n, h in E.items():
    HTML(string=f'<style>{CSS}</style>{h}').write_pdf(f'{sys.argv[1]}/x-{n}.pdf')
