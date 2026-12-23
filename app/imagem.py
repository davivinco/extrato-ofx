"""Lê página digitalizada: endireita, reconhece as palavras com a posição e devolve no mesmo formato do texto do PDF."""
import os
import re

os.environ.setdefault('OMP_THREAD_LIMIT', '1')

PONTOS = 300 / 72  # 300 pontos por polegada: abaixo disso, vírgula e ponto se confundem
MAX_PIXELS, CONFIANCA = 12_000_000, 45  # folha virada dá perto de 30; direita, mais de 65
NUMERO = re.compile(r'^([-+(]?)(\d[\d.,]*)[.,](\d{2})([-+)]|[CD])?$')
DATA = re.compile(r'^\d{2}[./]\d{2}(?:[./](?:20)?\d{2})?$')
TROCAS = str.maketrans('BOoQSIlZ', '80005112')  # letras que o reconhecimento põe no lugar de algarismos


def desenhar(pagina):
    """A página em cinza e quantos pontos vale cada pixel."""
    larg, alt = pagina.get_size()
    escala = min(PONTOS, (MAX_PIXELS / max(larg * alt, 1)) ** .5)
    return pagina.render(scale=escala, grayscale=True).to_pil().convert('L'), 1 / escala


def abrir_foto(dados):
    """Foto ou digitalização em JPG ou PNG, na largura de uma folha A4."""
    import io

    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = None  # o tamanho é conferido antes de abrir os pixels
    with Image.open(io.BytesIO(dados), formats=('PNG', 'JPEG')) as img:
        if img.width * img.height > 60_000_000:
            raise ValueError('imagem grande demais')
        img = ImageOps.exif_transpose(img).convert('L')
    fator = min(2480 / img.width, (MAX_PIXELS / (img.width * img.height)) ** .5)
    if abs(fator - 1) > .1:
        img = img.resize((round(img.width * fator), round(img.height * fator)), Image.LANCZOS)
    return img, 595 / img.width


def _nitidez(img, giro):
    """Quanto as linhas de texto ficam separadas quando a folha é girada."""
    from PIL import Image, ImageStat
    linha = img.rotate(giro, Image.BILINEAR, fillcolor=255).resize((1, img.height), Image.BOX)
    return ImageStat.Stat(linha).var[0]


def endireitar(img):
    from PIL import Image
    mini = img.resize((600, max(1, round(img.height * 600 / img.width))), Image.BOX)
    larga = max((g / 2 for g in range(-10, 11)), key=lambda g: _nitidez(mini, g))
    giro = max((larga + g / 10 for g in range(-4, 5)), key=lambda g: _nitidez(mini, g))
    return img.rotate(giro, Image.BICUBIC, fillcolor=255) if abs(giro) >= .1 else img


def arrumar(t):
    """O que o olho leria como valor: 1.234.56 e 1,234,56 são 1.234,56."""
    t = t.strip('|[]{}_~\'"“”‘’')
    if sum(c.isdigit() for c in t) >= 2 and not (DATA.match(t) or NUMERO.match(t)):
        # Só troca a letra se o resultado for um valor ou uma data. A marca C ou D do fim fica.
        fim = t[-1] if t[-1] in 'CD' else ''
        troca = t[:len(t) - len(fim)].translate(TROCAS) + fim
        if DATA.match(troca) or NUMERO.match(troca):
            t = troca
    if DATA.match(t) and (t.count('.') != 1):  # "31.10" pode ser valor; "31.10.26" só pode ser data
        return t.replace('.', '/')
    if m := NUMERO.match(t):
        inteiro = re.sub(r'\D', '', m[2])
        return f'{m[1]}{int(inteiro):,}'.replace(',', '.') + f',{m[3]}{m[4] or ""}'
    return t


def _reconhecer(api, img, tempo=25):
    import tesserocr
    api.SetImage(img)
    api.SetSourceResolution(300)
    if not api.Recognize(tempo * 1000):
        return [], 0
    saida, it, nivel = [], api.GetIterator(), tesserocr.RIL.WORD
    if it is not None:
        for w in tesserocr.iterate_level(it, nivel):
            try:
                texto = w.GetUTF8Text(nivel).strip()
            except RuntimeError:
                continue
            if caixa := texto and w.BoundingBox(nivel):
                saida.append((texto, caixa, w.Confidence(nivel)))
    return saida, api.MeanTextConf()


def palavras(img, ponto, tentativa=1):
    """Mesmo formato de leitor._palavras: texto e posição em pontos. Cada tentativa trata a imagem de um jeito."""
    import tesserocr
    from PIL import ImageFilter, ImageStat
    if ImageStat.Stat(img).stddev[0] < 2:
        return []  # folha em branco
    img = endireitar(img)
    if tentativa == 1:  # junta os pontos da digitalização e apaga o fundo: foi o que mais acertou em extratos reais
        img = img.filter(ImageFilter.GaussianBlur(1.2)).point(lambda v: 0 if v < 80 else 255 if v > 190 else round((v - 80) * 2.3))
    elif tentativa == 3:
        img = img.filter(ImageFilter.MedianFilter(3))
    with tesserocr.PyTessBaseAPI(path=os.environ.get('TESSDATA_PREFIX', ''), lang='por', psm=tesserocr.PSM.SINGLE_BLOCK) as api:
        achadas, certeza = _reconhecer(api, img)
        if certeza < 50:  # talvez a folha tenha entrado virada: a metade do tamanho basta para saber
            mini = img.resize((img.width // 2, img.height // 2))
            c, giro = max((_reconhecer(api, mini.rotate(g, expand=True, fillcolor=255), 10)[1], g) for g in (90, 270, 180))
            if c > max(certeza + 10, CONFIANCA):
                achadas, certeza = _reconhecer(api, endireitar(img.rotate(giro, expand=True, fillcolor=255)))
    if certeza < CONFIANCA:
        return []
    r = []
    for texto, (x0, y0, x1, y1), _ in achadas:
        if t := arrumar(texto):
            r.append({'text': t, 'x0': x0 * ponto, 'x1': x1 * ponto, 'top': y0 * ponto, 'bottom': y1 * ponto, 'alto': max((y1 - y0) * ponto, 5)})
    return r


def da_pagina(alvo):
    """(PDF ou foto, senha, número da página, tentativa) -> palavras. Roda em processo separado."""
    import pypdfium2 as pdfium
    dados, senha, n, tentativa = alvo
    if n is None:
        return palavras(*abrir_foto(dados), tentativa)
    pdf = pdfium.PdfDocument(dados, password=senha or None)
    try:
        return palavras(*desenhar(pdf[n]), tentativa)
    finally:
        pdf.close()
