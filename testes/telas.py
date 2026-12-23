"""Usa o produto no navegador como um cliente e fotografa. Uso: telas.py URL. Roda no contêiner do Playwright."""
import secrets
import sys

from playwright.sync_api import sync_playwright

U, SAIDA = sys.argv[1], '/saida/'
adm = next(l.split('=', 1)[1] for l in open('/cred').read().splitlines() if l.startswith('EXTRATO_SENHA='))
ruim, todas = [], []
with sync_playwright() as p:
    b = p.chromium.launch(args=['--lang=pt-BR'], env={'LANGUAGE': 'pt_BR', 'LANG': 'pt_BR.UTF-8'})

    def nova(larg, alt, calmo=False):
        c = b.new_context(viewport={'width': larg, 'height': alt}, locale='pt-BR', timezone_id='America/Sao_Paulo', reduced_motion='reduce' if calmo else 'no-preference')
        g = c.new_page()
        g.erros = []
        todas.append(g)
        g.on('console', lambda m: g.erros.append(m.text) if m.type == 'error' and '401' not in m.text else None)
        g.on('pageerror', lambda e: g.erros.append(str(e)))
        g.on('dialog', lambda d: d.accept())
        return g
    sobra = lambda g: g.evaluate('document.documentElement.scrollWidth - innerWidth')
    def solto(g):
        achado = g.evaluate("(document.body.innerText.match(/.*\\b(null|undefined|NaN)\\b.*/) || [''])[0]")
        if achado:
            print('FALHA texto solto em', g.url, '|', achado[:120]); ruim.append(g.url)
    email, senha = f'tela-{secrets.token_hex(4)}@teste.vinco.dev.br', secrets.token_hex(8)
    g = nova(1200, 850)
    cheio = [1, 1]
    g.route('**/api/extratos', lambda r: r.fulfill(status=503, body='{}') if r.request.method == 'POST' and cheio and cheio.pop() else r.continue_())
    g.goto(U + '/'); g.set_input_files('#pdf', '/pdfs/x-demonstracao.pdf'); g.wait_for_selector('text=O seu entra em instantes')
    g.wait_for_url('**/conferir/**'); g.erros[:] = [e for e in g.erros if '503' not in e]  # as duas recusas simuladas
    g.wait_for_url('**/conferir/**'); g.wait_for_selector('.aviso:has-text("O saldo bate em todo o extrato")'); solto(g); g.screenshot(path=SAIDA + 'conferir.png')
    l = g.locator('tr:has-text("BOLETO ENERGIA")'); l.locator('text=Editar').click()
    g.fill('[aria-label^="Valor"]', '845,17'); g.click('text="Salvar"'); g.wait_for_selector('text=Um trecho não fecha'); solto(g); g.screenshot(path=SAIDA + 'diverge.png', full_page=True)
    print('linhas marcadas', g.locator('tr.ruim').count())
    g.locator('tr:has-text("BOLETO ENERGIA")').locator('text=Editar').click(); g.fill('[aria-label^="Valor"]', '-845,17'); g.click('text="Salvar"'); g.wait_for_selector('text=O saldo bate em todo o extrato')
    g.locator('tr:has-text("ALUGUEL")').locator('text=Editar').click(); g.click('text=Inserir abaixo'); g.fill('[aria-label=Histórico]', 'LINHA NOVA'); g.fill('[aria-label^="Valor"]', '-1,00'); g.click('text="Salvar"'); g.wait_for_selector('text=Um trecho não fecha')
    g.locator('tr:has-text("LINHA NOVA")').locator('text=Editar').click(); g.click('text="Excluir"'); g.wait_for_selector('text=O saldo bate em todo o extrato'); print('editou, inseriu e excluiu')
    g.click('text=Baixar por R$ 9,90'); g.wait_for_selector('text=Crie sua conta')
    for n, v in (('nome', 'Conta de Teste'), ('email', email), ('senha', senha)):
        g.fill(f'[name={n}]', v)
    g.check('[name=aceite]'); g.screenshot(path=SAIDA + 'cadastro.png'); g.click('form button'); g.wait_for_selector('text=Escolha como liberar'); solto(g); g.screenshot(path=SAIDA + 'compra.png')
    a = nova(1200, 900)
    a.goto(U + '/conta?entrar'); a.fill('[name=email]', 'admin@vinco.dev.br'); a.fill('[name=senha]', adm); a.click('form button'); a.wait_for_selector('text=De onde vêm as visitas'); a.screenshot(path=SAIDA + 'vendas.png', full_page=True)
    a.locator(f'li:has-text("{email}")').last.locator('text=Marcar como teste').click(); a.wait_for_selector('text=disponíveis, teste')
    g.reload(); g.click('text=Comprar 1 extrato'); g.wait_for_selector('text=Pedido de 1 extrato'); solto(g); g.screenshot(path=SAIDA + 'pedido.png'); g.click('text=Simular pagamento')
    g.wait_for_selector('text=Usar 1 dos seus'); print('pagou e voltou ao extrato'); g.click('text=Usar 1 dos seus'); g.wait_for_selector('text=Liberado.')
    for t in ('OFX', 'Excel'):
        with g.expect_download() as d:
            g.click(f'text=Baixar {t}')
        print('baixou', d.value.suggested_filename)
    print('computador: sobra', sobra(g), g.erros, 'admin', sobra(a), a.erros)
    m = nova(375, 812); m.goto(U + '/'); m.click('text=Ver com um extrato de exemplo'); m.wait_for_url('**/conferir/**'); m.wait_for_selector('.aviso:has-text("O saldo bate")'); m.wait_for_timeout(300); m.screenshot(path=SAIDA + 'celular-conferir.png', full_page=True)
    g.goto(g.url); g.wait_for_selector('.lanc tr'); g.locator('tr:has-text("ALUGUEL")').locator('text=Editar').click(); g.fill('[aria-label=Histórico]', 'NÃO PERDER'); g.locator('.conta input').first.fill('4321'); g.locator('.conta input').first.press('Tab'); g.wait_for_selector('text="Salvo."')
    if g.locator('tr.edita [aria-label=Histórico]').input_value() != 'NÃO PERDER':
        ruim.append('perdeu a linha em edição')
    m.locator('text=Editar').nth(2).click(); m.screenshot(path=SAIDA + 'celular-editar.png'); print('celular: sobra', sobra(m), m.erros)
    m.goto(U + '/'); m.set_input_files('#pdf', '/pdfs/d-folha.pdf'); m.wait_for_url('**/conferir/**'); m.wait_for_selector('text=Lido de uma digitalização'); solto(m); m.screenshot(path=SAIDA + 'celular-digitalizado.png', full_page=True); print('leu a digitalização na tela: sobra', sobra(m))
    g.goto(U + '/conta'); g.locator('form:has-text("Sua senha") [name=senha]').fill(senha); g.click('text=Apagar minha conta'); g.wait_for_url(U + '/'); print('apagou a conta')
    for larg in (1200, 390):
        o = nova(larg, 844); o.goto(U + '/ofx-para-excel')
        cab = 'OFXHEADER:100\n\n<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><BANKACCTFROM><BANKID>001<ACCTID>123-4</BANKACCTFROM><BANKTRANLIST>'
        l = lambda d, v, f, m: f'<STMTTRN><TRNTYPE>OTHER<DTPOSTED>{d}120000[-3:BRT]<TRNAMT>{v}<FITID>{f}<NAME>{m[:10]}<MEMO>{m}</STMTTRN>'
        um = cab + l('20261103', '3200.00', 'a1', 'PIX RECEBIDO JOÃO & CIA'.replace('&', '&amp;')) + l('20261104', '-1.234,56', 'a2', '=SOMA(1;2)') + '</BANKTRANLIST></STMTRS></OFX>'
        dois = cab + l('20261104', '-1234.56', 'a2', '=SOMA(1;2)') + l('20261101', '-10', 'a3', 'TARIFA') + '</BANKTRANLIST></STMTRS></OFX>'
        o.set_input_files('#ofx', [{'name': 'um.ofx', 'mimeType': 'text/plain', 'buffer': um.encode('cp1252')}, {'name': 'dois.ofx', 'mimeType': 'text/plain', 'buffer': dois.encode()}, {'name': 'x.pdf', 'mimeType': 'application/pdf', 'buffer': b'%PDF'}])
        o.wait_for_selector('text=1 lançamento aparece mais de uma vez'); o.click('text=Tirar os repetidos'); o.wait_for_selector('.resumo >> text="3"'); solto(o); o.screenshot(path=SAIDA + f'ofx-{larg}.png', full_page=True)
        for t, n in (('Excel', 'extratos.xlsx'), ('CSV', 'extratos.csv')):
            with o.expect_download() as d:
                o.click(f'text=Baixar {t}')
            d.value.save_as(SAIDA + n)
        if 'JOÃO & CIA' not in o.inner_text('#saida') or 'x.pdf' not in o.inner_text('#aviso') or sobra(o) > 0:
            ruim.append('ofx para excel')
        t = nova(larg, 844); t.goto(U + '/'); t.set_input_files('#pdf', ['/pdfs/x-demonstracao.pdf', '/pdfs/d-folha.pdf', '/cred']); t.wait_for_selector('text=2 de 3 lidos', timeout=90000); solto(t); t.screenshot(path=SAIDA + f'lote-{larg}.png')
        t.erros[:] = [x for x in t.erros if '400' not in x]  # o terceiro arquivo é recusado de propósito
        t.click('text=Conferir os extratos lidos'); t.wait_for_selector('text=2 extratos lidos'); solto(t); t.screenshot(path=SAIDA + f'varios-{larg}.png', full_page=True); print('vários', larg, 'sobra', sobra(t), t.locator('.barra').inner_text())
    v = nova(1200, 630, True); v.goto(U + '/'); v.wait_for_timeout(300); v.screenshot(path=SAIDA + 'capa.png')
    for n, l, alt in (('inicio', 1440, 900), ('inicio-celular', 390, 844), *((f'{w} px', w, 800) for w in (320, 360, 768, 834, 1024))):
        v = nova(l, alt, True)
        for c in ('/', '/guias', '/guias/o-que-e-arquivo-ofx', '/guias/extrato-digitalizado', '/bancos/banco-do-brasil', '/bancos/bradesco', '/bancos/inter', '/ofx-para-excel', '/guias/saldo-do-ofx-nao-bate', '/privacidade', '/suporte'):
            v.goto(U + c); s = sobra(v); solto(v)
            if s > 0 or v.erros:
                print('FALHA', n, c, 'sobra', s, v.erros[:3]); ruim.append(c); v.erros.clear()
            if (c == '/' or 'ofx-nao' in c) and l in (390, 1440):
                v.wait_for_timeout(300); v.screenshot(path=SAIDA + n + ('' if c == '/' else '-guia') + '.png', full_page=True)
    ruim += [e for g in todas for e in g.erros]
    print('falhas de tela:', len(ruim), ruim[:5])
raise SystemExit(bool(ruim))
