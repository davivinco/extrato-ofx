"""Cobrança avulsa. MODO_PAGAMENTO=teste não cobra ninguém; =asaas usa a API do Asaas (Pix, boleto e cartão)."""
import datetime as dt
import os
from zoneinfo import ZoneInfo

import httpx

MODO = os.environ.get('MODO_PAGAMENTO', 'teste')
PACOTES = {'um': ('1 extrato', 1, 990), 'dez': ('10 extratos', 10, 3990)}
API = os.environ.get('ASAAS_URL', 'https://api.asaas.com/v3')
PAGO = ('PAYMENT_CONFIRMED', 'PAYMENT_RECEIVED')
DESFEITO = ('PAYMENT_REFUNDED', 'PAYMENT_CHARGEBACK_REQUESTED')


def hoje():
    return dt.datetime.now(ZoneInfo('America/Sao_Paulo')).date()


def conferir():
    if MODO not in ('teste', 'asaas'):
        raise RuntimeError('MODO_PAGAMENTO precisa ser teste ou asaas.')
    if MODO == 'asaas' and (not os.environ.get('ASAAS_CHAVE') or len(os.environ.get('ASAAS_WEBHOOK_TOKEN', '')) < 32):
        raise RuntimeError('Faltam ASAAS_CHAVE e ASAAS_WEBHOOK_TOKEN, com pelo menos 32 caracteres.')


async def _pedir(metodo, caminho, **k):
    async with httpx.AsyncClient(timeout=20, headers={'access_token': os.environ['ASAAS_CHAVE'], 'User-Agent': 'extrato-ofx'}) as c:
        r = await c.request(metodo, API + caminho, **k)
    if metodo == 'DELETE' and r.status_code == 404:  # já não existe: era o que se queria
        return {}
    if r.status_code >= 400:
        raise RuntimeError(f'Asaas {metodo} {caminho}: HTTP {r.status_code}')
    return r.json()


async def criar(cliente, pedido, pacote, documento):
    """Devolve (id da cobrança, link da fatura)."""
    ref = f"extrato-{cliente['id']}"
    achados = (await _pedir('GET', '/customers', params={'externalReference': ref}))['data']
    dados = {'name': cliente['nome'], 'cpfCnpj': documento, 'email': cliente['email'], 'externalReference': ref}
    # Quem já comprou pode pagar agora com outro CPF ou CNPJ.
    pagador = (await (_pedir('PUT', f"/customers/{achados[0]['id']}", json=dados) if achados else _pedir('POST', '/customers', json=dados)))['id']
    p = await _pedir('POST', '/payments', json={
        'customer': pagador, 'billingType': 'UNDEFINED', 'value': PACOTES[pacote][2] / 100, 'dueDate': (hoje() + dt.timedelta(days=2)).isoformat(),
        'description': f'Extrato em OFX, {PACOTES[pacote][0]}', 'externalReference': str(pedido)})
    return p['id'], p['invoiceUrl']


async def cancelar(externo):
    await _pedir('DELETE', f'/payments/{externo}')
