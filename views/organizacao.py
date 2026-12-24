"""Central institucional (fase 4): cartão "Instituições" (tela Rede) e painel do administrador.

A tela só manda ids para escolher o alvo. Quem pode o quê é conferido no banco a cada clique,
com a conta logada lida no servidor (usuario_atual), nunca com um id vindo da tela.
"""
from __future__ import annotations

import unicodedata

import streamlit as st

from core.tempo import para_datetime
from core.config import FUSO
from data import obter_repositorio
from services import organizacoes as org
from services import plataforma
from services.autenticacao import ErroConta
from services.compartilhar import _hash, link_convite
from ui.componentes import (alert_card, e, empty_state, grade, html, largura_ampla, metric_card, metric_grid,
                            patient_card, secao, status_badge, titulo_tela)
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
    html(patient_card(nome, org.TIPOS.get(o.get("tipo"), ""),
                      [status_badge(org.STATUS.get(status, status), TOM_STATUS.get(status, ""))]))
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
    html(patient_card(nome, "Equipes: " + ", ".join(equipes) if equipes else "Sem equipe",
                      [status_badge(org.nome_papel(papel), "brand", "pessoa")]))
    if papel == "admin_institucional":
        st.button("Abrir painel da instituição", type="primary", width="stretch", icon=":material/apartment:",
                  key=f"painel_{oid[:8]}", on_click=_ir_painel, args=(oid,))
    with st.popover("Sair da instituição", width="stretch", icon=":material/logout:"):
        st.write(f"Você deixa de atender os pacientes da **{nome}** na hora.")
        st.button("Confirmar", type="primary", width="stretch", key=f"sair_org_{oid[:8]}",
                  on_click=lambda: _fazer(lambda: org.remover_membro(obter_repositorio(), _eu(), oid, _eu()),
                                          f"Você saiu de {nome}."))


def cartao() -> None:
    """Na tela Rede, conta própria: instituições que atendem você e de que você faz parte.

    Só aparece para quem tem relação com alguma instituição (paciente atendido ou membro) ou foi
    autorizado pela plataforma a criar uma. Paciente, familiar e cuidador sem instituição não veem nada.
    """
    base, eu = obter_repositorio(), _eu()
    try:
        como_paciente = org.do_paciente(base, eu)
        como_membro = org.minhas(base, eu)
    except ErroConta as erro:
        with st.container(key="card_instituicoes"):
            secao("Instituições")
            st.caption(str(erro))
        return
    pode_criar = plataforma.pode_criar_instituicao(base, eu)     # o banco confere de novo ao criar
    if not (como_paciente or como_membro or pode_criar):
        return
    with st.container(key="card_instituicoes"):
        secao("Instituições")
        if como_paciente:
            html('<p class="dc org-grupo">Que atendem você</p>')
            for o in como_paciente:
                _paciente(o)
        if como_membro:
            if como_paciente:
                st.divider()
            html('<p class="dc org-grupo">Onde você trabalha</p>')
            for o in como_membro:
                _membro(o)
        if not como_paciente and not como_membro:
            st.write("Clínicas, casas de repouso e empresas de cuidadores podem organizar equipes para "
                     "acompanhar pacientes. Recebeu um código de uma instituição? Digite em "
                     "**Conta compartilhada**, acima.")
        if not pode_criar:
            return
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
    html(f'<div class="dc org-codigo" role="status"><p class="lb">Código para {e(quem)}</p>'
         f'<p class="cd">{e(codigo)}</p><p class="ht">Vale {org.CONVITE_HORAS} horas e uma vez só.</p></div>')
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


POR_PAGINA = 10


def _normal(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto or "") if unicodedata.category(c) != "Mn").lower()


def _ir_pagina(n: int) -> None:
    st.session_state["org_pac_pagina"] = n


def _filtrar_pacientes(ind: dict, dados: dict) -> list[dict]:
    """Busca, situação e equipe (só dados administrativos)."""
    pacientes = ind["pacientes"]
    filtros = {"todos": ("Todos", lambda p: True),
               "sem_cuidador": ("Sem cuidador", lambda p: p["sem_cuidador"]),
               "pendente": ("Aguardando autorização", lambda p: p.get("autorizacao") == "pendente"),
               "revogada": ("Autorização retirada", lambda p: p.get("autorizacao") == "revogada")}
    busca = ""
    if len(pacientes) > 5:
        busca = st.text_input("Buscar paciente", placeholder="Buscar paciente pelo nome", key="org_pac_busca",
                              icon=":material/search:", label_visibility="collapsed")
    escolha, equipe = "todos", "*"
    if len(pacientes) > 1:
        escolha = st.pills("Situação", list(filtros), default="todos", key="org_pac_filtro",
                           label_visibility="collapsed",
                           format_func=lambda k: f"{filtros[k][0]} ({sum(map(filtros[k][1], pacientes))})") or "todos"
        if dados["equipes"]:
            opcoes = {"*": "Todas as equipes", "-": "Sem equipe",
                      **{str(q["id"]): f"Equipe {q['nome']}" for q in dados["equipes"]}}
            equipe = st.selectbox("Equipe", list(opcoes), format_func=opcoes.get, key="org_pac_equipe",
                                  label_visibility="collapsed")
    termo = _normal(busca.strip())
    lista = [p for p in pacientes if filtros[escolha][1](p) and (not termo or termo in _normal(p["nome"]))
             and (equipe == "*" or (equipe == "-" and not p["equipes_ids"]) or equipe in p["equipes_ids"])]
    # sem cuidador e aguardando primeiro
    lista.sort(key=lambda p: (not p["sem_cuidador"], p.get("autorizacao") != "pendente", _normal(p["nome"])))
    assinatura = (termo, escolha, equipe)
    if st.session_state.get("_org_pac_assinatura") != assinatura:
        st.session_state["_org_pac_assinatura"] = assinatura
        st.session_state["org_pac_pagina"] = 0
    return lista


def _pacientes(org_id: str, dados: dict, ind: dict) -> None:
    clinicos = [m for m in dados["membros"] if m["papel"] != "admin_institucional"]
    opcoes = {f"Equipe {q['nome']}": ("equipe", q["id"]) for q in dados["equipes"]}
    opcoes.update({f"{m['nome']} ({org.nome_papel(m['papel']).lower()})": ("membro", m["usuario_id"]) for m in clinicos})
    with st.container(key="card_org_pacientes"):
        secao("Pacientes", _qtd(len(dados["pacientes"]), "paciente", "pacientes"))
        st.caption("Você vê só o nome e a situação. Os dados de saúde aparecem apenas para quem está atribuído "
                   "e só depois que o paciente autoriza.")
        if not dados["pacientes"]:
            empty_state("Nenhum paciente ainda", "Gere um código e envie para ele.", "pessoas")
        lista = _filtrar_pacientes(ind, dados)
        if dados["pacientes"] and not lista:
            empty_state("Nenhum paciente encontrado", "Confira a busca ou escolha outro filtro.", "pessoas")
        paginas = max(1, -(-len(lista) // POR_PAGINA))
        pagina = min(st.session_state.get("org_pac_pagina", 0), paginas - 1)
        for p in lista[pagina * POR_PAGINA:(pagina + 1) * POR_PAGINA]:
            pid, status = p["paciente_id"], p["autorizacao"]
            atrib = p.get("atribuicoes") or []
            atendido = ("Atendido por: " + ", ".join(f"equipe {a['equipe']}" if a.get("equipe") else a.get("membro") or ""
                                                     for a in atrib) + (" (equipe sem ninguém)" if atrib and not p["atendentes"] else "")
                        if atrib else "Ainda sem equipe ou pessoa.")
            selos = [status_badge(org.STATUS.get(status, status).replace("sua ", ""), TOM_STATUS.get(status, ""))]
            if p["sem_cuidador"]:
                selos.insert(0, status_badge("Sem cuidador", "bad"))
            html(f'<div class="dc org-item">{patient_card(p["nome"], atendido, selos)}</div>')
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
        if paginas > 1:
            with st.container(horizontal=True, vertical_alignment="center", key="org_pac_paginas"):
                st.button("Anterior", key="org_pac_ant", icon=":material/chevron_left:", disabled=pagina == 0,
                          on_click=_ir_pagina, args=(pagina - 1,))
                html(f'<p class="dc dc-mu" style="margin:0;text-align:center;white-space:nowrap">'
                     f'{pagina + 1} de {paginas}</p>')
                st.button("Próxima", key="org_pac_prox", icon=":material/chevron_right:", icon_position="right",
                          disabled=pagina >= paginas - 1, on_click=_ir_pagina, args=(pagina + 1,))
        st.button("Convidar paciente", width="stretch", icon=":material/person_add:", key="org_conv_paciente",
                  on_click=_gerar, args=(org_id, "", "paciente"))


def _membros(org_id: str, dados: dict, ind: dict) -> None:
    eu = _eu()
    with st.container(key="card_org_membros"):
        secao("Profissionais", _qtd(len(dados["membros"]), "membro", "membros"))
        membros = dados["membros"]
        if len(membros) > 6:
            busca = _normal(st.text_input("Buscar profissional", placeholder="Buscar pelo nome", key="org_mem_busca",
                                          icon=":material/search:", label_visibility="collapsed").strip())
            membros = [m for m in membros if not busca or busca in _normal(m["nome"])]
        ordem = list(org.PAPEIS_MEMBRO)
        membros = sorted(membros, key=lambda m: (ordem.index(m["papel"]) if m["papel"] in ordem else 9, _normal(m["nome"])))
        papel_atual = None
        for m in membros:
            mid = str(m["usuario_id"])
            if m["papel"] != papel_atual:
                papel_atual = m["papel"]
                n = sum(x["papel"] == papel_atual for x in dados["membros"])
                html(f'<p class="dc org-grupo">{e(org.nome_papel(papel_atual))} · {n}</p>')
            info = ind["membros"].get(mid, {"pacientes": 0, "equipes": []})
            if m["papel"] == "admin_institucional":
                detalhe = "Organiza a instituição · sem acesso a dados de saúde"
            else:
                detalhe = " · ".join(filter(None, [
                    f'{info["pacientes"]} paciente{"s" if info["pacientes"] != 1 else ""}',
                    ("Equipes: " + ", ".join(info["equipes"])) if info["equipes"] else "Sem equipe"]))
            parado = (m["papel"] != "admin_institucional" and not info["pacientes"] and not info["equipes"])
            html('<div class="dc org-item">'
                 + patient_card(m["nome"] + (" (você)" if mid == eu else ""), detalhe,
                                [status_badge("Sem pacientes", "wa")] if parado else None) + "</div>")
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


def _equipes(org_id: str, dados: dict, ind: dict) -> None:
    indic = {q["id"]: q for q in ind["equipes"]}
    nomes = {f"{m['nome']} ({org.nome_papel(m['papel']).lower()})": str(m["usuario_id"])
             for m in dados["membros"] if m["papel"] != "admin_institucional"}
    por_id = {v: k for k, v in nomes.items()}
    with st.container(key="card_org_equipes"):
        secao("Equipes", _qtd(len(dados["equipes"]), "equipe", "equipes"))
        if not dados["equipes"]:
            st.caption("Equipes ajudam a dividir os pacientes (ex.: Manhã, Noite, Ala B).")
        for q in dados["equipes"]:
            qid = str(q["id"])
            membros = {str(x) for x in q.get("membros") or []}
            n = indic.get(qid, {"membros": 0, "pacientes": 0, "aguardando": 0})
            selos = (status_badge(f'{n["membros"]} membro{"s" if n["membros"] != 1 else ""}', "brand" if n["membros"] else "wa", "pessoas")
                     + " " + status_badge(f'{n["pacientes"]} paciente{"s" if n["pacientes"] != 1 else ""}', "brand", "pessoa")
                     + (" " + status_badge(f'{n["aguardando"]} aguardando', "wa") if n["aguardando"] else ""))
            html(f'<p class="dc org-equipe"><b>{e(q["nome"])}</b> {selos}<br><span class="dc-mu">'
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


def _pendencias(ind: dict, resumo: str) -> None:
    """Pendências administrativas (nada de saúde: quem atende quem e a situação da autorização)."""
    pend = ind["pendencias"]
    tiles = [("bad", "alerta", pend["sem_cuidador"], "Pacientes sem cuidador"),
             ("wa", "relogio", pend["aguardando"], "Aguardando autorização"),
             ("wa", "pendente", pend["equipes_vazias"], "Equipes sem membros"),
             ("info", "bloqueio", pend["membros_parados"], "Profissionais sem pacientes")]
    secao("Pendências", resumo)
    metric_grid([metric_card(rot, v, i, t if v else "ok") for t, i, v, rot in tiles])


def _historico(org_id: str) -> None:
    with st.expander("Histórico de atribuições", icon=":material/history:"):
        try:
            eventos = org.historico_atribuicoes(obter_repositorio(), _eu(), org_id)
        except ErroConta as erro:
            st.caption(str(erro))
            return
        if eventos is None:
            st.caption("Para ver o histórico, rode o arquivo database/30_org_historico.sql no Supabase.")
            return
        if not eventos:
            st.caption("Nenhuma atribuição ainda.")
            return
        linhas = []
        for ev in eventos:
            quando = para_datetime(ev["quando"]).astimezone(FUSO).strftime("%d/%m %H:%M")
            verbo = "atribuído(a) a" if ev["acao"] == "atribuida" else "retirado(a) de"
            por = f' · por {e(ev["por"])}' if ev.get("por") else ""
            linhas.append(f'<p class="dc" style="margin:.35rem 0 0;font-size:.92rem"><span class="dc-mu">{quando}</span> · '
                          f'<b>{e(ev["paciente"])}</b> {verbo} {e(ev["alvo"])}{por}</p>')
        html("".join(linhas))
        st.caption("Mostra as últimas 60 mudanças. Nenhum dado de saúde aparece aqui.")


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
        empty_state("Você não administra nenhuma instituição", "O painel aparece para o administrador.", "predio")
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
    largura_ampla()
    titulo_tela(info["nome"], f"{org.TIPOS.get(info.get('tipo'), '')} · painel do administrador")
    alert_card("Você organiza a instituição, sem acesso a dados de saúde",
               "Aqui aparecem só nomes, equipes e a situação da autorização de cada paciente.", "info", "escudo")
    resumo = " · ".join(_qtd(len(dados[k]), um, varios) for k, um, varios in (
        ("pacientes", "paciente", "pacientes"), ("membros", "membro", "membros"), ("equipes", "equipe", "equipes")))
    ind = org.indicadores(dados)
    if dados["pacientes"] or dados["membros"]:
        _pendencias(ind, resumo)
    else:
        secao("Resumo", resumo)
    _codigo_gerado(org_id)
    # computador: pacientes à esquerda; equipes e profissionais à direita. Celular: um embaixo do outro
    with grade("org_painel"):
        col_pac, col_lado = st.columns([3, 2], gap="medium")
    with col_pac:
        _pacientes(org_id, dados, ind)
    with col_lado:
        _equipes(org_id, dados, ind)
        _membros(org_id, dados, ind)
    _convites(org_id, dados)
    _historico(org_id)
    auditoria.da_instituicao(org_id)
