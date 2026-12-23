import hashlib
import hmac
import json
import os
import re
import uuid

import asyncpg

ADMIN = uuid.UUID(int=1)
EMAIL_ADMIN = 'admin@vinco.dev.br'
ESQUEMA = '''
CREATE TABLE IF NOT EXISTS clientes (
  id uuid PRIMARY KEY, email text NOT NULL UNIQUE, nome text NOT NULL, telefone text NOT NULL DEFAULT '', senha text NOT NULL, versao int NOT NULL DEFAULT 1,
  creditos int NOT NULL DEFAULT 0 CHECK (creditos >= 0), teste boolean NOT NULL DEFAULT false, origem text NOT NULL DEFAULT '', criado timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS extratos (
  id uuid PRIMARY KEY, cliente uuid REFERENCES clientes ON DELETE CASCADE, visitante uuid NOT NULL, nome text NOT NULL, conta jsonb NOT NULL, itens jsonb NOT NULL,
  liberado boolean NOT NULL DEFAULT false, exemplo boolean NOT NULL DEFAULT false, criado timestamptz NOT NULL DEFAULT now());
ALTER TABLE extratos ADD COLUMN IF NOT EXISTS original jsonb;  -- como estava ao ser liberado
ALTER TABLE extratos ADD COLUMN IF NOT EXISTS imagem jsonb;  -- lido de digitalização: páginas e valores em dúvida
CREATE INDEX IF NOT EXISTS extratos_cliente ON extratos (cliente);
CREATE INDEX IF NOT EXISTS extratos_visitante ON extratos (visitante);
CREATE TABLE IF NOT EXISTS pedidos (
  id uuid PRIMARY KEY, cliente uuid REFERENCES clientes ON DELETE SET NULL, pacote text NOT NULL, creditos int NOT NULL, centavos int NOT NULL, modo text NOT NULL,
  situacao text NOT NULL DEFAULT 'pendente' CHECK (situacao IN ('pendente', 'pago', 'cancelado', 'estornado')), externo text UNIQUE, link text,
  criado timestamptz NOT NULL DEFAULT now(), pago timestamptz);
CREATE INDEX IF NOT EXISTS pedidos_cliente ON pedidos (cliente);
CREATE TABLE IF NOT EXISTS leituras (
  id bigserial PRIMARY KEY, banco text NOT NULL, situacao text NOT NULL, detalhe text NOT NULL DEFAULT '', exemplo boolean NOT NULL DEFAULT false, criado timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS contatos (
  id bigserial PRIMARY KEY, nome text NOT NULL, contato text NOT NULL, mensagem text NOT NULL DEFAULT '',
  origem text NOT NULL DEFAULT '', teste boolean NOT NULL DEFAULT false, resolvido boolean NOT NULL DEFAULT false, criado timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS tarefas (
  id bigserial PRIMARY KEY, chave text NOT NULL UNIQUE, titulo text NOT NULL, contato text NOT NULL, texto text NOT NULL,
  feita boolean NOT NULL DEFAULT false, criado timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS visitas (
  dia date NOT NULL, pagina text NOT NULL, origem text NOT NULL, n int NOT NULL DEFAULT 1, PRIMARY KEY (dia, pagina, origem));
CREATE TABLE IF NOT EXISTS eventos (
  id bigserial PRIMARY KEY, criado timestamptz NOT NULL DEFAULT now(), tipo text NOT NULL, dados jsonb NOT NULL);
'''


def embaralhar(senha):
    sal = os.urandom(16)
    return f"{sal.hex()}${hashlib.scrypt(senha.encode(), salt=sal, n=2**14, r=8, p=1).hex()}"


def senha_confere(senha, guardada):
    sal, _, certo = guardada.partition('$')
    return hmac.compare_digest(hashlib.scrypt(senha.encode(), salt=bytes.fromhex(sal), n=2**14, r=8, p=1).hex(), certo)


def _texto_json(v):
    """O PostgreSQL não guarda o caractere nulo. Só ele sai: um texto que cite \\u0000 continua inteiro."""
    return re.sub(r'(?<!\\)((?:\\\\)*)\\u0000', r'\1', json.dumps(v, ensure_ascii=False))


async def _json(con):
    await con.set_type_codec('jsonb', encoder=_texto_json, decoder=json.loads, schema='pg_catalog')


async def abrir():
    pool = await asyncpg.create_pool(os.environ['DATABASE_URL'], min_size=1, max_size=8, init=_json)
    async with pool.acquire() as c, c.transaction():
        await c.execute(ESQUEMA)
        await c.execute('INSERT INTO clientes (id, email, nome, senha, teste) VALUES ($1, $2, $3, $4, true) ON CONFLICT DO NOTHING',
                        ADMIN, EMAIL_ADMIN, 'Administrador', embaralhar(os.environ['ACESSO_SENHA']))
    return pool
