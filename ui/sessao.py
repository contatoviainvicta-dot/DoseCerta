"""Quem está logado nesta aba do navegador e o "continuar conectado".

A chave do "continuar conectado" fica guardada no próprio navegador
(localStorage). Um pequeno componente lê essa chave quando o app abre e a
entrega ao Python, que confere no banco se ela ainda vale.
"""
from __future__ import annotations

import uuid

import streamlit as st
import streamlit.components.v2 as componentes

from core.modelos import Perfil
from data import obter_repositorio
from services import autenticacao
from services.compartilhar import nome_exibicao
from services.contexto import VerificacaoIndisponivel, migracao_ausente

_CHAVE = "_usuario"
_TOKEN = "_token"
_ACAO = "_lembranca_acao"
_MANTER = {"_dosecerta_memoria"}  # no modo demonstração, as contas ficam na memória da aba

_JS = """
const K = 'dosecerta_sessao';
export default function (component) {
  const { data, setTriggerValue } = component;
  if (!data) return;
  const feitos = (window.__dosecerta = window.__dosecerta || {});
  if (data.id && !feitos[data.id]) {
    feitos[data.id] = true;
    try {
      if (data.gravar) localStorage.setItem(K, data.gravar);
      if (data.apagar) localStorage.removeItem(K);
    } catch (e) {}
  }
  if (data.ler && !feitos['ler-' + data.ler]) {
    feitos['ler-' + data.ler] = true;
    let valor = '';
    try { valor = localStorage.getItem(K) || ''; } catch (e) {}
    setTriggerValue('token', valor);
  }
}
"""
_lembranca = componentes.component("dosecerta_lembranca", js=_JS)


def usuario_atual() -> dict | None:
    return st.session_state.get(_CHAVE)


def token_atual() -> str | None:
    return st.session_state.get(_TOKEN)


def _pedir(**acao) -> None:
    st.session_state[_ACAO] = {"id": uuid.uuid4().hex, **acao}


def iniciar_sessao(usuario: dict, lembrar: bool = False) -> None:
    st.session_state[_CHAVE] = usuario
    st.session_state.pop("_saiu", None)
    st.session_state["_entrou_agora"] = True     # entrou pelo formulário (não pela lembrança do aparelho)
    if not lembrar:
        return
    try:
        token = autenticacao.lembrar(obter_repositorio(), usuario["id"])
    except Exception:  # arquivo database/08_sessoes.sql ainda não rodado: entra sem lembrar
        return
    st.session_state[_TOKEN] = token
    _pedir(gravar=token)


def _montar(ler: str | None = None):
    """Coloca o componente (invisível) na página com a ação pendente."""
    with st.container(key="lembranca"):
        return _lembranca(key="dc_lembranca", data={**st.session_state.get(_ACAO, {}), "ler": ler},
                          on_token_change=lambda: None)


def sincronizar() -> dict | None:
    """Roda uma vez por execução, antes de tudo. Devolve a conta logada (ou None).

    Ao abrir o app, pergunta ao navegador se ele guardou um login válido; também
    grava ou apaga essa lembrança quando a pessoa entra ou sai.
    """
    usuario = usuario_atual()
    ler = not usuario and not st.session_state.get("_saiu") and not st.session_state.get("_restauro_tentado")
    if not ler and not st.session_state.get(_ACAO):
        return usuario
    leitura = st.session_state.setdefault("_leitura_id", uuid.uuid4().hex)
    resultado = _montar(ler=leitura if ler else None)
    if not ler:
        return usuario
    token = getattr(resultado, "token", None)
    if token is None:            # o navegador ainda não respondeu
        return None
    st.session_state["_restauro_tentado"] = True
    if not token:
        return None
    try:
        usuario = autenticacao.restaurar(obter_repositorio(), token)
    except Exception:
        return None
    if usuario:
        st.session_state[_CHAVE] = usuario
        st.session_state[_TOKEN] = token
        st.rerun()
    _pedir(apagar=True)          # chave vencida ou desconectada: limpa o navegador
    st.rerun()


def sair() -> None:
    """Esquece a conta, a lembrança deste aparelho e tudo que a tela guardou."""
    try:
        autenticacao.esquecer(obter_repositorio(), token_atual())
    except Exception:
        pass
    for chave in list(st.session_state.keys()):
        if chave not in _MANTER:
            del st.session_state[chave]
    st.query_params.clear()
    st.session_state["_saiu"] = True
    _pedir(apagar=True)


# ---------- conta compartilhada ----------
def conta_ativa() -> dict:
    """Conta que está na tela: {"id", "nome", "propria"} (propria=False quando é um paciente acompanhado)."""
    usuario = usuario_atual() or {}
    return st.session_state.get("_conta_info") or {"id": usuario.get("id"), "nome": "Minha conta", "propria": True}


def escolher_conta(usuario: dict) -> tuple[list[dict], dict]:
    """Lista a própria conta e os pacientes acompanhados e decide qual mostrar."""
    # Falha de comunicação NÃO vira "lista vazia": isso jogaria a pessoa para a própria conta como se o
    # acesso tivesse acabado. Só "arquivo SQL não rodado" vira lista vazia.
    try:
        pacientes = obter_repositorio().listar_pacientes(usuario["id"])
    except Exception as erro:
        if not migracao_ausente(erro):                   # banco fora do ar: a tela avisa e oferece tentar de novo
            raise VerificacaoIndisponivel() from erro
        pacientes = []                                   # arquivo database/10_compartilhar.sql ainda não rodado
    try:  # pacientes que a pessoa acompanha por uma instituição (arquivo database/23)
        ja = {str(p["id"]) for p in pacientes}
        pacientes = pacientes + [p for p in obter_repositorio().pacientes_institucionais(usuario["id"])
                                 if str(p["id"]) not in ja]
    except Exception as erro:
        if not migracao_ausente(erro):
            raise VerificacaoIndisponivel() from erro
    contas = [{"id": usuario["id"], "nome": "Minha conta", "propria": True}] + [
        {"id": str(p["id"]), "nome": nome_exibicao(p), "propria": False, "org": p.get("organizacao")}
        for p in pacientes]
    ids = [c["id"] for c in contas]
    atual = st.session_state.get("_conta_ativa")
    if atual not in ids:
        atual = usuario["id"]
        if pacientes and not st.session_state.get("_conta_decidida"):
            # quem só cuida (sem remédios próprios) já abre na conta do paciente
            if not Perfil.de_dict(obter_repositorio(usuario["id"]).obter_perfil()).iniciado_em:
                atual = contas[1]["id"]
    st.session_state["_conta_decidida"] = True
    st.session_state["_conta_ativa"] = atual
    ativa = next(c for c in contas if c["id"] == atual)
    st.session_state["_conta_info"] = ativa
    return contas, ativa


def trocar_conta(conta_id: str) -> None:
    st.session_state["_conta_ativa"] = conta_id
