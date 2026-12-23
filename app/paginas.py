"""Páginas públicas. O texto mora aqui; a conferência e a conta moram em tela/app.js."""
import html
import json
import os
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse, HTMLResponse, Response

from .bancos import BANCOS, REAL
from .pagamento import MODO

TELA = Path(__file__).parent / 'tela'
SITE = os.environ.get('SITE', 'https://extrato.vinco.dev.br')
OPERADOR = os.environ.get('OPERADOR', '')
VERSAO = str(int(max(f.stat().st_mtime for f in TELA.iterdir())))
INDEXNOW = '7d1f0c7be5a94f0f8f4b8a2c1f3e6d90'  # chave pública do IndexNow, só prova que o site é nosso
rotas = APIRouter()


def ic(nome):
    return f'<svg class="ic" aria-hidden="true"><use href="/tela/icones.svg?{VERSAO}#{nome}"/></svg>'


MENU = [('/#como', 'Como funciona'), ('/#bancos', 'Bancos'), ('/#preco', 'Preço'), ('/guias', 'Guias')]


def moldura(titulo, descricao, corpo, caminho, app=False, extra=''):
    links = ''.join(f'<a href="{u}"{" aria-current=page" if u == caminho else ""}>{n}</a>' for u, n in MENU)
    marca = f'<a class="marca" href="/"><img src="/tela/icone.svg?{VERSAO}" width="32" height="32" alt="">Extrato em OFX</a>'
    acoes = '<div class="fimtopo" id="fimtopo"></div>' if app else f'<div class="fimtopo"><a class="entrar some" href="/conta?entrar">Entrar</a><a class="botao" href="/#enviar"><span>Enviar<span class="some"> extrato</span></span></a><details class="mais"><summary aria-label="Menu">{ic("menu")}</summary><div>{links}<a href="/conta?entrar">Entrar</a></div></details></div>'
    topo = f'<a class="pular" href="#conteudo">Ir para o conteúdo</a><header class="topo"><div class="miolo">{marca}<nav{" id=menu" if app else ""} aria-label="Principal">{"" if app else links}</nav>{acoes}</div></header>'
    rodape = '' if app else f'''<footer class="pe"><div class="miolo"><div class="colunas"><div>{marca}<p>Extrato bancário em PDF convertido em OFX, Excel e CSV, com o saldo conferido antes de pagar.</p></div>
<div><h2>Produto</h2><ul><li><a href="/fatura-de-cartao">Fatura de cartão</a></li><li><a href="/#como">Como funciona</a></li><li><a href="/#bancos">Bancos</a></li><li><a href="/#preco">Preço</a></li><li><a href="/ofx-para-excel">OFX para Excel, grátis</a></li></ul></div>
<div><h2>Ajuda</h2><ul><li><a href="/guias">Guias</a></li><li><a href="/suporte">Suporte</a></li><li><a href="/termos">Termos de uso</a></li><li><a href="/privacidade">Privacidade</a></li></ul></div>
<div><h2>Guias mais úteis</h2><ul><li><a href="/guias/converter-extrato-pdf-em-ofx">Converter PDF em OFX</a></li><li><a href="/guias/saldo-do-ofx-nao-bate">O saldo não bate</a></li><li><a href="/guias/extrato-pdf-para-excel">Extrato para Excel</a></li></ul></div></div>
<p class="porbanco">Por banco: {" ".join(f'<a href="/bancos/{k}">{b[0]}</a>' for k, b in BANCOS.items())}</p>
<p class="nota">Extrato em OFX é um produto da Vinco, sem vínculo com os bancos citados. {html.escape(OPERADOR)}</p></div></footer>'''
    return f'''<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(titulo)}</title><meta name="description" content="{html.escape(descricao)}">{'<meta name="robots" content="noindex">' if app else ''}
<link rel="canonical" href="{SITE}{caminho}"><meta property="og:title" content="{html.escape(titulo)}"><meta property="og:description" content="{html.escape(descricao)}"><meta property="og:type" content="website"><meta property="og:url" content="{SITE}{caminho}"><meta property="og:image" content="{SITE}/tela/capa.png?{VERSAO}"><meta property="og:locale" content="pt_BR">
<link rel="icon" href="/tela/icone.svg?{VERSAO}"><link rel="preload" href="/tela/fonte.woff2" as="font" type="font/woff2" crossorigin><link rel="stylesheet" href="/tela/estilo.css?{VERSAO}">{extra}</head>
<body{" class=app" if app else ""}>{topo}<main id="conteudo">{corpo}</main>{rodape}<script src="/tela/{'app' if app else 'site'}.js?{VERSAO}" defer></script></body></html>'''


def faixa(titulo, texto='', volta=None):
    v = f'<a class="volta" href="{volta[0]}">{ic("arrow-right")}{volta[1]}</a>' if volta else ''
    return f'<header class="faixa"><div class="miolo">{v}<h1>{titulo}</h1>{texto and f"<p>{texto}</p>"}</div></header>'


FECHO = '<section class="secao"><div class="miolo"><div class="fecho"><div><h2>Confira antes, pague depois</h2><p>Envie o PDF e veja os lançamentos na tela. Se a leitura não servir, você não precisa pagar.</p></div><a class="botao grande claro" href="/#enviar">Enviar um extrato</a></div></div></section>'


def tabela(cab, linhas, dir=(), antes=''):
    c = lambda i: ' class="n"' if i in dir else ''
    return f'<div class="rola" role="group" aria-label="Tabela" tabindex="0"><table>{antes}<thead><tr>' + ''.join(f'<th{c(i)}>{t}</th>' for i, t in enumerate(cab)) + '</tr></thead><tbody>' + ''.join(f'<tr>' + ''.join(f'<td{c(i)}>{t}</td>' for i, t in enumerate(l)) + '</tr>' for l in linhas) + '</tbody></table></div>'


ENVIO = f'''<section class="solta" id="enviar" aria-label="Enviar extrato"><label class="alvo" for="pdf"><span class="grandeic">{ic("file-up")}</span><strong>Solte o PDF do extrato ou da fatura aqui</strong><span>Um ou vários de uma vez, até 15 MB cada</span><span class="botao grande">Escolher os arquivos</span><input type="file" id="pdf" multiple accept="application/pdf,.pdf,image/jpeg,image/png"></label>
<div class="senha" hidden><label class="campo">Senha do PDF<input type="password" autocomplete="off"></label><p><button type="button" class="botao" id="comsenha">Ler com a senha</button></p></div><p id="aviso" role="status"></p><ul class="lote" id="lote" hidden></ul><p class="lote-fim" id="lotefim" hidden><a class="botao" href="/conferir">Conferir os extratos lidos</a></p>
<div class="embaixo"><p>{ic("lock")}O arquivo é lido e descartado na hora</p><button type="button" class="link exemplo">Ver com um extrato de exemplo</button></div></section>'''

PERGUNTAS = [
    ('E se a leitura sair errada?', 'Você vê antes de pagar. As linhas que não fecham com o saldo ficam marcadas, e dá para corrigir, excluir ou inserir lançamentos na tela. Se não resolver, não pague e avise o suporte.'),
    ('O arquivo vai importar no meu sistema?', 'O arquivo segue o padrão OFX 1.02, com banco, agência, conta e um código único por lançamento. Se o seu sistema recusar, avise em até 7 dias: ajustamos ou devolvemos o valor.'),
    ('Serve para fatura de cartão?', 'Sim. Somamos compras, estornos e encargos e comparamos com o total impresso na fatura. Fecharam faturas reais do Banco do Brasil, da Caixa e do Sem Parar. <a href="/fatura-de-cartao">Veja como funciona</a>.'),
    ('Funciona com papel digitalizado ou foto?', 'Sim, com até 20 páginas por arquivo. Escaneie a folha reta, em 200 dpi ou mais. Cada folha é lida pelo menos duas vezes, a conta é refeita pelo saldo e mostramos os valores em dúvida para você comparar com o papel. Se puder escolher, o PDF baixado do banco é sempre mais seguro.'),
    ('Meu banco já exporta OFX. Preciso disto?', 'Não precisa. Se o banco oferece OFX para o período que você quer, use o dele, que é grátis. Aqui resolvemos quando só existe o PDF.'),
    ('Como eu pago?', 'Por Pix, boleto ou cartão. É uma compra avulsa, sem assinatura.' if MODO == 'asaas' else 'Por Pix. Você faz o pedido, recebe os dados no contato do cadastro e o acesso é liberado quando o pagamento entra. É uma compra avulsa, sem assinatura.'),
    ('Quem vê o meu extrato?', 'Só você, pela sua conta ou pelo navegador em que enviou. O PDF não é guardado. Os lançamentos são apagados 7 dias depois do envio, ou da compra, e antes se você quiser.')]


def inicio():
    linhas = [['03/11', 'Pix recebido cliente A', '3.200,00', ''], ['03/11', 'Boleto energia', '-845,17', '14.805,13'], ['10/11', 'Tarifa pacote de serviços', '-89,90', '14.715,23'], ['12/11', 'TED fornecedor B', '-2.300,00', '12.415,23']]
    papel = ''.join(f'<li><span>{d}</span><b>{h.upper()}</b><span>{v.lstrip("-")} {"D" if v[0] == "-" else "C"}</span></li>' for d, h, v, _ in linhas)
    faq = '<div class="perguntas">' + ''.join(f'<details{" open" if i == 0 else ""}><summary>{p}{ic("chevron-down")}</summary><p>{r}</p></details>' for i, (p, r) in enumerate(PERGUNTAS)) + '</div>'
    chips = lambda real: ''.join(f'<li><a href="/bancos/{k}">{ic("circle-check") if real else ""}{b[0]}</a></li>' for k, b in BANCOS.items() if (b[2][0] == REAL) == real)
    inclui = lambda itens: '<ul class="marcada">' + ''.join(f'<li>{ic("check")}<span>{x}</span></li>' for x in itens) + '</ul>'
    corpo = f'''<section class="abre"><div class="miolo"><div class="frase"><h1>Extrato em PDF vira OFX, com o saldo conferido</h1><p class="apoio">Envie o PDF, confira os lançamentos na tela e pague R$ 9,90 só na hora de baixar.</p></div>{ENVIO}
<ul class="garantias"><li>{ic("check")}Sem cadastro para conferir</li><li>{ic("check")}Sem mensalidade</li><li>{ic("check")}OFX, Excel e CSV no mesmo preço</li></ul></div></section>
<section class="secao" id="como"><div class="miolo"><div class="cabeca"><h2>A conta é refeita linha por linha</h2><p>Somamos os lançamentos entre um saldo impresso e o seguinte. Um sinal trocado aparece na hora, não no fechamento.</p></div>
<div class="virada"><div class="papelzinho"><header>EXTRATO DE CONTA<span>Novembro</span></header><ul><li><span></span><b>SALDO ANTERIOR</b><span>12.450,30 C</span></li>{papel}<li><span>12/11</span><b>SALDO</b><span>12.415,23 C</span></li></ul></div><span class="seta">{ic("arrow-right")}</span>
<div class="cartao conferido"><header>{ic("circle-check")}O saldo bate em todo o extrato</header>{tabela(['Data', 'Histórico', 'Valor', 'Saldo'], linhas, (2, 3))}<footer><span>12.450,30 + 3.200,00 - 3.235,07 = 12.415,23</span><div class="arquivos"><span>{ic("file-check")}OFX</span><span>{ic("table")}Excel</span></div></footer></div></div></div></section>
<section class="secao suave"><div class="miolo"><div class="cabeca"><h2>Do PDF ao sistema em três passos</h2></div><ol class="passos"><li><span class="fichaic">{ic("file-up")}</span><h3>Envie o extrato</h3><p>Lemos data, histórico, documento, valor e saldo de cada lançamento.</p></li><li><span class="fichaic">{ic("pencil")}</span><h3>Confira e corrija</h3><p>Onde a conta não fecha, a linha fica marcada. Dá para corrigir, excluir ou inserir lançamentos ali mesmo.</p></li><li><span class="fichaic">{ic("download")}</span><h3>Baixe e importe</h3><p>O OFX vai para o sistema contábil, e a planilha abre no Excel. Cada lançamento leva sempre o mesmo código, para o sistema reconhecer a repetição.</p></li></ol></div></section>
<section class="secao" id="bancos"><div class="miolo"><div class="bancos"><div><h2>Testado com extratos de verdade</h2><p>Outros bancos podem funcionar. A conferência na tela mostra o resultado antes de qualquer pagamento, então testar não custa nada.</p></div><div><h3>Com extratos reais, e o saldo fechou</h3><ul>{chips(True)}</ul><h3>Com modelos do leiaute</h3><ul class="modelo">{chips(False)}</ul><h3>Fatura de cartão</h3><p>Também lemos, e a conta é feita contra o total da fatura. <a href="/fatura-de-cartao">Veja quais já testamos</a>.</p></div></div></div></section>
<section class="secao suave" id="preco"><div class="miolo"><div class="cabeca"><h2>Pague por extrato, sem mensalidade</h2><p>Conferir é grátis. O pagamento só libera o download.</p></div><ul class="precos"><li class="cartao"><h3>1 extrato</h3><p class="valor">R$ 9,90</p>{inclui(["OFX, Excel e CSV do mesmo extrato", "Baixe quantas vezes quiser por 7 dias"])}<a class="leve" href="#enviar">Enviar o PDF</a></li><li class="cartao melhor"><h3>10 extratos</h3><p class="valor">R$ 39,90</p>{inclui(["R$ 3,99 por extrato", "Não vencem: use em vários meses ou clientes", "Envie vários PDFs e baixe tudo em um ZIP"])}<a class="botao" href="/conta">Comprar 10 extratos</a></li></ul></div></section>
<section class="secao"><div class="miolo faq"><div class="cabeca"><h2>Perguntas comuns</h2><p>Outra dúvida? <a href="/suporte">Fale com o suporte</a>.</p></div>{faq}</div></section>{FECHO.replace('<section class="secao">', '<section class="secao suave">')}'''
    dados = json.dumps({'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [{'@type': 'Question', 'name': p, 'acceptedAnswer': {'@type': 'Answer', 'text': r}} for p, r in PERGUNTAS]}, ensure_ascii=False)
    return moldura('Converter extrato PDF em OFX, sem mensalidade', 'Envie o extrato em PDF, até digitalizado, confira os lançamentos e o saldo e baixe em OFX, Excel e CSV. R$ 9,90 por extrato, pago só depois de conferir.', corpo, '/', extra=f'<script type="application/ld+json">{dados}</script>')


GUIAS = {
    'converter-extrato-pdf-em-ofx': ('Como converter extrato PDF em OFX', 'O caminho para transformar o extrato em PDF em um arquivo OFX que o sistema contábil importa, e o que conferir antes.', '''<p>O OFX é o arquivo que sistemas contábeis e financeiros usam para importar lançamentos bancários. O PDF serve para ler e imprimir, então precisa ser convertido.</p>
<h2>Primeiro, veja se o banco já entrega</h2><p>Muitos bancos exportam OFX no site, na mesma tela do extrato, quase sempre no computador e não no aplicativo. Se existir a opção para o período que você precisa, use: é grátis e vem direto da fonte.</p>
<h2>Quando só existe o PDF</h2><p>Acontece com períodos antigos, contas encerradas ou clientes que só mandam o PDF. O caminho é este:</p><ol><li>Peça o PDF baixado do banco. Se só houver papel, <a href="/guias/extrato-digitalizado">escaneie do jeito certo</a>.</li><li>Converta e confira o número de lançamentos.</li><li>Compare o saldo final calculado com o impresso.</li><li>Só então importe no sistema.</li></ol>
<h2>O erro mais caro</h2><p>Um débito lido como crédito passa despercebido na lista, mas nunca no saldo. A diferença aparece em dobro: um boleto de R$ 100,00 com o sinal trocado deixa o saldo R$ 200,00 acima.</p>'''),
    'extrato-pdf-para-excel': ('Extrato bancário em PDF para Excel', 'Como levar o extrato em PDF para o Excel sem perder sinais, datas e centavos, e quando vale mais usar OFX.', '''<p>Copiar e colar o PDF no Excel costuma juntar colunas, perder o sinal de débito e transformar valores em texto. O melhor é gerar a planilha a partir do PDF, com data e valor nos formatos do Excel.</p>
<h2>Como fazer aqui</h2><ol><li>Envie o PDF na <a href="/#enviar">página inicial</a>. Pode ser o do banco ou um digitalizado.</li><li>Confira os lançamentos e o saldo na tela, de graça.</li><li>Baixe o arquivo do Excel. Ele traz uma aba com os lançamentos, com filtro e colunas de entrada, saída e saldo, outra com o total por histórico e outra com a conferência.</li></ol>
<h2>E o CSV</h2><p>Serve para sistemas que importam texto. No Excel brasileiro, ele precisa usar ponto e vírgula entre colunas e vírgula nos centavos, senão tudo cai em uma coluna só.</p>
<h2>O que conferir na planilha</h2><ul><li>A soma da coluna de valores, mais o saldo inicial, dá o saldo final do extrato.</li><li>Débitos estão negativos. Muitos bancos imprimem um D no lugar do sinal.</li><li>Históricos em duas linhas ficaram no mesmo lançamento.</li></ul>
<h2>Excel ou OFX</h2><p>Use a planilha para analisar e classificar. Para lançar no sistema contábil, prefira o OFX: ele leva banco, conta e um código por lançamento, que ajuda o sistema a reconhecer o que já foi importado.</p>'''),
    'saldo-do-ofx-nao-bate': ('O saldo do OFX não bate: o que fazer', 'As causas mais comuns de diferença entre o OFX importado e o extrato do banco, e como achar cada uma.', '''<p>Calcule a diferença entre o saldo do sistema e o do extrato. O valor dela costuma apontar a causa.</p>'''
     + tabela(['Diferença', 'Causa provável', 'Como confirmar'], [['Igual a um lançamento', 'Faltou ou sobrou uma linha', 'Procure esse valor no extrato e no sistema'], ['O dobro de um lançamento', 'O sinal está trocado', 'Divida a diferença por dois e procure o valor'], ['Igual ao saldo inicial', 'O sistema não tinha o saldo de abertura', 'Compare o saldo anterior do extrato com o do sistema'], ['Vários lançamentos', 'Período importado duas vezes ou incompleto', 'Conte os lançamentos por dia']])
     + '''<h2>Ache o dia primeiro</h2><p>Não procure linha por linha. Compare o saldo no fim de cada dia e pare no primeiro que diverge. O erro está naquele dia.</p><h2>Aplicação automática</h2><p>Resgates e aplicações automáticas aparecem como lançamentos no extrato da conta. Se o sistema os ignora, o saldo não fecha.</p>'''),
    'o-que-e-arquivo-ofx': ('O que é um arquivo OFX', 'O que tem dentro de um arquivo OFX, quais campos importam e por que ele evita lançamentos repetidos.', '''<p>OFX significa Open Financial Exchange. É um arquivo de texto com a conta, o período e a lista de lançamentos.</p>'''
     + tabela(['Campo', 'O que guarda'], [['BANKID', 'O código do banco, como 001 ou 341'], ['ACCTID', 'O número da conta'], ['DTPOSTED', 'A data do lançamento'], ['TRNAMT', 'O valor, negativo quando sai dinheiro'], ['FITID', 'O código único do lançamento'], ['LEDGERBAL', 'O saldo final']])
     + '''<h2>Para que serve o FITID</h2><p>É por ele que o sistema pode reconhecer um lançamento já importado. Se o código muda a cada conversão, o mesmo extrato pode entrar duas vezes.</p><h2>Como abrir</h2><p>Qualquer editor de texto abre. Um lançamento é assim:</p><pre>&lt;STMTTRN&gt;
&lt;TRNTYPE&gt;DEBIT
&lt;DTPOSTED&gt;20261103120000[-3:BRT]
&lt;TRNAMT&gt;-845.17
&lt;FITID&gt;9f2c41
&lt;MEMO&gt;BOLETO ENERGIA
&lt;/STMTTRN&gt;</pre>'''),
    'extrato-digitalizado': ('Extrato digitalizado ou em papel para OFX e Excel', 'Como escanear um extrato em papel para que os valores sejam lidos certo, e como saber se faltou um lançamento.', '''<p>Cliente antigo, conta encerrada, processo: às vezes só existe o papel. Dá para converter, mas a imagem erra onde o PDF do banco não erra. O segredo está na digitalização e na conferência.</p>
<h2>Como escanear</h2><ul><li>Use 200 ou 300 dpi, em tons de cinza. Em preto e branco puro, a vírgula some.</li><li>Folha reta e inteira, com o cabeçalho e o saldo final aparecendo.</li><li>Salve em PDF ou JPG de boa qualidade. Imagem mandada por aplicativo de mensagem perde detalhe.</li><li>Prefira scanner. Se for foto, faça de cima, com luz por igual e sem sombra.</li></ul>
<h2>Os erros mais comuns</h2><p>O 8 vira B ou 3, o 0 vira O, e o sinal de menos some. São trocas que passam no olho e não passam na conta: o saldo anterior mais os lançamentos precisa dar o saldo seguinte.</p>
<h2>O que a conta não mostra</h2><p>Se a leitura perder a primeira ou a última linha inteira, os saldos do meio continuam fechando. Por isso, compare o primeiro e o último lançamento com o papel e conte quantos há no último dia.</p>
<h2>Como fazemos aqui</h2><p>Cada folha é lida pelo menos duas vezes, com tratamentos diferentes. Onde a conta não fecha em uma leitura e fecha na outra, usamos a que fecha. Os valores que apareceram só em uma delas são listados para você olhar no papel. A conferência é grátis, e você só paga se for baixar.</p>'''),
    'extratos-antigos-para-contabilidade': ('Extratos antigos para a contabilidade', 'Como organizar meses de extratos em PDF de um cliente e importar tudo sem repetir nem pular lançamentos.', '''<p>Cliente novo costuma chegar com meses de extratos em PDF. A ordem do trabalho evita refazer.</p>
<ol><li>Separe por conta e por mês, com o nome do arquivo no formato ano, mês e banco.</li><li>Confira a corrente de saldos: o final de um mês é o inicial do seguinte. Se não for, falta um extrato.</li><li>Converta um mês de cada vez. Um erro fica preso a um arquivo.</li><li>Importe do mais antigo para o mais novo e confira o saldo a cada mês.</li></ol>
<h2>Quanto tempo a digitação toma</h2><p>Faça a conta do seu escritório: número de lançamentos vezes os segundos por lançamento. Com 200 lançamentos a 20 segundos cada, são mais de 60 minutos por extrato, sem contar a conferência.</p><h2>Sigilo</h2><p>Extrato é dado financeiro do cliente. Antes de enviar a qualquer conversor, veja se ele guarda o PDF, por quanto tempo e se dá para apagar.</p>''')}


def guia(k):
    t, d, corpo = GUIAS[k]
    outros = ''.join(f'<li><a href="/guias/{x}">{v[0]}</a></li>' for x, v in GUIAS.items() if x != k)
    return moldura(t, d, faixa(t, d, ('/guias', 'Todos os guias')) + f'<div class="miolo leitura"><article class="prosa">{corpo}</article><aside class="lateral"><div class="cartao"><h2>Tem um extrato em PDF agora?</h2><p>Envie, confira o saldo na tela e pague R$ 9,90 só para baixar.</p><a class="botao" href="/#enviar">Enviar o PDF</a></div><div><h2>Outros guias</h2><ul>{outros}</ul></div></aside></div>', '/guias/' + k)


def lista_guias():
    return moldura('Guias sobre extrato, OFX e conciliação', 'Guias curtos para converter extratos em PDF, conferir saldos e importar OFX.', faixa('Guias de extrato, OFX e conciliação', 'Respostas curtas para o que trava o lançamento bancário no escritório.') + '<div class="miolo secao"><ul class="guias">' + ''.join(f'<li><a class="cartao" href="/guias/{k}"><h2>{v[0]}</h2><p>{v[1]}</p><span class="ler">Ler o guia{ic("arrow-right")}</span></a></li>' for k, v in GUIAS.items()) + '</ul></div>' + FECHO, '/guias')


def ofx_excel():
    perguntas = [('O arquivo vai para algum servidor?', 'Não. A leitura acontece no seu navegador, e o arquivo não sai do computador. Dá para usar até sem internet depois que a página abre.'),
                 ('Posso abrir vários OFX de uma vez?', 'Sim. Eles saem juntos em uma planilha, em ordem de data, com uma coluna que diz de qual arquivo veio cada linha.'),
                 ('Serve para OFX de cartão de crédito?', 'Sim, quando o banco entrega a fatura em OFX. Os valores saem com o sinal que veio no arquivo.'),
                 ('E se o meu extrato for PDF?', 'Aí o caminho é outro: o <a href="/">conversor de extrato em PDF</a> lê o arquivo, confere o saldo e gera o OFX e o Excel. Conferir é grátis, e baixar custa R$ 9,90.')]
    dados = json.dumps({'@context': 'https://schema.org', '@type': 'WebApplication', 'name': 'OFX para Excel', 'url': f'{SITE}/ofx-para-excel', 'applicationCategory': 'BusinessApplication', 'operatingSystem': 'Web', 'offers': {'@type': 'Offer', 'price': '0', 'priceCurrency': 'BRL'}}, ensure_ascii=False)
    return moldura('Abrir OFX e converter em Excel, grátis', 'Abra um ou vários arquivos OFX no navegador, veja os lançamentos e baixe em Excel ou CSV. Grátis, sem cadastro e sem enviar o arquivo.', f'''<section class="abre"><div class="miolo"><div class="frase"><h1>Abrir OFX e converter em Excel</h1><p class="apoio">Grátis e sem cadastro. O arquivo é lido no seu navegador e não sai do computador.</p></div>
<section class="solta local" aria-label="Abrir OFX"><label class="alvo" for="ofx"><span class="grandeic">{ic("table")}</span><strong>Solte o arquivo OFX aqui</strong><span>Um ou vários de uma vez</span><span class="botao grande">Escolher os arquivos</span><input type="file" id="ofx" multiple accept=".ofx,.OFX,application/x-ofx,text/plain"></label><p id="aviso" role="status"></p></section><section id="saida" class="saida-ofx" aria-label="Lançamentos" hidden></section></div></section>
<div class="miolo leitura"><article class="prosa"><h2>O que vem na planilha</h2><p>Uma linha por lançamento, com data, histórico, documento, entrada, saída, valor, banco, conta e o código único que o banco deu. As datas e os valores saem como data e número, prontos para somar e filtrar.</p><h2>Lançamento repetido</h2><p>Quando dois arquivos cobrem os mesmos dias, a página avisa quais lançamentos se repetem e tira a repetição, se você quiser. É a causa mais comum de <a href="/guias/saldo-do-ofx-nao-bate">saldo que não bate</a> depois da importação.</p><h2>Perguntas comuns</h2>{"".join(f"<h3>{p}</h3><p>{r}</p>" for p, r in perguntas)}</article>
<aside class="lateral"><div class="cartao"><h2>Só tem o PDF?</h2><p>Envie o extrato em PDF e confira os lançamentos e o saldo de graça.</p><a class="botao" href="/#enviar">Enviar o PDF</a></div><div><h2>Guias</h2><ul><li><a href="/guias/o-que-e-arquivo-ofx">O que é um arquivo OFX</a></li><li><a href="/guias/saldo-do-ofx-nao-bate">O saldo do OFX não bate</a></li><li><a href="/guias/extrato-pdf-para-excel">Extrato em PDF para Excel</a></li></ul></div></aside></div>''', '/ofx-para-excel', extra=f'<script type="application/ld+json">{dados}</script><script src="/tela/ofx.js?{VERSAO}" defer></script>')


def fatura():
    perguntas = [('Quais faturas já foram testadas?', 'Com faturas de verdade: Banco do Brasil, Caixa e Sem Parar, uma de cada, com 159 lançamentos no total. O total fechou nas três. Nubank, Itaú, Bradesco, Santander e Inter foram testados só com modelos do leiaute.'),
                 ('Compra parcelada entra inteira?', 'Não. Entra só a parcela desta fatura, com o número dela no nome. As próximas parcelas, que alguns bancos listam no fim, ficam de fora.'),
                 ('E compra em dólar?', 'Usamos o valor em reais, que é o que entra no total. O IOF sai em linha própria, como na fatura.'),
                 ('Por que a compra aparece negativa?', 'Porque é saída. O pagamento da fatura anterior e os estornos aparecem positivos. O arquivo OFX sai no formato próprio de cartão de crédito.'),
                 ('Quanto custa?', 'O mesmo do extrato: R$ 9,90 por fatura ou R$ 39,90 por dez, que você usa em faturas ou extratos. Conferir é grátis.')]
    dados = json.dumps({'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [{'@type': 'Question', 'name': p, 'acceptedAnswer': {'@type': 'Answer', 'text': r}} for p, r in perguntas]}, ensure_ascii=False)
    return moldura('Fatura de cartão em PDF para Excel e OFX', 'Converta a fatura do cartão de crédito em PDF para Excel, OFX ou CSV. Os lançamentos são somados e comparados com o total antes de você pagar.', f'''<section class="abre"><div class="miolo"><div class="frase"><h1>Fatura de cartão em PDF para Excel e OFX</h1><p class="apoio">Envie a fatura e veja se a soma dos lançamentos bate com o total. Você paga R$ 9,90 só se quiser baixar.</p></div>{ENVIO}</div></section>
<div class="miolo leitura"><article class="prosa"><h2>A conta que fazemos</h2><p>A fatura não imprime saldo linha a linha. O que ela tem é o total. Então somamos tudo e comparamos:</p>{tabela(['Na fatura', 'Valor'], [['Fatura anterior', '2.000,00'], ['Pagamento recebido', '-2.000,00'], ['Compras e encargos', '1.764,23'], ['Estornos', '-54,10'], ['Total desta fatura', '1.710,13']], (1,))}<p class="nota">Valores fictícios.</p><p>Se der diferença, a tela mostra de quanto é, e você corrige ou inclui a linha antes de baixar.</p>
<h2>O que costuma dar errado</h2><ul><li><b>Duas colunas na mesma página.</b> As compras da direita se misturam com as da esquerda.</li><li><b>Parcelas futuras.</b> A lista das próximas faturas entra como se fosse desta.</li><li><b>Dólar e real na mesma linha.</b> O valor em dólar vira o valor da compra.</li><li><b>Estorno somado como compra.</b> O sinal de menos vem antes, depois ou no lugar de uma letra, conforme o banco.</li></ul>
<h2>Para a contabilidade</h2><p>Na planilha, as compras saem na coluna de saída, com data, nome do estabelecimento e valor em formato de número. Outra aba soma as compras por estabelecimento. A compra parcelada mantém a data original, como o banco imprime. No sistema, importe o OFX na conta do cartão, e não na conta corrente.</p>
<h2>Perguntas comuns</h2>{"".join(f"<h3>{p}</h3><p>{r}</p>" for p, r in perguntas)}</article>
<aside class="lateral"><div class="cartao"><h2>Confira a sua agora</h2><p>O PDF é lido e descartado. Não precisa de cadastro para conferir.</p><a class="botao" href="#enviar">Enviar a fatura</a></div><div><h2>Veja também</h2><ul><li><a href="/">Extrato de conta em PDF para OFX</a></li><li><a href="/ofx-para-excel">OFX para Excel, grátis</a></li><li><a href="/guias/extrato-digitalizado">Papel digitalizado</a></li></ul></div></aside></div>''', '/fatura-de-cartao', extra=f'<script type="application/ld+json">{dados}</script>')


FATURAS = {'banco-do-brasil': 'O total fechou no teste com uma fatura de verdade, de 74 lançamentos.', 'caixa': 'O total fechou no teste com uma fatura de verdade, de 35 lançamentos.', **{k: 'Por enquanto, o teste foi só com um modelo do leiaute.' for k in ('nubank', 'itau', 'bradesco', 'santander', 'inter')}}


def banco(k):
    nome, codigo, (selo, feito), papel, cab, linhas, dir, erros, dica = BANCOS[k]
    outros = ''.join(f'<li><a href="/bancos/{x}">{b[0]}</a></li>' for x, b in BANCOS.items() if x != k)
    d = f'Converta o extrato em PDF do {nome} em OFX, Excel ou CSV. Veja como o extrato é por dentro, o que costuma dar errado e confira o saldo antes de pagar.' if k != 'caixa' else 'Converta o extrato em PDF da Caixa em OFX, Excel ou CSV. Veja como o extrato é por dentro, o que costuma dar errado e confira o saldo antes de pagar.'
    de = 'da Caixa' if k == 'caixa' else f'do {nome}'
    dados = json.dumps({'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [{'@type': 'ListItem', 'position': 1, 'name': 'Extrato em OFX', 'item': SITE + '/'}, {'@type': 'ListItem', 'position': 2, 'name': nome, 'item': f'{SITE}/bancos/{k}'}]}, ensure_ascii=False)
    return moldura(f'Extrato {de} em PDF para OFX e Excel', d, f'''<section class="abre"><div class="miolo"><div class="frase"><h1>Extrato {de} em PDF para OFX e Excel</h1><p class="apoio">Envie o PDF e confira os lançamentos e o saldo de graça. Você paga R$ 9,90 só se quiser baixar.</p></div>{ENVIO}</div></section>
<div class="miolo leitura"><article class="prosa"><h2>Como é o PDF {de}</h2><p>{papel}</p>{tabela(cab, linhas, dir)}<p class="nota">Linhas fictícias, montadas no formato do extrato.</p>
<h2>O que costuma dar errado</h2><ul>{''.join(f'<li><b>{t}.</b> {x}</li>' for t, x in erros)}</ul><h2>Como lemos</h2><p>{dica}</p>
<h2>Fatura de cartão {de}</h2><p>{"Também lemos a <a href='/fatura-de-cartao'>fatura do cartão em PDF</a>. " + FATURAS[k] if k in FATURAS else "Também lemos <a href='/fatura-de-cartao'>fatura de cartão em PDF</a>, mas ainda não testamos com a deste banco. A conferência na tela mostra se a soma bate."}</p>
<h2>O que já testamos</h2><p><b>{selo}.</b> {feito} Bancos mudam o leiaute sem avisar. Por isso, a conferência na tela vem antes do pagamento.</p>
<h2>Antes de converter</h2><p>Veja se o internet banking já oferece OFX para o período. Se oferecer, use o do banco, que é grátis. No arquivo OFX, o código deste banco é {codigo}.</p></article>
<aside class="lateral"><div class="cartao"><h2>Confira o seu agora</h2><p>O PDF é lido e descartado. Não precisa de cadastro para conferir.</p><a class="botao" href="#enviar">Enviar o PDF</a></div><div><h2>Outros bancos</h2><ul>{outros}</ul></div><div><h2>Guias</h2><ul><li><a href="/guias/saldo-do-ofx-nao-bate">O saldo do OFX não bate</a></li><li><a href="/guias/extrato-digitalizado">Extrato digitalizado</a></li></ul></div></aside></div>''', f'/bancos/{k}', extra=f'<script type="application/ld+json">{dados}</script>')


def termos():
    return moldura('Termos de uso | Extrato em OFX', 'O que o Extrato em OFX faz, quanto custa, quando o dinheiro volta e por quanto tempo o arquivo enviado fica guardado.', faixa('Termos de uso', 'Atualizados em 23/12/2026.') + f'''<div class="miolo leitura so"><article class="prosa">{OPERADOR and f'<p>{html.escape(OPERADOR)}</p>'}
<h2>O serviço</h2><p>O Extrato em OFX lê extratos de conta corrente e faturas de cartão em PDF, JPG ou PNG e gera arquivos OFX, Excel e CSV. A leitura é automática e pode errar. Você deve conferir os lançamentos antes de baixar e antes de usar os arquivos.</p>
<h2>Preço</h2><p>R$ 9,90 por 1 extrato ou R$ 39,90 por 10. Uma fatura de cartão conta como um extrato. É compra avulsa, sem renovação. Cada PDF liberado usa 1 extrato e pode ser baixado várias vezes por 7 dias, contados da liberação. Dá para corrigir as linhas de um extrato liberado, mas não para trocá-lo por outro. Extratos comprados e não usados não vencem.</p>
<h2>Cancelamento e devolução</h2><p>Um pedido não pago pode ser cancelado na sua conta. Você pode desistir da compra em até 7 dias e receber o valor de volta. Se o arquivo não servir para o seu sistema, avise nesse prazo pelo suporte.</p>
<h2>Seu uso</h2><p>Envie só extratos seus ou de quem autorizou você. Não tente acessar dados de outras pessoas nem sobrecarregar o serviço.</p>
<h2>Responsabilidade</h2><p>O serviço não substitui a conferência de um profissional de contabilidade. Nada aqui reduz os direitos previstos no Código de Defesa do Consumidor.</p></article></div>''', '/termos')


def privacidade():
    return moldura('Privacidade | Extrato em OFX', 'Que dados o Extrato em OFX usa, por quanto tempo guarda e como apagar. O PDF enviado é lido e descartado.', faixa('Política de privacidade', 'Atualizada em 22/12/2026.') + f'''<div class="miolo leitura so"><article class="prosa">{OPERADOR and f'<p>{html.escape(OPERADOR)}</p>'}
<h2>O que guardamos</h2>{tabela(['Dado', 'Para quê', 'Por quanto tempo'], [['PDF do extrato', 'Ler os lançamentos', 'Só durante a leitura. Não é gravado'], ['Lançamentos lidos e nome do arquivo', 'Mostrar, corrigir e baixar', '7 dias depois do envio ou da liberação, ou até você apagar'], ['Nome, e-mail, WhatsApp e senha embaralhada', 'Sua conta e o seu pedido', 'Até você apagar a conta'], ['Compras', 'Entrega e obrigações fiscais', 'Pelo prazo legal, sem o seu nome depois que a conta é apagada'], ['Banco e resultado da leitura, sem lançamentos', 'Melhorar o leitor', 'Sem prazo, porque não identifica ninguém'], ['Contagem de visitas por página e origem', 'Saber o que funciona', 'Sem prazo, porque não identifica ninguém']])}
<p>Mensagens enviadas pelo suporte são apagadas em até 6 meses depois de resolvidas. Cópias de segurança diárias podem conter esses dados por até 8 dias além do prazo.</p>
<h2>Base legal</h2><p>Tratamos os dados para executar o serviço que você pediu e para cumprir obrigações legais, conforme a LGPD. Se o extrato é de um cliente seu, você responde pela autorização dele e nós atuamos como operadores.</p>
<h2>Com quem compartilhamos</h2><p>Com a Cloudflare, que protege o tráfego do site{", e com o Asaas, que processa o pagamento" if MODO == "asaas" else ""}. Não vendemos dados e não usamos seus extratos para treinar inteligência artificial.</p>
<h2>Cookies</h2><p>Usamos dois, ambos necessários: um mantém sua sessão e outro liga o extrato enviado ao seu navegador antes do cadastro. Não há cookie de publicidade.</p>
<h2>Seus direitos</h2><p>Você pode ver, corrigir e apagar seus dados na conta, na hora. Para outros pedidos, use o <a href="/suporte">suporte</a>.</p></article></div>''', '/privacidade')


def suporte():
    dicas = ''.join(f'<li><span class="fichaic">{ic(i)}</span><div><h2>{h}</h2><p>{p}</p></div></li>' for i, h, p in [('landmark', 'Diga o banco', 'O nome do banco e o que saiu errado já bastam para começar.'), ('lock', 'Não envie o extrato por aqui', 'Nem o PDF, nem senhas. Se for preciso, combinamos outro jeito.'), ('refresh-cw', 'O sistema recusou o OFX?', 'Avise em até 7 dias: ajustamos o arquivo ou devolvemos o valor.')])
    return moldura('Suporte | Extrato em OFX', 'Fale com o suporte do Extrato em OFX: extrato que não foi lido, saldo que não fecha, pagamento ou acesso à conta.', faixa('Como podemos ajudar?', 'Conte o que aconteceu e deixe um contato para a resposta.') + f'''<div class="miolo ajuda-duas"><form class="contato cartao"><label class="campo">Seu nome<input name="nome" autocomplete="name" required maxlength="120"></label><label class="campo">E-mail ou WhatsApp<input name="contato" required minlength="6" maxlength="200"></label><label class="campo">O que aconteceu?<textarea name="mensagem" rows="5" maxlength="3000"></textarea></label><label class="mel" aria-hidden="true">Não preencha<input name="site" tabindex="-1" autocomplete="off"></label><button class="botao">Enviar mensagem</button><p role="status" class="ok"></p><p class="nota">Usamos o contato só para responder. Veja a <a href="/privacidade">política de privacidade</a>.</p></form><ul class="dicas">{dicas}</ul></div>''', '/suporte')


PAGINAS = {'/': inicio, '/fatura-de-cartao': fatura, '/guias': lista_guias, '/ofx-para-excel': ofx_excel, '/termos': termos, '/privacidade': privacidade, '/suporte': suporte, **{'/guias/' + k: (lambda k=k: guia(k)) for k in GUIAS}, **{'/bancos/' + k: (lambda k=k: banco(k)) for k in BANCOS}}
ENDERECOS = set(PAGINAS)
PRONTAS = {k: f() for k, f in PAGINAS.items()}
PRONTAS['app'] = moldura('Extrato em OFX', 'Confira e baixe o seu extrato.', '<p class="carregando">Carregando…</p><noscript>Ative o JavaScript para conferir o extrato.</noscript>', '/conta', app=True)
PRONTAS['404'] = moldura('Página não encontrada', 'Esta página não existe.', faixa('Esta página não existe', 'O endereço mudou ou foi digitado errado.') + '<div class="miolo secao acoes"><a class="botao" href="/">Enviar um extrato</a><a class="leve" href="/guias">Ver os guias</a></div>', '/', app=False).replace('<link rel="canonical"', '<meta name="robots" content="noindex"><link rel="canonical"')


def resposta(nome, codigo=200):
    return HTMLResponse(PRONTAS[nome], codigo, {'Cache-Control': 'no-cache, no-transform'})


for _c in PAGINAS:
    rotas.add_api_route(_c, (lambda c: lambda: resposta(c))(_c), methods=['GET', 'HEAD'])


@rotas.get('/conta')
@rotas.get('/conferir')
@rotas.get('/conferir/{ident}')
def tela_app():
    return resposta('app')


@rotas.get('/robots.txt')
def robos():
    return Response(f'User-agent: *\nDisallow: /api/\nDisallow: /conta\nDisallow: /conferir\nSitemap: {SITE}/sitemap.xml\n', media_type='text/plain')


@rotas.get('/sitemap.xml')
def mapa():
    return Response('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + ''.join(f'<url><loc>{SITE}{p}</loc></url>' for p in PAGINAS) + '</urlset>', media_type='application/xml')


@rotas.get(f'/{INDEXNOW}.txt')
def indexnow():
    return Response(INDEXNOW, media_type='text/plain')


TIPOS = {f.name for f in TELA.iterdir()}


@rotas.get('/tela/{nome}')
def arquivo(nome: str):
    if nome not in TIPOS:
        return Response(status_code=404)
    return FileResponse(TELA / nome, headers={'Cache-Control': 'public, max-age=31536000, immutable' if nome.endswith(('.css', '.js', '.woff2')) else 'public, max-age=86400'})
