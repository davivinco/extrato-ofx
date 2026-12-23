'use strict';
const $ = s => document.querySelector(s);
let origem = new URLSearchParams(location.search).get('utm_source') || sessionStorage.origem || '';
if (!origem && document.referrer) { const h = new URL(document.referrer).hostname; if (h !== location.hostname) origem = h; }
if (origem) sessionStorage.origem = origem.slice(0, 60);
const enviar = (url, dados) => fetch(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(dados), keepalive: true });
if (!sessionStorage['v' + location.pathname] && !navigator.webdriver) {
  sessionStorage['v' + location.pathname] = 1;
  enviar('/api/visita', { pagina: location.pathname, origem }).catch(() => {});
}
const solta = $('.solta:not(.local)');
if (solta) {
  const campo = $('#pdf'), aviso = $('#aviso'), senha = $('.senha');
  let ocupado = false, ultimo = null;
  // Servidor cheio ou reiniciando: espera a vez em vez de devolver o erro a quem enviou.
  const subir = async (url, corpo) => {
    for (let n = 0; ; n++) {
      const r = await fetch(url, { method: 'POST', headers: { 'x-vinco': '1' }, body: corpo });
      if (![502, 503].includes(r.status) || n === 8) return r;
      aviso.textContent = 'Há outros extratos na fila. O seu entra em instantes…';
      await new Promise(f => setTimeout(f, 3000 + Math.random() * 3000));
    }
  };
  const mandar = async (url, corpo) => {
    if (ocupado) return;
    ocupado = true; aviso.className = 'nota'; aviso.textContent = 'Lendo o extrato…';
    const demora = setTimeout(() => { aviso.textContent = 'Parece uma digitalização. Estamos lendo a imagem, o que leva até um minuto…'; }, 5000);
    try {
      const r = await subir(url, corpo), d = await r.json().catch(() => ({}));
      if (r.ok) { location.href = '/conferir/' + d.id; return; }
      aviso.className = 'erro'; aviso.textContent = d.erro || 'Não consegui ler agora. Tente de novo.';
      if (/senha/.test(d.erro || '')) { senha.hidden = false; senha.querySelector('input').focus(); }
    } catch { aviso.className = 'erro'; aviso.textContent = 'Sem conexão. Tente de novo.'; }
    clearTimeout(demora); ocupado = false;
  };
  // Vários de uma vez: lê um por um e mostra o andamento de cada um.
  const lote = $('#lote'), fim = $('#lotefim');
  let fila = [];
  const lerVarios = async () => {
    if (ocupado) return;
    ocupado = true; fim.hidden = true; senha.hidden = true; aviso.className = 'nota'; aviso.textContent = '';
    const chave = senha.querySelector('input').value;
    for (const [n, x] of fila.entries()) {
      if (x.feito) continue;
      aviso.textContent = `Lendo ${n + 1} de ${fila.length}…`; x.nota.textContent = 'lendo…'; x.linha.className = '';
      const f = new FormData(); f.append('senha', chave); f.append('arquivo', x.arquivo);
      try {
        const r = await subir('/api/extratos', f), d = await r.json().catch(() => ({}));
        x.feito = r.ok; x.senha = !r.ok && /senha/.test(d.erro || ''); x.nota.textContent = r.ok ? 'lido' : d.erro || 'Não consegui ler agora.';
      } catch { x.nota.textContent = 'Sem conexão.'; }
      x.linha.className = x.feito ? 'bom' : 'mau';
    }
    ocupado = false;
    const lidos = fila.filter(x => x.feito).length;
    if (lidos === fila.length) { location.href = '/conferir'; return; }
    aviso.textContent = `${lidos} de ${fila.length} lidos.`; fim.hidden = !lidos; senha.hidden = !fila.some(x => x.senha);
  };
  const ler = () => {
    if (ocupado) return;
    if (campo.files.length > 1) {
      if (campo.files.length > 20) { aviso.className = 'erro'; aviso.textContent = 'Envie até 20 arquivos por vez.'; return; }
      fila = [...campo.files].map(arquivo => { const linha = document.createElement('li'), nome = document.createElement('span'), nota = document.createElement('span'); nome.textContent = arquivo.name; nota.textContent = 'na fila'; linha.append(nome, nota); return { arquivo, linha, nota }; });
      lote.replaceChildren(...fila.map(x => x.linha)); lote.hidden = false; lerVarios(); return;
    }
    if (campo.files.length) { fila = []; lote.hidden = fim.hidden = true; }
    if (fila.length) { lerVarios(); return; }
    const a = campo.files[0] || ultimo; if (!a) return; ultimo = a; const f = new FormData(); f.append('senha', senha.querySelector('input').value); f.append('arquivo', a); mandar('/api/extratos', f); };
  campo.addEventListener('click', e => { if (ocupado) e.preventDefault(); else campo.value = ''; }); // escolher o mesmo arquivo de novo também vale
  campo.addEventListener('change', ler);
  senha.querySelector('input').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); ler(); } });
  addEventListener('pageshow', e => { if (e.persisted) { ocupado = false; aviso.textContent = ''; } });
  $('#comsenha').addEventListener('click', ler);
  document.querySelectorAll('.exemplo').forEach(b => b.addEventListener('click', () => { solta.scrollIntoView({ block: 'center' }); mandar('/api/exemplo'); }));
  for (const t of ['dragenter', 'dragover']) solta.addEventListener(t, e => { e.preventDefault(); solta.classList.add('sobre'); });
  for (const t of ['dragleave', 'drop']) solta.addEventListener(t, e => { e.preventDefault(); solta.classList.remove('sobre'); });
  solta.addEventListener('drop', e => { if (e.dataTransfer.files.length) { if (ocupado) return; campo.files = e.dataTransfer.files; ler(); } });
}
addEventListener('click', e => { const m = $('.mais[open]'); if (m && !(m.contains(e.target) && !e.target.closest('a'))) m.open = false; });
const fone = d => `(${d.slice(0, 2)}) ${d.slice(2, -4)}-${d.slice(-4)}`;
for (const c of document.querySelectorAll('[name=contato]')) c.addEventListener('blur', () => { if (/^[\d\s()+.-]+$/.test(c.value)) { const d = c.value.replace(/\D/g, '').replace(/^55(?=\d{10,11}$)/, ''); if (d.length === 10 || d.length === 11) c.value = fone(d); } });
for (const f of document.querySelectorAll('form.contato')) f.addEventListener('submit', async e => {
  e.preventDefault();
  const aviso = f.querySelector('[role=status]'), botao = f.querySelector('button');
  botao.disabled = true;
  try {
    const r = await enviar('/api/contato', { ...Object.fromEntries(new FormData(f)), origem }), d = await r.json();
    aviso.className = r.ok ? 'ok' : 'erro'; aviso.textContent = r.ok ? 'Recebido. A resposta vai para o contato que você deixou.' : d.erro;
    if (r.ok) f.reset();
  } catch { aviso.className = 'erro'; aviso.textContent = 'Sem conexão. Tente de novo.'; }
  botao.disabled = false;
});
if (!matchMedia('(prefers-reduced-motion: reduce)').matches && 'IntersectionObserver' in window) {
  document.documentElement.classList.add('move');
  const io = new IntersectionObserver(l => l.forEach(i => { if (i.isIntersecting) { i.target.classList.add('visto'); io.unobserve(i.target); } }), { threshold: .08 });
  document.querySelectorAll('.cabeca, .virada > *, .passos li, .bancos > div, .precos > li, .perguntas details, .fecho > *, .guias li, .dicas li').forEach(e => { if (e.getBoundingClientRect().top < innerHeight) return; e.classList.add('entra'); io.observe(e); });
}
