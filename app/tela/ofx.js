'use strict';
// Lê OFX no próprio navegador e gera Excel ou CSV. Nada sai do computador.
(() => {
  const caixa = document.querySelector('.solta.local'), campo = document.getElementById('ofx'), aviso = document.getElementById('aviso'), saida = document.getElementById('saida');
  const el = (t, c, ...f) => { const e = document.createElement(t); if (c) e.className = c; e.append(...f.filter(x => x != null)); return e; };
  const reais = v => v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
  const dia = d => d.split('-').reverse().join('/');
  const limpa = t => t.replace(/&(amp|lt|gt|quot|apos|nbsp|#\d+);/gi, (m, n) => ({ amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ' })[n.toLowerCase()] ?? String.fromCodePoint(Math.min(0x10ffff, +n.slice(1)))).replace(/\s+/g, ' ').trim();
  const numero = t => { t = t.replace(/[^\d,.+-]/g, ''); const v = t.lastIndexOf(','), p = t.lastIndexOf('.'); return Number(v > p ? t.replace(/\./g, '').replace(',', '.') : t.replace(/,/g, '')); };
  const texto = bytes => { try { return new TextDecoder('utf-8', { fatal: true }).decode(bytes); } catch { return new TextDecoder('windows-1252').decode(bytes); } };
  function ler(t, arquivo) {
    if (!/<OFX>/i.test(t)) throw new Error('não é um arquivo OFX.');
    const pega = (b, n) => { const m = b.match(new RegExp(`<${n}>([^<\\r\\n]*)`, 'i')); return m ? limpa(m[1]) : ''; };
    const linhas = [];
    // Um arquivo pode trazer mais de uma conta, ou conta e cartão.
    for (const e of t.split(/<(?:CC)?STMTRS>/i).slice(1)) {
      const banco = pega(e, 'BANKID'), conta = pega(e, 'ACCTID');
      for (const p of e.split(/<STMTTRN>/i).slice(1)) {
        const b = p.split(/<\/STMTTRN>|<\/BANKTRANLIST>/i)[0], d = pega(b, 'DTPOSTED').match(/^(\d{4})(\d\d)(\d\d)/), v = numero(pega(b, 'TRNAMT')), nome = pega(b, 'NAME'), memo = pega(b, 'MEMO');
        if (!d || !Number.isFinite(v)) continue;
        linhas.push({ data: `${d[1]}-${d[2]}-${d[3]}`, desc: memo.toLowerCase().includes(nome.toLowerCase()) ? memo : nome.toLowerCase().includes(memo.toLowerCase()) ? nome : `${nome} ${memo}`, doc: pega(b, 'CHECKNUM') || pega(b, 'REFNUM'), valor: v, codigo: pega(b, 'FITID'), banco, conta, arquivo });
      }
    }
    if (!linhas.length) throw new Error('não tem lançamentos.');
    return linhas;
  }
  // Excel: um ZIP sem compressão com os cinco arquivos mínimos do formato.
  const crc = (() => { const t = Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ n >>> 1 : n >>> 1; return n >>> 0; }); return b => { let c = ~0; for (const x of b) c = t[(c ^ x) & 255] ^ c >>> 8; return ~c >>> 0; }; })();
  function zip(arquivos) {
    const partes = [], indice = []; let pos = 0;
    for (const [nome, conteudo] of arquivos) {
      const n = new TextEncoder().encode(nome), d = new TextEncoder().encode(conteudo), base = new DataView(new ArrayBuffer(26));
      base.setUint16(0, 20, true); base.setUint16(2, 0x800, true); base.setUint16(8, 33, true); base.setUint32(10, crc(d), true); base.setUint32(14, d.length, true); base.setUint32(18, d.length, true); base.setUint16(22, n.length, true);
      const comum = new Uint8Array(base.buffer), fim = new DataView(new ArrayBuffer(14)); fim.setUint32(10, pos, true);
      partes.push(new Uint8Array([80, 75, 3, 4]), comum, n, d); indice.push(new Uint8Array([80, 75, 1, 2, 20, 0]), comum, new Uint8Array(fim.buffer), n);
      pos += 30 + n.length + d.length;
    }
    const tam = indice.reduce((s, x) => s + x.length, 0), f = new DataView(new ArrayBuffer(22));
    f.setUint32(0, 0x06054b50, true); f.setUint16(8, arquivos.length, true); f.setUint16(10, arquivos.length, true); f.setUint32(12, tam, true); f.setUint32(16, pos, true);
    return new Blob([...partes, ...indice, f.buffer], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
  }
  const COLUNAS = [['Data', 12], ['Histórico', 55], ['Documento', 16], ['Entrada', 15], ['Saída', 15], ['Valor', 15], ['Banco', 9], ['Conta', 18], ['Código', 28], ['Arquivo', 28]];
  function excel(linhas) {
    const x = t => String(t).replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\ufffe\uffff]/g, '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    const s = (t, e = 0) => `<c t="inlineStr" s="${e}"><is><t xml:space="preserve">${x(t)}</t></is></c>`, n = (v, e) => v === '' ? '<c/>' : `<c s="${e}"><v>${v}</v></c>`;
    const serie = d => Math.round(Date.parse(d + 'T00:00:00Z') / 864e5) + 25569;
    const corpo = linhas.map(l => '<row>' + n(serie(l.data), 2) + s(l.desc) + s(l.doc) + n(l.valor > 0 ? l.valor : '', 3) + n(l.valor < 0 ? -l.valor : '', 3) + n(l.valor, 3) + s(l.banco) + s(l.conta) + s(l.codigo) + s(l.arquivo) + '</row>').join('');
    const X = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>', M = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main', R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships', P = 'http://schemas.openxmlformats.org/package/2006/relationships', T = 'application/vnd.openxmlformats-officedocument.spreadsheetml.';
    return zip([
      ['[Content_Types].xml', `${X}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="${T}sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="${T}worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="${T}styles+xml"/></Types>`],
      ['_rels/.rels', `${X}<Relationships xmlns="${P}"><Relationship Id="r1" Type="${R}/officeDocument" Target="xl/workbook.xml"/></Relationships>`],
      ['xl/workbook.xml', `${X}<workbook xmlns="${M}" xmlns:r="${R}"><sheets><sheet name="Lançamentos" sheetId="1" r:id="r1"/></sheets></workbook>`],
      ['xl/_rels/workbook.xml.rels', `${X}<Relationships xmlns="${P}"><Relationship Id="r1" Type="${R}/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="r2" Type="${R}/styles" Target="styles.xml"/></Relationships>`],
      ['xl/styles.xml', `${X}<styleSheet xmlns="${M}"><numFmts count="1"><numFmt numFmtId="164" formatCode="dd/mm/yyyy"/></numFmts><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="4"><xf/><xf fontId="1" applyFont="1"/><xf numFmtId="164" applyNumberFormat="1"/><xf numFmtId="4" applyNumberFormat="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`],
      ['xl/worksheets/sheet1.xml', `${X}<worksheet xmlns="${M}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>${COLUNAS.map(([, w], i) => `<col min="${i + 1}" max="${i + 1}" width="${w}" customWidth="1"/>`).join('')}</cols><sheetData><row>${COLUNAS.map(([c]) => s(c, 1)).join('')}</row>${corpo}</sheetData><autoFilter ref="A1:J${linhas.length + 1}"/></worksheet>`]]);
  }
  // O apóstrofo impede que um histórico começado em = vire fórmula.
  const csv = linhas => { const c = t => `"${String(t).replace(/^[=+@\t\r-]/, "'$&").replace(/"/g, '""')}"`, v = n => n.toFixed(2).replace('.', ','); return new Blob(['\ufeff' + [COLUNAS.map(([n]) => c(n)).join(';'), ...linhas.map(l => [dia(l.data), c(l.desc), c(l.doc), l.valor > 0 ? v(l.valor) : '', l.valor < 0 ? v(-l.valor) : '', v(l.valor), c(l.banco), c(l.conta), c(l.codigo), c(l.arquivo)].join(';'))].join('\r\n')], { type: 'text/csv;charset=utf-8' }); };
  const baixar = (blob, nome) => { const a = el('a'); a.href = URL.createObjectURL(blob); a.download = nome; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); };
  const botao = (t, classe, f) => { const b = el('button', classe, t); b.type = 'button'; b.addEventListener('click', f); return b; };
  function mostrar(linhas, nome) {
    linhas.sort((a, b) => a.data < b.data ? -1 : a.data > b.data ? 1 : 0);
    const vistos = new Set(), repetidas = linhas.filter(l => { const k = [l.banco, l.conta, l.codigo, l.data, l.valor].join('|'); if (l.codigo && vistos.has(k)) return true; vistos.add(k); return false; });
    const soma = f => linhas.filter(f).reduce((s, l) => s + Math.round(l.valor * 100), 0) / 100;
    const refaz = () => { const fora = new Set(repetidas); mostrar(linhas.filter(l => !fora.has(l)), nome); };
    const resumo = el('div', 'resumo'); for (const [a, b] of [['Lançamentos', linhas.length], ['Entradas', reais(soma(l => l.valor > 0))], ['Saídas', reais(soma(l => l.valor < 0))], ['Primeiro dia', dia(linhas[0].data)], ['Último dia', dia(linhas.at(-1).data)]]) resumo.append(el('div', '', a, el('b', '', String(b))));
    const corpo = el('tbody'); for (const l of linhas.slice(0, 200)) corpo.append(el('tr', '', el('td', '', dia(l.data)), el('td', '', l.desc), el('td', 'n', reais(l.valor))));
    const tabela = el('table', '', el('thead', '', el('tr', '', el('th', '', 'Data'), el('th', '', 'Histórico'), el('th', 'n', 'Valor'))), corpo);
    saida.replaceChildren(resumo, ...(repetidas.length ? [el('div', 'aviso', el('p', '', `${repetidas.length} ${repetidas.length === 1 ? 'lançamento aparece' : 'lançamentos aparecem'} mais de uma vez, com o mesmo código, a mesma data e o mesmo valor.`), botao('Tirar os repetidos', 'leve', refaz))] : []),
      el('p', 'lado', botao('Baixar Excel', 'botao', () => baixar(excel(linhas), nome + '.xlsx')), botao('Baixar CSV', 'leve', () => baixar(csv(linhas), nome + '.csv'))), el('div', 'rola', tabela), linhas.length > 200 ? el('p', 'nota', `Mostrando 200 de ${linhas.length}. Os arquivos trazem todos.`) : '');
    saida.hidden = false;
  }
  async function abrir(arquivos) {
    if (!arquivos.length) return;
    const linhas = [], erros = [];
    for (const a of arquivos) { try { if (a.size > 3e7) throw new Error('passa de 30 MB.'); linhas.push(...ler(texto(await a.arrayBuffer()), a.name)); } catch (e) { erros.push(`${a.name}: ${e.message}`); } }
    aviso.className = erros.length ? 'erro' : 'nota'; aviso.textContent = erros.join(' ');
    if (erros.some(e => /\.pdf:/i.test(e))) aviso.append(' Para PDF, use o ', Object.assign(el('a', '', 'conversor de extrato'), { href: '/' }), '.');
    if (linhas.length) { mostrar(linhas, arquivos.length === 1 ? arquivos[0].name.replace(/\.[^.]*$/, '') : 'extratos'); saida.scrollIntoView({ block: 'start', behavior: 'smooth' }); } else saida.hidden = true;
  }
  campo.addEventListener('click', () => { campo.value = ''; }); campo.addEventListener('change', () => abrir([...campo.files]));
  for (const t of ['dragenter', 'dragover']) caixa.addEventListener(t, e => { e.preventDefault(); caixa.classList.add('sobre'); });
  for (const t of ['dragleave', 'drop']) caixa.addEventListener(t, e => { e.preventDefault(); caixa.classList.remove('sobre'); });
  caixa.addEventListener('drop', e => abrir([...e.dataTransfer.files]));
})();
