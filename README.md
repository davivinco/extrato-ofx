# Extrato em OFX

Converte extrato bancário em PDF, até digitalizado, para OFX, Excel e CSV.

## O que faz

- Lê os lançamentos do PDF e usa OCR quando a página é imagem.
- Mostra tudo para conferência, com os saldos.
- Baixa em OFX, Excel e CSV.
- Cobra por extrato pelo Asaas.

No ar em https://extrato.vinco.dev.br

## Como rodar

Precisa de Docker com Compose.

```bash
cp .env.exemplo .env   # troque as senhas
docker compose up -d --build --wait
```

Abra http://localhost:8105. O e-mail do administrador está em `app/banco.py` (`EMAIL_ADMIN`) e a senha é a `ACESSO_SENHA` do `.env`.

## Organização

Python 3.13, FastAPI e PostgreSQL, com HTML gerado no servidor e JavaScript sem framework. Dentro de `app/`:

- `leitor.py`, `bancos.py`, `fatura.py` e `imagem.py`: leitura do PDF.
- `saida.py`: OFX, Excel e CSV.
- `principal.py`: rotas e rotinas. `paginas.py`: HTML das páginas públicas.
- `pagamento.py`: cobrança pelo Asaas. `tela/`: CSS, JavaScript e imagens.

Os avisos internos vão para um n8n opcional (`N8N_URL`). Os testes em `testes/` foram feitos para o servidor de produção e usam os caminhos e nomes de contêiner de lá.

## Avisos

Os extratos de exemplo são fictícios.

Código publicado para consulta, sem licença de uso: todos os direitos reservados. As fontes seguem a SIL Open Font License (texto em `app/tela/`), e os ícones são do Lucide, licença ISC.
