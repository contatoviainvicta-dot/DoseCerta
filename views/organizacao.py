"""Central institucional (fase 4): cartão "Instituições" (tela Rede) e painel do administrador.

A tela só manda ids para escolher o alvo. Quem pode o quê é conferido no banco a cada clique,
com a conta logada lida no servidor (usuario_atual), nunca com um id vindo da tela.
"""
from __future__ import annotations

import streamlit as st

from core.tempo import para_datetime
from core.config import FUSO
from data import obter_repositorio
from services import organizacoes as org
from services.autenticacao import ErroConta
from services.compartilhar import _hash, link_convite
from ui.componentes import chip, e, html, secao, titulo_tela
from ui.sessao import trocar_conta, usuario_atual
from views import auditoria

TOM_STATUS = {"ativa": "ok", "pendente": "wa", "revogada": "bad"}
_NOMES_PERM = dict(org.PERMISSOES_INSTITUICAO)


def _eu() -> str:
    return (usuario_atual() or {}).get("id", "")


def _fazer(acao, ok: str = "", **extra) -> bool:
    """Roda a ação (callback). A recusa do banco aparece como erro, sem derrubar a tela."""
    try:
        acao()
    except ErroConta as erro:
        st.session_state["_aviso_erro"] = str(erro)
        return False
    if ok:
        st.session_state["_aviso"] = ok
    st.session_state.update(extra)
    return True


def _ir_painel(org_id: str) -> None:
    trocar_conta(_eu())
    st.session_state.update(_org_ativa=org_id, aba="organizacao")
    st.query_params["aba"] = "organizacao"


def _voltar() -> None:
    st.session_state["aba"] = "rede"
    st.query_params["aba"] = "rede"


# =====================================================================================
# Cartão "Instituições" na tela Rede (conta própria)
# =====================================================================================
def _criar(chave_nome: str, chave_tipo: str) -> None:
    nome, tipo = st.session_state.get(chave_nome, ""), st.session_state.get(chave_tipo, "clinica")
    novo = {}

    def acao():
        novo["id"] = org.criar(obter_repositorio(), _eu(), nome, tipo)
    if _fazer(acao, f"Instituição {nome.strip()} criada. Você é o administrador."):
        _ir_painel(novo["id"])


def _autorizar(org_id: str, nome: str) -> None:
    escolhidas = [p for p, _ in org.PERMISSOES_INSTITUICAO if st.session_state.get(f"aut_{org_id[:8]}_{p}")]
    _fazer(lambda: org.autorizar(obter_repositorio(), _eu(), org_id, escolhidas),
           f"Pronto: {nome} pode acompanhar você com as permissões escolhidas.")


def _paciente(o: dict) -> None:
    oid, nome, status = str(o["organizacao_id"]), o["nome"], o["status"]
    html(f'<div class="dc dc-row" style="margin-top:.4rem"><div><b>{e(nome)}</b><br>'
         f'<span class="dc-mu" style="font-size:.9rem">{e(org.TIPOS.get(o.get("tipo"), ""))}</span></div>'
         f'<span>{chip(org.STATUS.get(status, status), TOM_STATUS.get(status, ""))}</span></div>')
    quem = [f"equipe {x}" for x in o.get("equipes") or []] + list(o.get("pessoas") or [])
    if quem:
        st.caption("Quem atende você: " + ", ".join(quem))
    elif status == "ativa":
        st.caption("A instituição ainda não escolheu quem vai atender você.")
    if status == "ativa":
        st.caption("Liberado: " + ", ".join(_NOMES_PERM[p][0].lower() + _NOMES_PERM[p][1:] for p, _ in org.PERMISSOES_INSTITUICAO
                                             if p in (o.get("permissoes") or [])) + ".")
    else:
        st.caption("Ninguém da instituição vê seus dados até você autorizar.")
    with st.popover("Mudar autorização" if status == "ativa" else "Autorizar", width="stretch",
                    icon=":material/verified_user:"):
        st.write(f"O que as pessoas da **{nome}** que atendem você podem fazer:")
        atuais = set(o.get("permissoes") or []) if status == "ativa" else set(org.SUGESTAO_PACIENTE)
        with st.form(f"form_aut_{oid[:8]}", border=False):
            for p, rotulo in org.PERMISSOES_INSTITUICAO:
                st.checkbox(rotulo, value=p in atuais, key=f"aut_{oid[:8]}_{p}")
            st.caption("Cada pessoa só usa o que o papel dela permite (ex.: profissional de saúde não registra "
                       "doses). Alterar a receita e os cuidadores continua só com você. O administrador da "
                       "instituição não vê seus dados.")
            st.form_submit_button("Salvar autorização", type="primary", width="stretch",
                                  on_click=_autorizar, args=(oid, nome))
    if status == "ativa":
        st.button("Retirar autorização", width="stretch", icon=":material/block:", key=f"rev_{oid[:8]}",
                  on_click=lambda: _fazer(lambda: org.revogar(obter_repositorio(), _eu(), oid),
                                          f"{nome} não vê mais seus dados."))
    with st.popover("Desvincular", width="stretch", icon=":material/link_off:"):
        st.write(f"Você sai da lista de pacientes da **{nome}**. Para voltar, peça um código novo.")
        st.button("Confirmar", type="primary", width="stretch", key=f"desv_{oid[:8]}",
                  on_click=lambda: _fazer(lambda: org.desvincular(obter_repositorio(), _eu(), oid),
                                          f"Você foi desvinculado de {nome}."))


def _membro(o: dict) -> None:
    oid, nome, papel = str(o["organizacao_id"]), o["nome"], o["papel"]
    equipes = o.get("equipes") or []
    html(f'<div class="dc dc-row" style="margin-top:.4rem"><div><b>{e(nome)}</b><br>'
         f'<span class="dc-mu" style="font-size:.9rem">{e("Equipes: " + ", ".join(equipes) if equipes else "Sem equipe")}'
         f'</span></div><span>{chip(org.nome_papel(papel))}</span></div>')
    if papel == "admin_institucional":
        st.button("Abrir painel da instituição", type="primary", width="stretch", icon=":material/apartment:",
                  key=f"painel_{oid[:8]}", on_click=_ir_painel, args=(oid,))
    with st.popover("Sair da instituição", width="stretch", icon=":material/logout:"):
        st.write(f"Você deixa de atender os pacientes da **{nome}** na hora.")
        st.button("Confirmar", type="primary", width="stretch", key=f"sair_org_{oid[:8]}",
                  on_click=lambda: _fazer(lambda: org.remover_membro(obter_repositorio(), _eu(), oid, _eu()),
                                          f"Você saiu de {nome}."))


def cartao() -> None:
    """Na tela Rede, conta própria: instituições que atendem você e de que você faz parte."""
    base, eu = obter_repositorio(), _eu()
    with st.container(key="card_instituicoes"):
        st.subheader("Instituições")
        try:
            como_paciente = org.do_paciente(base, eu)
            como_membro = org.minhas(base, eu)
        except ErroConta as erro:
            st.caption(str(erro))
            return
        if como_paciente:
            st.markdown("**Que atendem você**")
            for o in como_paciente:
                _paciente(o)
        if como_membro:
            if como_paciente:
                st.divider()
            st.markdown("**Onde você trabalha**")
            for o in como_membro:
                _membro(o)
        if not como_paciente and not como_membro:
            st.write("Clínicas, casas de repouso e empresas de cuidadores podem organizar equipes para "
                     "acompanhar pacientes. Recebeu um código de uma instituição? Digite em "
                     "**Conta compartilhada**, acima.")
        with st.popover("Criar uma instituição", width="stretch", icon=":material/add_business:"):
            with st.form("form_criar_org", border=False, clear_on_submit=True):
                st.text_input("Nome", max_chars=80, key="org_novo_nome", placeholder="Ex.: Clínica Bem Viver")
                st.selectbox("Tipo", list(org.TIPOS), format_func=org.TIPOS.get, key="org_novo_tipo")
                st.caption("Você será o administrador: organiza membros, equipes e pacientes, sem ver dados de saúde.")
                st.form_submit_button("Criar", type="primary", width="stretch", on_click=_criar,
                                      args=("org_novo_nome", "org_novo_tipo"))


# =====================================================================================
# Painel do administrador (aba "organizacao")
# =====================================================================================
def _gerar(org_id: str, chave_papel: str, papel: str | None = None) -> None:
    papel = papel or st.session_state.get(chave_papel) or "cuidador"
    out = {}

    def acao():
        out["c"] = org.gerar_convite(obter_repositorio(), _eu(), org_id, papel)
    if _fazer(acao):
        st.session_state["_org_codigo"] = (org_id, out["c"], papel)


def _codigo_gerado(org_id: str) -> None:
    gerado = st.session_state.get("_org_codigo")
    if not gerado or gerado[0] != org_id:
        return
    _, codigo, papel = gerado
    quem = "o paciente" if papel == "paciente" else f"a pessoa ({org.nome_papel(papel).lower()})"
    html(f'<div class="dc dc-aviso ok" style="display:block;text-align:center;color:var(--ink)">'
         f'<p class="dc-mu" style="margin:0">Código para {e(quem)}</p>'
         f'<p style="font-size:2rem;font-weight:800;letter-spacing:.12em;margin:0">{e(codigo)}</p>'
         f'<p class="dc-mu" style="margin:0;font-size:.9rem">Vale {org.CONVITE_HORAS} horas e uma vez só.</p></div>')
    if link := link_convite(st.context.url, codigo):
        st.code(link, language=None)
    st.caption("A pessoa abre o link (ou digita o código em Rede › Conta compartilhada) e entra com o e-mail dela."
               + (" Depois, ela precisa autorizar a instituição." if papel == "paciente" else ""))


def _atribuir(org_id: str, paciente_id: str, opcoes: dict) -> None:
    escolha = st.session_state.get(f"atr_{paciente_id[:8]}")
    if not escolha:
        st.session_state["_aviso_erro"] = "Escolha uma equipe ou uma pessoa."
        return
    tipo, alvo = opcoes[escolha]
    _fazer(lambda: org.atribuir(obter_repositorio(), _eu(), org_id, paciente_id,
                                equipe_id=alvo if tipo == "equipe" else None,
                                membro_id=alvo if tipo == "membro" else None), "Paciente atribuído.")


def _pacientes(org_id: str, dados: dict) -> None:
    clinicos = [m for m in dados["membros"] if m["papel"] != "admin_institucional"]
    opcoes = {f"Equipe {q['nome']}": ("equipe", q["id"]) for q in dados["equipes"]}
    opcoes.update({f"{m['nome']} ({org.nome_papel(m['papel']).lower()})": ("membro", m["usuario_id"]) for m in clinicos})
    with st.container(key="card_org_pacientes"):
        st.subheader("Pacientes")
        st.caption("Você vê só o nome e a situação. Os dados de saúde aparecem apenas para quem está atribuído "
                   "e só depois que o paciente autoriza.")
        if not dados["pacientes"]:
            st.write("Nenhum paciente ainda. Gere um código e envie para ele.")
        for p in dados["pacientes"]:
            pid, status = str(p["paciente_id"]), p["autorizacao"]
            html(f'<div class="dc dc-row" style="margin-top:.5rem"><b>{e(p["nome"])}</b>'
                 f'<span>{chip(org.STATUS.get(status, status).replace("sua ", ""), TOM_STATUS.get(status, ""))}</span></div>')
            atrib = p.get("atribuicoes") or []
            st.caption("Atendido por: " + ", ".join(f"equipe {a['equipe']}" if a.get("equipe") else a.get("membro") or ""
                                                   for a in atrib) if atrib else "Ainda sem equipe ou pessoa.")
            with st.popover("Atribuir / retirar", width="stretch", icon=":material/assignment_ind:"):
                if opcoes:
                    with st.form(f"form_atr_{pid[:8]}", border=False):
                        st.selectbox("Atribuir a", list(opcoes), index=None, key=f"atr_{pid[:8]}",
                                     placeholder="Escolha uma equipe ou pessoa")
                        st.form_submit_button("Atribuir", type="primary", width="stretch",
                                              on_click=_atribuir, args=(org_id, pid, opcoes))
                else:
                    st.caption("Convide membros ou crie uma equipe primeiro.")
                for a in atrib:
                    rot = f"Equipe {a['equipe']}" if a.get("equipe") else a.get("membro")
                    st.button(f"Retirar: {rot}", width="stretch", key=f"ratr_{str(a['id'])[:12]}",
                              icon=":material/remove_circle:",
                              on_click=lambda aid=str(a["id"]): _fazer(
                                  lambda: org.remover_atribuicao(obter_repositorio(), _eu(), aid), "Atribuição retirada."))
        st.button("Convidar paciente", width="stretch", icon=":material/person_add:", key="org_conv_paciente",
                  on_click=_gerar, args=(org_id, "", "paciente"))


def _membros(org_id: str, dados: dict) -> None:
    eu = _eu()
    with st.container(key="card_org_membros"):
        st.subheader("Membros")
        for m in dados["membros"]:
            mid = str(m["usuario_id"])
            html(f'<div class="dc dc-row" style="margin-top:.4rem"><b>{e(m["nome"])}{" (você)" if mid == eu else ""}</b>'
                 f'<span>{chip(org.nome_papel(m["papel"]))}</span></div>')
            if mid != eu:
                with st.popover("Remover", width="stretch", icon=":material/person_remove:"):
                    st.write(f"**{m['nome']}** perde na hora o acesso aos pacientes desta instituição.")
                    st.button("Confirmar", type="primary", width="stretch", key=f"rmem_{mid[:8]}",
                              on_click=lambda mid=mid, n=m["nome"]: _fazer(
                                  lambda: org.remover_membro(obter_repositorio(), eu, org_id, mid), f"{n} foi removido."))
        st.divider()
        st.segmented_control("Papel de quem vai entrar", list(org.PAPEIS_MEMBRO), format_func=org.PAPEIS_MEMBRO.get,
                             default="cuidador", key="org_papel", width="stretch")
        st.caption(org.AJUDA_PAPEL.get(st.session_state.get("org_papel") or "cuidador", ""))
        st.button("Gerar código para membro", width="stretch", icon=":material/key:", key="org_conv_membro",
                  on_click=_gerar, args=(org_id, "org_papel"))


def _salvar_equipe(equipe_id: str, antes: set, chave: str, nomes: dict) -> None:
    depois = {nomes[n] for n in st.session_state.get(chave) or []}
    base, eu = obter_repositorio(), _eu()

    def acao():
        for mid in depois - antes:
            org.equipe_membro(base, eu, equipe_id, mid, True)
        for mid in antes - depois:
            org.equipe_membro(base, eu, equipe_id, mid, False)
    _fazer(acao, "Equipe atualizada.")


def _equipes(org_id: str, dados: dict) -> None:
    nomes = {f"{m['nome']} ({org.nome_papel(m['papel']).lower()})": str(m["usuario_id"])
             for m in dados["membros"] if m["papel"] != "admin_institucional"}
    por_id = {v: k for k, v in nomes.items()}
    with st.container(key="card_org_equipes"):
        st.subheader("Equipes")
        if not dados["equipes"]:
            st.caption("Equipes ajudam a dividir os pacientes (ex.: Manhã, Noite, Ala B).")
        for q in dados["equipes"]:
            qid = str(q["id"])
            membros = {str(x) for x in q.get("membros") or []}
            html(f'<p class="dc" style="margin:.4rem 0 0"><b>{e(q["nome"])}</b><br><span class="dc-mu" style="font-size:.9rem">'
                 f'{e(", ".join(por_id.get(x, "") for x in membros if x in por_id) or "Sem membros")}</span></p>')
            with st.popover("Membros da equipe", width="stretch", icon=":material/groups:"):
                chave = f"eqm_{qid[:8]}"
                with st.form(f"form_{chave}", border=False):
                    st.multiselect("Quem faz parte", list(nomes), default=[por_id[x] for x in membros if x in por_id],
                                   key=chave, placeholder="Escolha os membros")
                    st.form_submit_button("Salvar", type="primary", width="stretch", on_click=_salvar_equipe,
                                          args=(qid, membros & set(nomes.values()), chave, nomes))
        with st.form("form_nova_equipe", border=False, clear_on_submit=True):
            st.text_input("Nova equipe", max_chars=60, key="org_nova_equipe", placeholder="Ex.: Plantão da manhã")
            st.form_submit_button("Criar equipe", width="stretch", icon=":material/add:",
                                  on_click=lambda: _fazer(lambda: org.criar_equipe(
                                      obter_repositorio(), _eu(), org_id, st.session_state.get("org_nova_equipe", "")),
                                      "Equipe criada."))


def _convites(org_id: str, dados: dict) -> None:
    if not dados["convites"]:
        return
    gerado = st.session_state.get("_org_codigo")
    with st.expander(f"Códigos ainda não usados ({len(dados['convites'])})"):
        for c in dados["convites"]:
            ate = para_datetime(c["expira_em"]).astimezone(FUSO).strftime("%d/%m %H:%M")
            st.caption(f"{org.nome_papel(c['papel']) if c['papel'] != 'paciente' else 'Paciente'} · vale até {ate}")

            def cancelar(h=c["codigo_hash"]):
                if _fazer(lambda: org.cancelar_convite(obter_repositorio(), _eu(), h), "Código cancelado."):
                    if gerado and _hash(gerado[1]) == h:
                        st.session_state.pop("_org_codigo", None)
            st.button("Cancelar", key=f"corg_{c['codigo_hash'][-12:]}", icon=":material/block:", on_click=cancelar)


def _qtd(n: int, um: str, varios: str) -> str:
    return f"{n} {um if n == 1 else varios}"


def render_painel() -> None:
    eu = _eu()
    st.button("Voltar", type="tertiary", icon=":material/arrow_back:", key="org_voltar", on_click=_voltar)
    try:
        admin = [o for o in org.minhas(obter_repositorio(), eu) if o["papel"] == "admin_institucional"]
    except ErroConta as erro:
        st.error(str(erro))
        return
    if not admin:
        titulo_tela("Instituição")
        st.info("Você não administra nenhuma instituição.")
        return
    ids = [str(o["organizacao_id"]) for o in admin]
    if st.session_state.get("_org_ativa") not in ids:
        st.session_state["_org_ativa"] = ids[0]
    if len(ids) > 1:
        nomes = {str(o["organizacao_id"]): o["nome"] for o in admin}
        st.selectbox("Instituição", ids, format_func=nomes.get, key="_org_ativa")
    org_id = st.session_state["_org_ativa"]
    try:
        dados = org.painel(obter_repositorio(), eu, org_id)   # o banco confere de novo que você é administrador
    except ErroConta as erro:
        st.error(str(erro))
        return
    info = dados["organizacao"]
    titulo_tela(info["nome"], f"{org.TIPOS.get(info.get('tipo'), '')} · painel do administrador")
    secao("Resumo", " · ".join(_qtd(len(dados[k]), um, varios) for k, um, varios in (
        ("pacientes", "paciente", "pacientes"), ("membros", "membro", "membros"), ("equipes", "equipe", "equipes"))))
    _codigo_gerado(org_id)
    _pacientes(org_id, dados)
    _equipes(org_id, dados)
    _membros(org_id, dados)
    _convites(org_id, dados)
    auditoria.da_instituicao(org_id)
