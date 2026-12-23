"""Transforma um extrato de teste em digitalização: inclinada, com ruído e compressão. Uso: digitalizar.py entrada.pdf pasta (precisa de Pillow e pypdfium2)."""
import io
import sys

import pypdfium2 as pdfium
from PIL import Image, ImageFilter

p = pdfium.PdfDocument(sys.argv[1])[0]
i = p.render(scale=200 / 72).to_pil().convert('L').rotate(.7, Image.BICUBIC, fillcolor=250).filter(ImageFilter.GaussianBlur(.6))
i = Image.blend(i, Image.effect_noise(i.size, 22), .10)
b = io.BytesIO()
i.save(b, 'JPEG', quality=70)
i = Image.open(io.BytesIO(b.getvalue()))
i.save(sys.argv[2] + '/d-folha.pdf', 'PDF', resolution=200)
i.save(sys.argv[2] + '/d-foto.jpg', quality=75)
i.rotate(90, expand=True).save(sys.argv[2] + '/d-virada.pdf', 'PDF', resolution=200)
Image.new('L', i.size, 250).save(sys.argv[2] + '/d-branca.pdf', 'PDF', resolution=200)
