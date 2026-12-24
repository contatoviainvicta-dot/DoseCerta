"""Cartão "Conta compartilhada" (tela Rede) e o formulário do código de convite."""
from __future__ import annotations

import streamlit as st

from data import obter_repositorio
from services import organizacoes
from services.autenticacao import ErroConta
from core.config import FUSO
from core.tempo import para_datetime
from services.autorizador import PADRAO
from services.compartilhar import (CONVITE_HORAS, ERRO_PROPRIO, PAPEIS, PERMISSOES_EDITAVEIS, _hash, aceitar,
                                   cancelar_convite, confirmar_permissoes, consultar, definir_permissoes,
                                   gerar_convite, link_convite, vinculos_a_revisar,
                                   mensagem_whatsapp, nome_exibicao)
from ui.componentes import e, html
from ui.sessao import sair, trocar_conta, usuario_atual


def aceitar_codigo(codigo: str) -> bool:
    """Aceita o convite para a conta logada; mostra o resultado no próximo carregamento."""
    usuario = usuario_atual() or {}
    repo = obter_repositorio()
    try:
        normal = consultar(repo, codigo)
    except Exception:
        normal = None
    if normal is None and organizacoes.consultar(repo, codigo) is not None:   # código de uma instituição
        return _aceitar_instituicao(repo, codigo, usuario.get("id", ""))
    try:
        paciente = aceitar(repo, codigo, usuario.get("id", ""))
    except ErroConta as erro:
        st.session_state["_erro_convite"] = str(erro)
        return False
    except Exception:
        st.session_state["_erro_convite"] = ("Não consegui falar com o banco de dados. Confira se o arquivo "
                                             "database/10_compartilhar.sql foi executado no Supabase.")
        return False
    nome = next((nome_exibicao(p) for p in repo.listar_pacientes(usuario["id"]) if str(p["id"]) == paciente), "")
    trocar_conta(paciente)
    st.session_state["aba"] = "hoje"
    st.session_state["_aviso"] = f"Pronto! Agora você acompanha {nome or 'esta pessoa'}."
    return True


def _aceitar_instituicao(repo, codigo: str, usuario_id: str) -> bool:
    try:
        r = organizacoes.aceitar(repo, usuario_id, codigo)
    except ErroConta as erro:
        st.session_state["_erro_convite"] = str(erro)
        return False
    trocar_conta(usuario_id)
    st.session_state["aba"] = "rede"
    if r.get("papel") == "paciente":
        st.session_state["_aviso_info"] = (f"Você foi vinculado à {r.get('nome')}. Ela ainda não vê seus dados: "
                                           "para liberar, toque em Autorizar no cartão Instituições, aqui na Rede.")
    else:
        st.session_state["_aviso_info"] = (f"Agora você faz parte da {r.get('nome')} como "
                                           f"{organizacoes.nome_papel(r.get('papel')).lower()}. Os pacientes aparecem "
                                           "quando o administrador atribuir e o paciente autorizar.")
    return True


def _esquecer_convite() -> None:
    st.session_state.pop("_convite", None)
    st.query_params.pop("convite", None)


def _aceitar_do_cartao(codigo: str) -> None:
    _esquecer_convite()
    if not aceitar_codigo(codigo):
        st.session_state["_aviso_erro"] = st.session_state.pop("_erro_convite", "")


def _outra_conta(codigo: str) -> None:
    sair()
    st.session_state["_convite"] = codigo
    st.query_params["convite"] = codigo


def cartao_convite(codigo: str) -> None:
    """Quem já estava conectado abriu um link de convite: pergunta antes de aceitar."""
    usuario = usuario_atual() or {}
    try:
        info = consultar(obter_repositorio(), codigo)
        acompanha = {str(p["id"]) for p in obter_repositorio().listar_pacientes(usuario.get("id", ""))}
    except Exception:
        info, acompanha = None, set()
    with st.container(key="card_convite"):
        st.subheader("Convite recebido")
        if info and info["paciente_id"] == usuario.get("id"):
            st.write(ERRO_PROPRIO)
            st.button("Entendi", type="primary", width="stretch", key="conv_ok", on_click=_esquecer_convite)
            return
        if info and info["paciente_id"] in acompanha:
            st.write(f"Você já acompanha {info['nome'] or 'esta pessoa'}. Escolha o nome no topo da tela.")
            st.button("Entendi", type="primary", width="stretch", key="conv_ok", on_click=_esquecer_convite)
            return
        if not info and (inst := organizacoes.consultar(obter_repositorio(), codigo)):
            if not inst.get("valido"):
                st.write("Este convite venceu, foi cancelado ou já foi usado. Peça um código novo para a instituição.")
                st.button("Entendi", type="primary", width="stretch", key="conv_ok", on_click=_esquecer_convite)
                return
            como = ("como paciente" if inst["papel"] == "paciente"
                    else f"como {organizacoes.nome_papel(inst['papel']).lower()}")
            st.write(f"A instituição **{inst['nome']}** convidou você para entrar {como}.")
            if inst["papel"] == "paciente":
                st.caption("Ela só verá seus dados depois que você autorizar, e você escolhe o quê.")
            html(f'<p class="dc dc-mu">Você está conectado como <b style="color:var(--ink)">{e(usuario.get("email", ""))}</b>.</p>')
            st.button("Aceitar com esta conta", type="primary", width="stretch", icon=":material/apartment:",
                      key="conv_aceitar", on_click=_aceitar_do_cartao, args=(codigo,))
            st.button("Entrar com outra conta", width="stretch", icon=":material/switch_account:", key="conv_outra",
                      on_click=_outra_conta, args=(codigo,))
            st.button("Agora não", type="tertiary", width="stretch", key="conv_nao", on_click=_esquecer_convite)
            return
        if not info or not info["valido"]:
            st.write("Este convite venceu, foi cancelado ou já foi usado. Peça um código novo para a pessoa.")
            st.button("Entendi", type="primary", width="stretch", key="conv_ok", on_click=_esquecer_convite)
            return
        quem = info["nome"] or "Uma pessoa"
        st.write(f"**{quem}** convidou você para acompanhar os remédios no DoseCerta.")
        html(f'<p class="dc dc-mu">Você está conectado como <b style="color:var(--ink)">{e(usuario.get("email", ""))}</b>.</p>')
        st.button("Aceitar com esta conta", type="primary", width="stretch", icon=":material/group_add:",
                  key="conv_aceitar", on_click=_aceitar_do_cartao, args=(codigo,))
        st.button("Entrar com outra conta", width="stretch", icon=":material/switch_account:", key="conv_outra",
                  on_click=_outra_conta, args=(codigo,))
        st.button("Agora não", type="tertiary", width="stretch", key="conv_nao", on_click=_esquecer_convite)


def form_codigo(chave: str) -> None:
    if erro := st.session_state.pop("_erro_convite", None):
        st.error(erro)
    with st.form(f"form_codigo_{chave}", border=False, clear_on_submit=True):
        codigo = st.text_input("Código de convite", max_chars=9, placeholder="K7QM-3XPA")
        if st.form_submit_button("Começar a acompanhar", width="stretch", icon=":material/group_add:"):
            aceitar_codigo(codigo)
            st.rerun()


def _pessoa(conta: dict) -> None:
    nome = nome_exibicao(conta)
    extra = f'<br><span class="dc-mu" style="font-size:.9rem">{e(conta["email"])}</span>' if nome != conta["email"] else ""
    html(f'<p class="dc" style="margin:.4rem 0 0"><b>{e(nome)}</b>{extra}</p>')


def _tirar_acesso(paciente_id: str, cuidador_id: str, aviso: str) -> None:
    quem = (usuario_atual() or {}).get("id")
    if not quem or quem not in (paciente_id, cuidador_id):   # só o paciente ou o próprio cuidador
        st.session_state["_aviso_erro"] = "Operação não permitida."
        return
    repo = obter_repositorio()
    try:
        repo.revogar_vinculo(paciente_id, cuidador_id, quem)   # guarda quem tirou (histórico)
    except Exception:  # arquivo database/21_central.sql ainda não rodado
        pass
    repo.remover_acesso(paciente_id, cuidador_id)
    st.session_state["_aviso"] = aviso


def render(ativa: dict) -> None:
    usuario = usuario_atual() or {}
    repo = obter_repositorio()
    with st.container(key="card_compartilhar"):
        st.subheader("Conta compartilhada")
        try:
            if ativa.get("propria"):
                _meus_cuidadores(repo, usuario)
                st.divider()
            _quem_acompanho(repo, usuario)
        except Exception as erro:  # tabelas novas ainda não criadas
            st.caption("Ainda não configurado: rode o arquivo database/10_compartilhar.sql no Supabase.")
            st.caption(type(erro).__name__)


def _papel_nome(papel: str) -> str:
    return PAPEIS.get(papel, (papel.title(),))[0]


def _quando(valor) -> str:
    return para_datetime(valor).astimezone(FUSO).strftime("%d/%m %H:%M") if valor else ""


def _salvar_permissoes(paciente_id: str, ator_id: str, nome: str) -> None:
    k = f"perm_{ator_id}_"
    papel = st.session_state.get(k + "papel") or "familiar"
    if st.session_state.get(k + "padrao"):
        escolhidas = [p for p, _ in PERMISSOES_EDITAVEIS if p in PADRAO[papel]]
    else:
        escolhidas = [p for p, _ in PERMISSOES_EDITAVEIS if st.session_state.get(k + p)]
    try:
        definir_permissoes(obter_repositorio(), (usuario_atual() or {}).get("id"), paciente_id, ator_id, papel,
                           escolhidas)
        st.session_state["_aviso"] = f"Permissões de {nome} atualizadas"
    except ErroConta as erro:
        st.session_state["_aviso_erro"] = str(erro)


def _permissoes(repo, usuario: dict, c: dict) -> None:
    """Popover com o papel e as permissões de uma pessoa que acompanha o paciente."""
    nome, ator = nome_exibicao(c), str(c["id"])
    atual = repo.permissoes_vinculo(usuario["id"], ator) or {"papel": "familiar", "permissoes": []}
    with st.popover("Permissões", width="stretch", icon=":material/tune:"):
        with st.form(key=f"form_perm_{ator}", border=False):
            quem = nome if c.get("nome") else "esta pessoa"     # e-mail viraria link
            html(f'<p class="dc" style="margin:0"><b>O que {e(quem)} pode fazer</b></p>')
            papeis = list(PAPEIS)
            st.radio("Papel", papeis, index=papeis.index(atual["papel"]) if atual["papel"] in papeis else 0,
                     format_func=_papel_nome, key=f"perm_{ator}_papel", horizontal=True)
            st.checkbox("Usar as permissões padrão do papel escolhido", key=f"perm_{ator}_padrao")
            st.caption("Ou marque uma por uma:")
            for perm, rotulo in PERMISSOES_EDITAVEIS:
                st.checkbox(rotulo, value=perm in atual["permissoes"], key=f"perm_{ator}_{perm}")
            st.caption("Só você pode convidar ou tirar pessoas e mexer no Telegram.")
            st.form_submit_button("Salvar", type="primary", width="stretch", on_click=_salvar_permissoes,
                                  args=(usuario["id"], ator, nome))


def _gerar_convite(paciente_id: str) -> None:
    papel = st.session_state.get("convite_papel") or st.session_state.get("_convite_papel") or "familiar"
    repo = obter_repositorio()
    try:
        codigo = gerar_convite(repo, paciente_id, papel)
    except Exception:  # arquivo database/22 ainda não rodado: só convite de familiar
        codigo, papel = gerar_convite(repo, paciente_id), "familiar"
    st.session_state["_convite_gerado"], st.session_state["_convite_papel"] = codigo, papel


def _cancelar_convite(paciente_id: str, codigo_hash: str) -> None:
    try:
        cancelar_convite(obter_repositorio(), (usuario_atual() or {}).get("id"), paciente_id, codigo_hash)
    except ErroConta as erro:
        st.session_state["_aviso_erro"] = str(erro)
        return
    gerado = st.session_state.get("_convite_gerado")
    if gerado and _hash(gerado) == codigo_hash:
        st.session_state.pop("_convite_gerado", None)
    st.session_state["_aviso"] = "Convite cancelado: o código não vale mais"


def _convites_pendentes(repo, usuario: dict) -> None:
    pendentes = repo.listar_convites(usuario["id"])
    if not pendentes:
        return
    st.markdown("**Convites ainda não usados**")
    for cv in pendentes:
        with st.container(horizontal=True, vertical_alignment="center"):
            html(f'<p class="dc" style="margin:0;flex:1"><b>{e(_papel_nome(cv["papel"]))}</b>'
                 f'<br><span class="dc-mu" style="font-size:.88rem">Criado {e(_quando(cv["criado_em"]))} · '
                 f'vale até {e(_quando(cv["expira_em"]))}</span></p>')
            st.button("Cancelar", key=f"cancelar_cv_{cv['codigo_hash'][-12:]}", icon=":material/block:",
                      on_click=_cancelar_convite, args=(usuario["id"], cv["codigo_hash"]))


def _historico(repo, usuario: dict) -> None:
    linhas = repo.historico_acessos(usuario["id"])
    if not linhas:
        return
    with st.expander("Histórico de acessos"):
        for h in linhas:
            nome = nome_exibicao(h)
            if h["status"] == "ativo":
                situacao = f"acompanha desde {_quando(h['concedido_em'])}"
            else:
                por = f" (por {h['revogado_por_nome']})" if h.get("revogado_por_nome") else ""
                situacao = f"de {_quando(h['concedido_em'])} até {_quando(h['revogado_em'])}{por}"
            html(f'<p class="dc" style="margin:.3rem 0"><b>{e(nome)}</b> · {e(_papel_nome(h["papel"]))}'
                 f'<br><span class="dc-mu" style="font-size:.88rem">{e(situacao)}</span></p>')
        st.caption("O histórico fica guardado mesmo depois de tirar o acesso.")


def _confirmar(paciente_id: str, ator_id: str, nome: str) -> None:
    try:
        confirmar_permissoes(obter_repositorio(), (usuario_atual() or {}).get("id"), paciente_id, ator_id)
        st.session_state["_aviso"] = f"Permissões de {nome} confirmadas"
    except ErroConta as erro:
        st.session_state["_aviso_erro"] = str(erro)


def _revisao(repo, usuario: dict) -> None:
    """Vínculos antigos (criados antes de existir a escolha de permissões): o paciente confirma ou ajusta."""
    pendentes = vinculos_a_revisar(repo, usuario["id"], usuario["id"])
    if not pendentes:
        return
    n = len(pendentes)
    with st.container(key="card_avisos_wa_revisao"):
        html(f'<p class="dc" style="margin:0"><b>Revise o que {"esta pessoa pode" if n == 1 else f"estas {n} pessoas podem"} '
             f'fazer</b><br><span class="dc-mu" style="font-size:.9rem">{"Ela entrou" if n == 1 else "Elas entraram"} antes '
             f'de existir a escolha de permissões e {"recebeu" if n == 1 else "receberam"} o padrão de familiar. '
             f'Confirme ou ajuste.</span></p>')
        for v in pendentes:
            nome = nome_exibicao(v)
            perms = set(v.get("permissoes") or [])
            receita = ' · <b style="color:var(--wa)">inclui alterar a receita</b>' if "gerenciar_medicamentos" in perms else ""
            fora = (f'<br><span class="dc-mu" style="font-size:.85rem">Tentou {v["fora_do_permitido"]} '
                    f'{"vez" if v["fora_do_permitido"] == 1 else "vezes"} algo além do permitido (últimos 30 dias)</span>'
                    if v.get("fora_do_permitido") else "")
            html(f'<p class="dc" style="margin:.5rem 0 .2rem"><b>{e(nome)}</b> · {e(_papel_nome(v["papel"]))} · '
                 f'{len(perms)} permissões{receita}{fora}</p>')
            st.button("Manter como está", key=f"rev_ok_{str(v['ator_id'])[:12]}", width="stretch",
                      icon=":material/check:", on_click=_confirmar, args=(usuario["id"], str(v["ator_id"]), nome))
        st.caption("Para mudar, toque em Permissões ao lado do nome, logo abaixo. Ao salvar, a revisão também conta.")


def _meus_cuidadores(repo, usuario: dict) -> None:
    cuidadores = repo.listar_cuidadores(usuario["id"])
    central_ok = True
    if cuidadores:
        _revisao(repo, usuario)
        st.markdown("**Quem acompanha você**")
        for c in cuidadores:
            _pessoa(c)
            if central_ok:
                try:
                    _permissoes(repo, usuario, c)
                except Exception:  # arquivos database/21 e 22 ainda não rodados
                    central_ok = False
            with st.popover("Tirar acesso", width="stretch", icon=":material/person_remove:"):
                st.write(f"{nome_exibicao(c)} não vai mais ver nem marcar os seus remédios.")
                st.button("Confirmar", type="primary", width="stretch", key=f"tirar_{c['id']}",
                          on_click=_tirar_acesso,
                          args=(usuario["id"], str(c["id"]), f"{nome_exibicao(c)} não acompanha mais você"))
    else:
        st.write("Um familiar pode ver e marcar seus remédios **pelo celular dele, com o login dele**, "
                 "de qualquer lugar.")

    bloco_convite(usuario)
    if central_ok:
        try:
            _convites_pendentes(repo, usuario)
            _historico(repo, usuario)
        except Exception:  # arquivos database/21 e 22 ainda não rodados
            pass


def bloco_convite(usuario: dict) -> None:
    """Escolher o papel e gerar o código de convite (usado na Rede e no onboarding)."""
    codigo = st.session_state.get("_convite_gerado")
    if not codigo:
        papel = st.segmented_control("Quem vai entrar", list(PAPEIS), default="familiar", format_func=_papel_nome,
                                     key="convite_papel", width="stretch") or "familiar"
        st.caption(PAPEIS[papel][1])
    else:
        papel = st.session_state.get("_convite_papel", "familiar")
    st.button("Gerar código de convite" if not codigo else "Gerar outro código", width="stretch",
              type="secondary" if codigo else "primary", icon=":material/key:", key="gerar_convite",
              on_click=_gerar_convite, args=(usuario["id"],))
    if codigo:
        html(f'<div class="dc" style="text-align:center;margin:.6rem 0"><p class="dc-mu" style="margin:0">Código de convite'
             f' · {e(_papel_nome(papel))}</p>'
             f'<p style="font-size:2rem;font-weight:800;letter-spacing:.12em;margin:0">{e(codigo)}</p>'
             f'<p class="dc-mu" style="margin:0;font-size:.9rem">Vale {CONVITE_HORAS} horas e só uma vez</p></div>')
        link = link_convite(st.context.url, codigo)
        perfil_nome = obter_repositorio(usuario["id"]).obter_perfil().get("nome") or ""
        st.link_button("Enviar convite pelo WhatsApp", width="stretch", type="primary", icon=":material/share:",
                       url=f"https://wa.me/?text={mensagem_whatsapp(perfil_nome, codigo, link)}")
        st.caption("A pessoa abre o link, entra (ou cria a conta dela) e pronto. Se preferir, passe só o código: "
                   "ela digita em **Rede › Conta compartilhada**.")


def _quem_acompanho(repo, usuario: dict) -> None:
    pacientes = repo.listar_pacientes(usuario["id"])
    if pacientes:
        st.markdown("**Pessoas que você acompanha**")
        for p in pacientes:
            nome = nome_exibicao(p)
            _pessoa(p)
            with st.popover("Deixar de acompanhar", width="stretch", icon=":material/person_remove:"):
                st.write(f"Você não vai mais ver os remédios de {nome}. Para voltar, peça um código novo.")
                st.button("Confirmar", type="primary", width="stretch", key=f"deixar_{p['id']}",
                          on_click=_tirar_acesso, args=(str(p["id"]), usuario["id"], f"Você deixou de acompanhar {nome}"))
    else:
        st.markdown("**Vai acompanhar outra pessoa?**")
        st.caption("Peça a ela um código de convite (ela gera em Rede › Conta compartilhada) e digite aqui.")
    form_codigo("rede")
