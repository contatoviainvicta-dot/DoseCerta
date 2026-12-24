"""DoseCerta — ponto de entrada.  Rode com:  streamlit run app.py"""
import streamlit as st

st.set_page_config(page_title="DoseCerta", page_icon=":material/medication:", layout="centered",
                   initial_sidebar_state="collapsed")

from core.modelos import Medicamento, Perfil  # noqa: E402
from data import obter_repositorio, obter_repositorio_paciente  # noqa: E402
from services.autorizador import AcessoNegado  # noqa: E402
from services.contexto import VerificacaoIndisponivel, montar  # noqa: E402
from services.estoque import precisam_reposicao  # noqa: E402
from ui.componentes import e, html, iniciais, marca, nav_conta, nav_marca, nav_selo  # noqa: E402
from ui.estilo import aplicar_estilo  # noqa: E402
from ui.sessao import escolher_conta, sincronizar, trocar_conta  # noqa: E402
from views.compartilhar import aceitar_codigo, cartao_convite  # noqa: E402
from ui.vigia import vigia  # noqa: E402
from views import calendario, central, estoque, hoje, login, organizacao, plataforma, rede, relatorios  # noqa: E402
from views import onboarding as onboarding_tela  # noqa: E402
from services import onboarding as onboarding_servico  # noqa: E402
from core.onboarding import ESTADO_CONCLUIDO  # noqa: E402

ABAS = {
    "hoje": ("Início", ":material/home:", hoje.render),
    "calendario": ("Agenda", ":material/calendar_month:", calendario.render),
    "estoque": ("Remédios", ":material/medication:", estoque.render),   # remédios e estoque
    "relatorios": ("Dados", ":material/monitoring:", relatorios.render),
    "rede": ("Rede", ":material/diversity_3:", rede.render),
}


def ir_para(aba: str) -> None:
    st.session_state["aba"] = aba
    st.query_params["aba"] = aba


def _seletor_conta(contas: list[dict], ativa: dict) -> None:
    """Quem acompanha outra pessoa escolhe de quem são os remédios na tela."""
    ids = [c["id"] for c in contas]
    nomes = {c["id"]: c["nome"] for c in contas}
    with st.container(key="seletor_conta", horizontal=True, vertical_alignment="center"):
        html(f'<span class="dc-av" aria-hidden="true">{e(iniciais(nomes.get(ativa["id"], "")))}</span>')
        st.selectbox("Você está acompanhando", ids, index=ids.index(ativa["id"]), format_func=nomes.get, key="sel_conta",
                     on_change=lambda: trocar_conta(st.session_state["sel_conta"]))
        st.button("Central", icon=":material/dashboard:", key="ir_central", help="Central de cuidados: todos que "
                  "você acompanha", type="primary" if st.session_state.get("aba") == "central" else "secondary",
                  on_click=ir_para, args=("central",))


def _navegacao(chaves: list[str], aba: str, ativa: dict, perfil: Perfil, repor: int) -> None:
    """Navegação principal. Um contêiner só: barra embaixo no celular, menu lateral no tablet e no computador
    (assets/css/layout.css). O logotipo e a conta em uso só aparecem na lateral."""
    with st.container(key="nav", horizontal=True):
        nav_marca()
        for chave in chaves:
            titulo, icone, _ = ABAS[chave]
            st.button(titulo, icon=icone, key=f"nav_{chave}", type="primary" if chave == aba else "secondary",
                      on_click=ir_para, args=(chave,))
        if repor:                                        # selo com quantos remédios precisam de reposição
            nav_selo("estoque", int(repor), f"{int(repor)} precisam de reposição")
        if ativa.get("propria"):
            nav_conta(perfil.nome or "Minha conta", "Sua conta")
        else:
            nav_conta(ativa.get("nome") or "Pessoa acompanhada", "Pessoa que você acompanha")


def _avisar_negado(mensagem: str) -> None:
    """Chamado pelo autorizador quando bloqueia algo (também dentro de botões)."""
    st.session_state["_aviso_erro"] = mensagem
    st.session_state["_negado"] = True


def _em_callback() -> bool:
    """True enquanto o Streamlit roda o on_click de um botão (antes de desenhar a página)."""
    from streamlit.runtime.scriptrunner import get_script_run_ctx

    ctx = get_script_run_ctx()
    return bool(ctx) and not ctx.has_script_started


def main() -> None:
    if convite := st.query_params.get("convite"):      # link de convite do WhatsApp (fica até entrar)
        st.session_state["_convite"] = convite
    usuario = sincronizar()
    if not usuario:
        login.render()
        st.stop()
    convite_pendente = None
    if convite := st.session_state.get("_convite"):
        if st.session_state.get("_entrou_agora") and onboarding_servico.em_andamento(obter_repositorio(), usuario["id"]):
            convite_pendente = convite                   # conta nova: confirma dentro da configuração inicial
        elif st.session_state.get("_entrou_agora"):      # acabou de entrar pelo link: aceita direto
            st.session_state.pop("_convite", None)
            st.query_params.pop("convite", None)
            if not aceitar_codigo(convite):
                st.session_state["_aviso_erro"] = st.session_state.pop("_erro_convite", "")
        else:                                            # já estava conectado neste aparelho: pergunta
            convite_pendente = convite

    # Contexto montado no servidor (conta logada + vínculo conferido no banco); a tela não escolhe o autor
    try:
        contas, ativa = escolher_conta(usuario)
        ctx = montar(obter_repositorio(), usuario["id"], ativa["id"])
    except VerificacaoIndisponivel as erro:               # não deu para conferir: não mostra nada da conta
        aplicar_estilo(Perfil())
        st.error(str(erro), icon=":material/wifi_off:")
        st.button("Tentar de novo", type="primary", icon=":material/refresh:", key="tentar_de_novo")
        st.stop()
    if ctx is None:                                       # vínculo revogado entre a lista e agora
        trocar_conta(usuario["id"])
        st.rerun()
    repo = obter_repositorio_paciente(ctx, ao_negar=_avisar_negado, em_callback=_em_callback)
    try:
        perfil = Perfil.de_dict(repo.obter_perfil())
    except Exception as erro:  # banco fora do ar ou tabelas não criadas
        aplicar_estilo(Perfil())
        st.error("Não consegui acessar o banco de dados. Confira os Secrets e se os arquivos da pasta "
                 "database/ (01 a 04) foram executados no Supabase.")
        st.caption(type(erro).__name__)
        st.stop()

    # Onboarding: sempre da conta LOGADA (nunca do paciente acompanhado). Sem o arquivo 31, vale a tela antiga.
    onb = ESTADO_CONCLUIDO if st.session_state.get("_onb_ok") == usuario["id"] else None  # já concluída: não consulta
    repo_proprio, perfil_proprio = repo, perfil
    try:
        if onb is None:
            if not ativa.get("propria"):
                repo_proprio = obter_repositorio_paciente(montar(obter_repositorio(), usuario["id"], usuario["id"]),
                                                          ao_negar=_avisar_negado, em_callback=_em_callback)
                perfil_proprio = Perfil.de_dict(repo_proprio.obter_perfil())
            onb = onboarding_servico.carregar(obter_repositorio(), usuario["id"], bool(perfil_proprio.iniciado_em),
                                              len(contas) > 1)
            if onb is not None and onb.concluido:
                st.session_state["_onb_ok"] = usuario["id"]
    except Exception as erro:                             # banco fora do ar: aviso simples, nunca conclui por engano
        aplicar_estilo(perfil)
        st.error(str(erro) if isinstance(erro, VerificacaoIndisponivel) else str(VerificacaoIndisponivel()),
                 icon=":material/wifi_off:")
        st.button("Tentar de novo", type="primary", icon=":material/refresh:", key="tentar_de_novo")
        st.stop()
    if onb is not None and not onb.concluido and not onb.adiado:
        aplicar_estilo(perfil_proprio)
        marca()
        if aviso := st.session_state.pop("_aviso", None):
            st.toast(aviso, icon=":material/check_circle:")
        onboarding_tela.render(onb, repo_proprio, perfil_proprio)
        st.stop()

    aplicar_estilo(perfil)
    marca()
    if "aba" not in st.session_state:
        st.session_state["aba"] = st.query_params.get("aba", "hoje")
    aba = st.session_state["aba"]
    if aba not in ABAS and not (aba == "central" and len(contas) > 1) and aba not in ("organizacao", "plataforma"):
        aba = "hoje"
    if aba in ("organizacao", "plataforma") and not ativa.get("propria"):
        aba = "hoje"
    sem_tratamento = onb is not None and ativa.get("propria") and not perfil.iniciado_em
    if not perfil.iniciado_em and aba not in ("central", "organizacao", "plataforma") and not (sem_tratamento and aba == "rede"):
        aba = "hoje"

    if st.session_state.pop("_negado", None):            # operação bloqueada: não mostra "salvo"
        st.session_state.pop("_aviso", None)
    if aviso := st.session_state.pop("_aviso", None):
        st.toast(aviso, icon=":material/check_circle:")
    if erro := st.session_state.pop("_aviso_erro", None):
        st.error(erro, icon=":material/error:")
    if info := st.session_state.pop("_aviso_info", None):    # ex.: dose já registrada por outra pessoa
        st.info(info, icon=":material/group:")
    if convite_pendente:
        cartao_convite(convite_pendente)
    if len(contas) > 1:
        _seletor_conta(contas, ativa)

    if onb is not None and not onb.concluido and aba == "hoje" and ativa.get("propria"):
        onboarding_tela.cartao_continuar(onb)            # tocou em "Continuar depois"
    try:
        if aba == "central":
            central.render(usuario, contas)
        elif aba == "organizacao":                       # painel do administrador (o banco confere)
            organizacao.render_painel()
        elif aba == "plataforma":                        # administração da plataforma (o banco confere)
            plataforma.render()
        elif sem_tratamento and aba == "hoje":
            onboarding_tela.inicio_sem_tratamento(onb, contas)   # familiar/profissional sem remédios próprios
        else:
            ABAS[aba][2](repo, perfil)
    except AcessoNegado as negado:                        # bloqueado durante a tela: avisa uma vez só
        st.session_state.pop("_aviso_erro", None)
        st.session_state.pop("_negado", None)
        st.error(str(negado), icon=":material/block:")

    if perfil.iniciado_em:
        try:
            n = len(precisam_reposicao([Medicamento.de_dict(m) for m in repo.listar_medicamentos()]))
        except AcessoNegado:
            n = 0
        _navegacao(list(ABAS), aba, ativa, perfil, n)
        vigia(repo)
    elif sem_tratamento:                                 # quem só acompanha: Início e Rede (instituições, convites)
        _navegacao(["hoje", "rede"], aba, ativa, perfil, 0)


main()
