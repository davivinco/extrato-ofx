'use strict';
const V = new URL(document.currentScript.src).search, menu = document.getElementById('menu'), fimtopo = document.getElementById('fimtopo');
const ic = n => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), u = document.createElementNS('http://www.w3.org/2000/svg', 'use'); s.setAttribute('class', 'ic'); s.setAttribute('aria-hidden', 'true'); u.setAttribute('href', '/tela/icones.svg' + V + '#' + n); s.append(u); return s; };
const avisar = t => { document.querySelector('.recadinho')?.remove(); const r = el('p', { className: 'recadinho', role: 'alert' }, t); document.body.append(r); setTimeout(() => r.remove(), 6000); };
const bloco = (...x) => el('div', { className: 'quadro' }, ...x);
const cabecalho = (logado, onde) => { menu.replaceChildren(el('a', { href: '/' }, 'Enviar extrato'), logado && el('a', { href: '/conta', ...(onde === 'conta' && { 'aria-current': 'page' }) }, 'Meus extratos') || ''); fimtopo.replaceChildren(logado ? fazer('Sair', async () => { await api('POST', 'sair'); location.href = '/'; }, 'leve') : el('a', { className: 'entrar', href: '/conta?entrar' }, 'Entrar')); };
const raiz = document.getElementById('conteudo'), busca = new URLSearchParams(location.search);
const el = (t, p = {}, ...f) => { const e = document.createElement(t); for (const [k, v] of Object.entries(p)) if (k.startsWith('on')) e.addEventListener(k.slice(2), v); else if (k in e && k !== 'list') e[k] = v; else e.setAttribute(k, v); e.append(...f.flat().filter(x => x != null && x !== false)); return e; };
const api = async (m, c, d) => {
  let r;
  try { r = await fetch('/api/' + c, { method: m, headers: { 'x-vinco': '1', ...(d && { 'content-type': 'application/json' }) }, body: d && JSON.stringify(d) }); } catch { throw Object.assign(new Error('Sem conexão. Tente de novo.'), { status: 0 }); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(j.erro || 'Algo deu errado. Tente de novo.'), { status: r.status });
  return j;
};
const reais = c => c == null ? 'não impresso' : (c / 100).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
const dia = d => d.slice(0, 10).split('-').reverse().join('/'), diaLocal = d => new Date(d).toLocaleDateString('pt-BR');
const quando = d => new Date(d).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' });
// Formata enquanto a pessoa digita e mantém o cursor depois do mesmo algarismo.
const mascara = f => e => { const c = e.target, fim = c.value.slice(c.selectionEnd).replace(/\D/g, '').length, v = f(c.value); if (v === c.value) return; c.value = v; let p = v.length; for (let n = fim; n > 0 && p > 0; p--) if (/\d/.test(v[p - 1])) n--; while (p > 0 && /\D/.test(v[p - 1])) p--; c.setSelectionRange(p, p); };
const fone = v => { if (/^\s*\+(?!55)/.test(v)) return v; let d = v.replace(/\D/g, ''); if (d.length > 11 && d.startsWith('55') || /^\s*\+55/.test(v)) d = d.slice(2); d = d.replace(/^0+/, '').slice(0, 11); if (d.length < 3) return d; const m = d.length > 10 ? 7 : 6; return `(${d.slice(0, 2)}) ${d.slice(2, m)}${d.length > m ? '-' + d.slice(m) : ''}`; };
const documento = v => { const d = v.replace(/\D/g, '').slice(0, 14); return d.length < 12 ? d.replace(/^(\d{3})(\d)/, '$1.$2').replace(/^(\d{3}\.\d{3})(\d)/, '$1.$2').replace(/^(\d{3}\.\d{3}\.\d{3})(\d)/, '$1-$2') : d.replace(/^(\d\d)(\d{3})(\d{3})(\d{4})(\d*)$/, (_, a, b, c, e, f) => `${a}.${b}.${c}/${e}${f && '-' + f}`); };
const campo = (rotulo, p, ajuda) => el('label', { className: 'campo' }, rotulo, el('input', p), ajuda && el('small', {}, ajuda));
const fazer = (texto, f, classe = 'botao') => el('button', { type: 'button', className: classe, onclick: async e => { const b = e.currentTarget; b.disabled = true; try { await f(); } catch (x) { avisar(x.message); } b.disabled = false; } }, texto);
const ficha = (campos, botao, f) => { const s = el('p', { className: 'erro', role: 'alert' }), b = el('button', { className: botao.startsWith('Apagar') ? 'leve perigo' : 'botao' }, botao); return el('form', { className: 'ficha', onsubmit: async e => { e.preventDefault(); b.disabled = true; s.textContent = ''; try { await f(Object.fromEntries(new FormData(e.target)), e.target); } catch (x) { s.textContent = x.message; } b.disabled = false; } }, campos, b, s); };

// Conferência do extrato
async function conferir(id) {
  let x;
  try { x = await api('GET', 'extratos/' + id); } catch (e) { raiz.replaceChildren(el('section', { className: 'area' }, el('h1', {}, 'Extrato não encontrado'), el('p', {}, e.message), el('p', { className: 'lado' }, el('a', { className: 'botao', href: '/' }, 'Enviar um extrato'), el('a', { className: 'leve', href: '/conta?volta=' + id }, 'Entrar na conta')))); return; }
  document.title = x.nome + ' | Extrato em OFX';
  const estado = el('p', { role: 'status', className: 'nota' }), topo = el('div'), resumo = el('div', { className: 'resumo' }), corpo = el('tbody'), barra = el('div', { className: 'barra' });
  const salvar = async (linhas = true) => { estado.className = 'nota'; estado.textContent = 'Salvando…'; try { const r = await api('PUT', 'extratos/' + id, { itens: x.itens, conta: x.conta, marca: x.marca }); x.resumo = r.resumo; x.marca = r.marca; estado.className = 'ok'; estado.textContent = 'Salvo.'; pintar(linhas); return true; } catch (e) { estado.className = 'erro'; estado.textContent = e.message; return false; } };
  const cartao = x.conta.tipo === 'fatura', vira = v => v ? -v : v;
  const pintar = (linhas = true) => {
    const r = x.resumo, n = r.lancamentos, erro = r.erros[0];
    const [classe, titulo, texto] = (cartao ? {
      confere: ['bom', 'A soma bate com o total da fatura', `Somamos os ${n} lançamentos e deu o total impresso: ${reais(vira(r.final))}.`],
      'sem-saldo': ['', 'Não achamos o total desta fatura', 'Sem ele, não há como conferir a soma. Compare os valores abaixo com os do papel.'],
      diverge: ['mau', 'A soma não bate com o total da fatura', erro && `O total impresso é ${reais(vira(erro.esperado))} e a soma dá ${reais(vira(erro.calculado))}. Diferença de ${reais(Math.abs(erro.esperado - erro.calculado))}. Procure um lançamento desse valor que falta, sobra ou está com o sinal trocado.`]
    } : null)?.[r.situacao] || {
      confere: ['bom', 'O saldo bate em todo o extrato', `Refizemos a conta entre os ${r.pontos + 1} saldos impressos e os ${n} lançamentos fecham.`],
      parcial: ['', 'O saldo bate onde há saldo impresso', `${r.cobertos} de ${n} lançamentos ficam entre saldos impressos e fecham. Confira os outros a olho.`],
      'sem-saldo': ['', 'Este extrato não imprime saldo', 'Não há como refazer a conta. Compare os totais abaixo com os do banco.'],
      diverge: ['mau', r.erros.length === 1 ? 'Um trecho não fecha com o saldo' : `${r.erros.length} trechos não fecham com o saldo`, erro && `Em ${dia(erro.data)}, o extrato diz ${reais(erro.esperado)} e a soma dá ${reais(erro.calculado)}. Diferença de ${reais(Math.abs(erro.esperado - erro.calculado))}. As linhas estão marcadas na tabela.`]
    }[r.situacao];
    topo.replaceChildren(el('div', { className: 'aviso ' + classe }, el('h2', {}, titulo), el('p', {}, texto), erro && !cartao && el('p', {}, fazer('Ir para as linhas marcadas', () => corpo.querySelector('.ruim')?.scrollIntoView({ block: 'center' }), 'leve'))), ...(x.imagem ? [imagem()] : []));
    resumo.replaceChildren(...(cartao ? [['Lançamentos', n], ['Fatura anterior', reais(vira(r.inicial))], ['Pagamentos e estornos', reais(r.creditos)], ['Compras e encargos', reais(vira(r.debitos))], ['Total da fatura', reais(vira(r.final))]] : [['Lançamentos', n], ['Entradas', reais(r.creditos)], ['Saídas', reais(r.debitos)], ['Saldo inicial', reais(r.inicial)], ['Saldo final', reais(r.final)]]).map(([a, b]) => el('div', {}, a, el('b', {}, String(b)))));
    const ruins = new Set(cartao ? [] : r.erros.flatMap(e => e.linhas));
    if (linhas) corpo.replaceChildren(...x.itens.map((i, k) => linha(i, k, ruins.has(k))));
    barra.replaceChildren(...(x.liberado ? [el('span', {}, x.exemplo ? 'Este é um extrato fictício. O download é livre e traz o exemplo original, sem as suas edições.' : `Liberado. Baixe quantas vezes quiser até ${diaLocal(x.ate)}.`), el('span', { className: 'lado' }, el('a', { className: 'botao', href: `/api/extratos/${id}/extrato.ofx` }, 'Baixar OFX'), el('a', { className: 'leve', href: `/api/extratos/${id}/extrato.xlsx` }, 'Baixar Excel'), el('a', { className: 'leve', href: `/api/extratos/${id}/extrato.csv` }, 'CSV'))]
      : [el('span', {}, r.situacao === 'diverge' ? (cartao ? 'Corrija a diferença antes de pagar.' : 'Corrija as linhas marcadas antes de pagar.') : 'Conferiu? O arquivo sai em OFX, Excel e CSV.'), x.logado && x.creditos ? fazer(`Usar 1 dos seus ${x.creditos} e baixar`, async () => { await api('POST', `extratos/${id}/liberar`); Object.assign(x, await api('GET', 'extratos/' + id)); pintar(); }, 'botao') : el('a', { className: 'botao', href: '/conta?volta=' + id }, 'Baixar por R$ 9,90')]));
  };
  // Digitalização: a conta do saldo não acusa uma linha perdida na ponta. As duas leituras, sim.
  const imagem = () => { const d = x.imagem.duvidas.filter(v => !x.itens.some(i => i.t === 'l' && i.data === v.data && Math.abs(i.valor) === v.valor)); return el('div', { className: 'aviso' }, el('h2', {}, 'Lido de uma digitalização'), el('p', {}, d.length ? 'Lemos cada folha mais de uma vez, e estes valores apareceram só em uma das leituras. Veja no papel se falta algum:' : 'Lemos cada folha mais de uma vez, e os valores coincidiram. Confira no papel o primeiro e o último lançamento.'), d.length ? el('ul', { className: 'duvidas' }, d.map(v => el('li', {}, `${dia(v.data)}: ${reais(v.valor)}`))) : null); };
  const linha = (i, k, ruim) => el('tr', { className: (i.t === 's' ? 's ' : '') + (ruim ? 'ruim' : '') }, el('td', {}, dia(i.data)), el('td', {}, i.desc, i.doc ? el('span', { className: 'nota' }, ' ' + i.doc) : null), el('td', { className: 'n' }, i.t === 'l' ? reais(i.valor) : ''), el('td', { className: 'n' }, i.t === 's' || i.saldo != null ? el('span', { className: 'rotulo' }, cartao ? 'Total ' : 'Saldo ') : null, i.t === 's' ? reais(cartao ? vira(i.valor) : i.valor) : i.saldo != null ? reais(i.saldo) : ''), el('td', {}, el('button', { type: 'button', className: 'leve', 'aria-label': `Editar ${i.desc}`, onclick: e => editar(e.currentTarget.closest('tr'), i, k) }, 'Editar')));
  const editar = (tr, i, k, novo) => {
    const aberta = corpo.querySelector('.edita');
    if (aberta?.dataset.mudou) { avisar('Salve ou volte na linha aberta antes de editar outra.'); aberta.querySelector('input').focus(); return; }
    if (aberta) { pintar(); tr = corpo.children[k]; }
    if (novo) { const l = el('tr'); corpo.children[k - 1].after(l); tr = l; }
    const d = el('input', { type: 'date', value: i.data, 'aria-label': 'Data' }), t = el('input', { value: i.desc, maxLength: 200, 'aria-label': 'Histórico' }), v = el('input', { value: novo ? '' : ((cartao && i.t === 's' ? vira(i.valor) : i.valor) / 100).toFixed(2).replace('.', ','), inputMode: 'text', 'aria-label': 'Valor, negativo para saída', placeholder: '-123,45' });
    const pronto = async () => {
      const b = v.value.replace(/[−–]/g, '-').replace(/[^\d,.-]/g, ''), n = Math.round(Number(b.includes(',') ? b.replace(/\./g, '').replace(',', '.') : b.replace(/\.(?=\d{3}(\D|$))/g, '')) * 100);
      if (!d.value || !Number.isFinite(n) || !b || (!n && i.t === 'l')) { avisar('Confira a data e o valor.'); return; }
      const antes = x.itens; x.itens = [...antes]; x.itens[k] = { ...i, data: d.value, desc: t.value.trim() || 'Lançamento', valor: cartao && i.t === 's' ? vira(n) : n };
      if (novo) { x.itens = [...antes.slice(0, k), x.itens[k], ...antes.slice(k)]; }
      if (!await salvar()) x.itens = antes;
    };
    tr.className = 'edita'; tr.replaceChildren(el('td', {}, d), el('td', {}, t), el('td', {}, v), el('td', {}, fazer('Salvar', pronto, 'leve')), el('td', { className: 'lado' }, fazer('Voltar', () => pintar(), 'link'), novo ? null : fazer('Excluir', async () => { const antes = x.itens; x.itens = antes.filter((_, j) => j !== k); if (!await salvar()) x.itens = antes; }, 'link perigo'), novo || i.t === 's' ? null : fazer('Inserir abaixo', () => editar(null, { t: 'l', data: i.data, desc: '', doc: '', valor: 0 }, k + 1, true), 'link')));
    tr.addEventListener('input', () => { tr.dataset.mudou = 1; }); tr.addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.matches('input')) { e.preventDefault(); pronto(); } });
    t.focus();
  };
  const conta = [['banco', 'Banco'], ...(cartao ? [['conta', 'Final do cartão']] : [['agencia', 'Agência'], ['conta', 'Conta']])].map(([c, r]) => c === 'banco' ? el('label', { className: 'campo' }, r, el('select', { onchange: e => { x.conta.banco = e.target.value; salvar(false); } }, el('option', { value: '' }, 'Outro banco'), Object.entries(x.bancos).map(([k, v]) => el('option', { value: k, selected: k === x.conta.banco }, `${v} (${k})`)))) : campo(r, { value: x.conta[c] || '', maxLength: 20, onchange: e => { x.conta[c] = e.target.value; salvar(false); } }));
  pintar(); cabecalho(x.logado);
  raiz.replaceChildren(el('section', { className: 'area' }, el('h1', {}, 'Confira antes de pagar'), el('p', {}, x.nome, `. Fica guardado até ${diaLocal(x.ate)}. O arquivo enviado já foi descartado.`), topo, resumo, bloco(el('h2', {}, cartao ? 'Dados do cartão no arquivo' : 'Dados da conta no arquivo'), el('div', { className: 'conta' }, conta)), el('div', { className: 'quadro lancamentos' }, el('div', { className: 'lado sep' }, el('h2', {}, 'Lançamentos'), estado),
    el('div', { className: 'rola', tabIndex: 0, role: 'group', ariaLabel: 'Tabela de lançamentos' }, el('table', { className: 'lanc' }, el('thead', {}, el('tr', {}, ['Data', 'Histórico', 'Valor', cartao ? 'Total impresso' : 'Saldo impresso', 'Ações'].map((t, i) => el('th', { className: i === 2 || i === 3 ? 'n' : '' }, t)))), corpo))),
    el('p', { className: 'lado' }, el('a', { className: 'leve', href: '/' }, 'Ler outro extrato'), fazer('Apagar este extrato', async () => { if (confirm('Apagar este extrato e os lançamentos?')) { await api('DELETE', 'extratos/' + id); location.href = '/'; } }, 'link perigo'), el('a', { href: '/suporte' }, 'A leitura saiu errada?')), barra));
}

// Vários extratos
async function varios() {
  let d;
  try { d = await api('GET', 'extratos'); } catch (e) { raiz.replaceChildren(el('section', { className: 'area' }, el('p', { className: 'erro' }, e.message))); return; }
  cabecalho(d.logado); document.title = 'Seus extratos | Extrato em OFX';
  if (!d.extratos.length) { raiz.replaceChildren(el('section', { className: 'area' }, el('h1', {}, 'Nenhum extrato por aqui'), el('p', {}, 'Eles ficam guardados por 7 dias neste navegador, ou na sua conta.'), el('p', { className: 'lado' }, el('a', { className: 'botao', href: '/' }, 'Enviar extratos'), !d.logado && el('a', { className: 'leve', href: '/conta?entrar' }, 'Entrar na conta')))); return; }
  const presos = d.extratos.filter(x => !x.liberado), livres = d.extratos.length - presos.length, marcados = new Set(presos.filter(x => x.situacao !== 'diverge').map(x => x.id)), barra = el('div', { className: 'barra' });
  const pintar = () => {
    const n = marcados.size;
    barra.replaceChildren(...(presos.length ? [el('span', {}, n ? `${n} ${n === 1 ? 'escolhido' : 'escolhidos'}. ${d.logado && d.creditos ? `Você tem ${d.creditos} no saldo.` : n > 3 ? 'O pacote de 10 sai por R$ 39,90.' : '1 extrato sai por R$ 9,90, e 10 saem por R$ 39,90.'}` : 'Marque os extratos que quer liberar.'),
      el('span', { className: 'lado' }, n > 0 && (d.logado && d.creditos >= n ? fazer(`Liberar ${n === 1 ? 'o escolhido' : 'os ' + n}`, async () => { await api('POST', 'liberar', { ids: [...marcados] }); await varios(); }) : el('a', { className: 'botao', href: '/conta?volta=todos' }, 'Comprar e liberar')), livres > 0 && el('a', { className: 'leve', href: '/api/extratos.zip' }, 'Baixar os liberados'))]
      : [el('span', {}, 'Tudo liberado. O ZIP traz o OFX e o Excel de cada extrato.'), el('a', { className: 'botao', href: '/api/extratos.zip' }, 'Baixar tudo em ZIP')]));
  };
  const estado = x => ({ confere: ['bom', x.fatura ? 'A soma bate com o total' : 'O saldo bate'], parcial: ['', `${x.cobertos} de ${x.lancamentos} conferidos pelo saldo`], 'sem-saldo': ['', x.fatura ? 'Total não encontrado' : 'Sem saldo impresso'], diverge: ['mau', x.fatura ? 'A soma não bate' : x.erros === 1 ? '1 trecho não fecha' : `${x.erros} trechos não fecham`] })[x.situacao];
  pintar();
  raiz.replaceChildren(el('section', { className: 'area' }, el('h1', {}, d.extratos.length === 1 ? '1 extrato lido' : `${d.extratos.length} extratos lidos`), el('p', {}, 'Abra cada um para ver os lançamentos. Os que não fecham precisam de correção antes.'),
    el('ul', { className: 'linhas extratos' }, d.extratos.map(x => { const [c, t] = estado(x); return el('li', { className: 'lado sep' }, el('div', { className: 'lado' }, x.liberado ? null : el('input', { type: 'checkbox', checked: marcados.has(x.id), 'aria-label': `Escolher ${x.nome}`, onchange: e => { marcados[e.target.checked ? 'add' : 'delete'](x.id); pintar(); } }), el('div', {}, el('a', { href: '/conferir/' + x.id }, x.nome), el('p', { className: 'nota' }, `${x.banco ? x.banco + ', ' : ''}${dia(x.de)} a ${dia(x.ate)}, ${x.lancamentos} ${x.lancamentos === 1 ? 'lançamento' : 'lançamentos'}`))), el('span', { className: 'lado' }, el('span', { className: 'selo ' + c }, t), x.liberado && el('span', { className: 'selo' }, 'Liberado'))); })),
    el('p', {}, el('a', { className: 'leve', href: '/' }, 'Enviar mais')), barra));
}

// Conta
const volta = /^([0-9a-f-]{36}|todos)$/.test(busca.get('volta') || '') ? busca.get('volta') : null;
async function conta() {
  let e;
  try { e = await api('GET', 'estado'); } catch (x) { if (x.status === 401) porta(!busca.has('entrar')); else raiz.replaceChildren(el('section', { className: 'area' }, el('p', { className: 'erro' }, x.message))); return; }
  if (volta && !e.admin && e.creditos) { location.replace(volta === 'todos' ? '/conferir' : '/conferir/' + volta); return; }
  cabecalho(true, 'conta');
  const area = el('section', { className: 'area' }), aberto = e.pedidos.find(p => p.situacao === 'pendente'), nome = id => e.pacotes.find(p => p.id === id)?.nome || id;
  area.append(el('div', { className: 'lado sep' }, el('h1', {}, e.creditos === 1 ? '1 extrato disponível' : `${e.creditos} extratos disponíveis`), el('span', { className: 'lado' }, el('span', { className: 'nota' }, e.email))));
  if (aberto) area.append(el('div', { className: 'aviso' }, el('h2', {}, `Pedido de ${nome(aberto.pacote)}: ${reais(aberto.centavos)}`), el('p', {}, aberto.link ? 'Abra a fatura e pague por Pix, boleto ou cartão. Depois do pagamento, atualize esta página.' : e.teste ? 'Conta de teste: simule o pagamento para continuar.' : 'Recebemos seu pedido. Os dados do Pix vão para o contato do seu cadastro, e o acesso é liberado quando ele entrar.'),
    el('p', { className: 'lado' }, aberto.link && el('a', { className: 'botao', href: aberto.link, rel: 'noopener' }, 'Abrir a fatura'), e.teste && fazer('Simular pagamento', async () => { await api('POST', `pedidos/${aberto.id}/simular`); await conta(); }), !aberto.link && fazer('Atualizar', conta, 'leve'), fazer('Cancelar o pedido', async () => { await api('POST', `pedidos/${aberto.id}/cancelar`); await conta(); }, 'link perigo'))));
  else if (!e.admin) {
    const doc = e.modo === 'asaas' && !e.teste ? el('input', { inputMode: 'numeric', maxLength: 18, autocomplete: 'off', oninput: mascara(documento) }) : null;
    area.append(el('h2', {}, volta ? (volta === 'todos' ? 'Escolha como liberar os seus extratos' : 'Escolha como liberar o seu extrato') : 'Comprar'), doc ? el('label', { className: 'campo porta' }, 'CPF ou CNPJ de quem paga', doc) : '', el('ul', { className: 'pacotes' }, e.pacotes.map(p => el('li', {}, el('h3', {}, p.nome), el('b', {}, reais(p.centavos)), el('p', {}, p.id === 'dez' ? 'R$ 3,99 por extrato. Não vence.' : 'Para resolver agora.'), fazer('Comprar ' + p.nome, async () => { const r = await api('POST', 'comprar', { pacote: p.id, documento: doc?.value }); if (r.link) location.href = r.link; else await conta(); })))));
  }
  if (e.extratos.length) area.append(bloco(el('h2', {}, 'Seus extratos dos últimos 7 dias'), el('ul', { className: 'linhas' }, e.extratos.map(x => el('li', { className: 'lado sep' }, el('a', { href: '/conferir/' + x.id }, x.nome), el('span', { className: 'nota' }, `${quando(x.criado)}, ${x.exemplo ? 'exemplo' : x.liberado ? 'liberado' : 'aguardando pagamento'}`))))));
  area.append(el('p', { className: 'lado' }, el('a', { className: 'leve', href: '/' }, 'Ler extratos'), e.extratos.length > 1 && el('a', { className: 'leve', href: '/conferir' }, 'Ver e baixar todos juntos')));
  if (e.admin) await admin(area);
  if (e.pedidos.some(p => p.situacao !== 'pendente')) area.append(bloco(el('h2', {}, 'Compras'), el('ul', { className: 'linhas' }, e.pedidos.filter(p => p.situacao !== 'pendente').map(p => el('li', {}, `${quando(p.criado)}: ${nome(p.pacote)}, ${reais(p.centavos)}, ${p.situacao}`)))));
  area.append(bloco(el('h2', {}, 'Senha'), ficha([campo('Senha atual', { type: 'password', name: 'atual', required: true, autocomplete: 'current-password' }), campo('Senha nova', { type: 'password', name: 'nova', required: true, minLength: 10, autocomplete: 'new-password' }, 'Pelo menos 10 caracteres.')], 'Trocar senha', async (d, f) => { await api('POST', 'senha', d); f.reset(); avisar('Senha trocada.'); })));
  if (!e.admin) area.append(bloco(el('h2', {}, 'Apagar a conta'), el('p', {}, 'Apaga na hora o cadastro, os extratos e o saldo de extratos não usados.'), ficha([campo('Sua senha', { type: 'password', name: 'senha', required: true, autocomplete: 'current-password' })], 'Apagar minha conta', async d => { if (confirm('Apagar a conta? Não dá para desfazer.')) { await api('POST', 'apagar-conta', d); location.href = '/'; } })));
  raiz.replaceChildren(area);
}
function porta(nova) {
  const campos = [nova && campo('Seu nome', { name: 'nome', required: true, maxLength: 120, autocomplete: 'name' }), campo('E-mail', { type: 'email', name: 'email', required: true, autocomplete: 'email' }), nova && campo('WhatsApp', { type: 'tel', name: 'telefone', autocomplete: 'tel', maxLength: 24, placeholder: '(11) 91234-5678', oninput: mascara(fone) }, 'Opcional. Só para falar do seu pedido.'), campo('Senha', { type: 'password', name: 'senha', required: true, minLength: nova ? 10 : 1, autocomplete: nova ? 'new-password' : 'current-password' }, nova && 'Pelo menos 10 caracteres.'),
    nova && el('label', { className: 'marcar' }, el('input', { type: 'checkbox', name: 'aceite', required: true }), el('span', {}, 'Li e aceito os ', el('a', { href: '/termos', target: '_blank' }, 'termos'), ' e a ', el('a', { href: '/privacidade', target: '_blank' }, 'política de privacidade'), '.'))].filter(Boolean);
  cabecalho(false);
  raiz.replaceChildren(el('div', { className: 'entrada' }, el('section', { className: 'porta' }, el('h1', {}, nova ? 'Crie sua conta' : 'Entre na sua conta'), el('p', {}, volta ? (volta === 'todos' ? 'Os extratos que você enviou continuam guardados.' : 'O extrato que você conferiu continua guardado.') : nova ? 'É grátis. Você só paga pelos extratos que baixar.' : 'Veja seus extratos e o seu saldo.'), ficha(campos, nova ? 'Criar conta' : 'Entrar', async d => { if (nova) d = { ...d, aceite: true, origem: sessionStorage.origem || '' }; await api('POST', nova ? 'cadastrar' : 'entrar', d); await conta(); }), el('p', {}, fazer(nova ? 'Já tenho conta' : 'Criar uma conta', () => porta(!nova), 'link')), !nova && el('p', { className: 'nota' }, 'Esqueceu a senha? Peça uma nova pelo ', el('a', { href: '/suporte' }, 'suporte'), '.')),
    el('aside', { className: 'motivos' }, el('h2', {}, 'O extrato certo antes de entrar no sistema'), el('ul', {}, [['circle-check', 'Saldo conferido', 'A soma é refeita entre os saldos impressos no extrato.'], ['pencil', 'Correção na tela', 'Ajuste uma linha sem converter tudo de novo.'], ['lock', 'Arquivo descartado', 'O arquivo é lido e não fica guardado.']].map(([i, t, d]) => el('li', {}, el('i', { className: 'fichaic' }, ic(i)), el('div', {}, el('b', {}, t), el('span', {}, d))))))));
}
async function admin(area) {
  const a = await api('GET', 'admin'), r = a.numeros, feito = (tipo, id) => async () => { await api('POST', 'admin/feito', { tipo, id }); await conta(); };
  const lista = (t, l, f) => area.append(bloco(el('h2', {}, t), l.length ? el('ul', { className: 'linhas' }, l.map(f)) : el('p', { className: 'nota' }, 'Nada por aqui.')));
  area.append(el('h2', {}, 'Vendas'), el('div', { className: 'resumo' }, [['Visitas', r.visitas], ['Extratos lidos', r.leituras], ['Cadastros', r.cadastros], ['Pedidos', r.pedidos], ['Vendas', r.vendas], ['Receita', reais(r.receita)], ['Custo', reais(r.custo)]].map(([k, v]) => el('div', {}, k, el('b', {}, String(v))))));
  lista('Tarefas de venda', a.tarefas, t => el('li', {}, el('h3', {}, t.titulo), el('p', {}, t.contato), el('p', { className: 'recado' }, t.texto), el('p', { className: 'lado' }, fazer('Copiar mensagem', () => navigator.clipboard.writeText(t.texto), 'leve'), fazer('Feito', feito('tarefa', t.id), 'link'))));
  lista('Contatos', a.contatos, c => el('li', {}, el('h3', {}, c.nome), el('p', {}, `${c.contato} | ${quando(c.criado)} | ${c.origem || 'direto'}`), c.mensagem && el('p', { className: 'recado' }, c.mensagem), el('p', { className: 'lado' }, fazer('Resolvido', feito('contato', c.id), 'leve'), fazer('Era teste', feito('contato-teste', c.id), 'link'))));
  lista('Pedidos', a.pedidos, p => el('li', { className: 'lado sep' }, el('span', {}, `${p.nome}, ${p.email} ${p.telefone}: ${p.pacote}, ${reais(p.centavos)}, ${p.situacao} (${p.modo})`), p.situacao === 'pendente' ? fazer('Pix recebido: liberar', async () => { if (confirm('O dinheiro entrou na conta?')) { await api('POST', 'admin/pedido', { pedido: p.id, acao: 'pago' }); await conta(); } }, 'leve') : p.situacao === 'pago' && fazer('Registrar devolução', async () => { if (confirm('O valor já foi devolvido?')) { await api('POST', 'admin/pedido', { pedido: p.id, acao: 'estornado' }); await conta(); } }, 'link')));
  lista('Leituras por banco', a.leituras, l => el('li', {}, `${l.banco || 'sem banco'}: ${l.situacao} ${l.detalhe} (${l.n})`));
  lista('De onde vêm as visitas', a.origens, o => el('li', {}, `${o.origem} em ${o.pagina}: ${o.n}`));
  lista('Clientes', a.clientes, c => el('li', { className: 'lado sep' }, el('span', {}, `${c.nome}, ${c.email} ${c.telefone}, ${c.creditos} disponíveis${c.teste ? ', teste' : ''}`), el('span', { className: 'lado' }, fazer('Senha provisória', async () => { if (confirm('Gerar uma senha nova para este cliente?')) prompt('Entregue ao cliente:', (await api('POST', 'admin/senha', { cliente: c.id })).senha); }, 'link'), fazer(c.teste ? 'Não é teste' : 'Marcar como teste', async () => { await api('POST', 'admin/teste', { cliente: c.id, teste: !c.teste }); await conta(); }, 'link'))));
}
const m = location.pathname.match(/^\/conferir\/([0-9a-f-]{36})$/);
if (m) conferir(m[1]); else if (location.pathname === '/conferir') varios(); else conta();
