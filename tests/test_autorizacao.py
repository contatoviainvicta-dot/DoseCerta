"""Testes de autorização (Fase 3 das permissões): cenários A a F e tentativas de violação.

Cada recusa é conferida no BANCO, chamando a função direto (sem tela e sem serviço), além do serviço.
Ver a matriz em docs/PERMISSOES.md.
"""
from __future__ import annotations

import pytest

from core.tempo import hoje
from services import organizacoes as org
from services import plataforma
from services.autenticacao import ErroConta
from services.autorizador import GERENCIAR_MEDICAMENTOS, PADRAO, TETO, AcessoNegado
from services.compartilhar import _hash
from services.contexto import montar
from tests.test_organizacoes import _clinica, _membro, _paciente, _uma_dose

ZERO = "00000000-0000-0000-0000-000000000000"
SO_ADMIN = "administrador"
SO_PLATAFORMA = "administração da plataforma"
NEGADO_CRIAR = "autorização para criar instituições"


@pytest.fixture
def b(amb):
    if amb.tipo != "supabase":
        pytest.skip("instituições só existem no banco real")
    return amb


def _direto(b, funcao, **params):
    """Chama a função do banco sem passar pelo serviço."""
    from data.supabase_repo import ErroBanco
    try:
        return b.repo().rpc_org(funcao, params)
    except ErroBanco as erro:
        raise ErroConta(str(erro)) from erro


def _cenario(b):
    """Duas instituições (A e B), cada uma com administrador, membros, equipe e um paciente autorizado."""
    adm_a, a = _clinica(b, "Clínica A")
    adm_b, bb = _clinica(b, "Clínica B")
    eq_a = org.criar_equipe(b.repo(), adm_a, a, "Manhã A")
    eq_b = org.criar_equipe(b.repo(), adm_b, bb, "Manhã B")
    cuid_a = _membro(b, adm_a, a, "cuida")
    pro_a = _membro(b, adm_a, a, "proa", "profissional_saude")
    cuid_b = _membro(b, adm_b, bb, "cuidb")
    pac_a, pac_b = _paciente(b, adm_a, a, "paca"), _paciente(b, adm_b, bb, "pacb")
    org.equipe_membro(b.repo(), adm_a, eq_a, cuid_a, True)
    org.atribuir(b.repo(), adm_a, a, pac_a, membro_id=cuid_a)
    org.atribuir(b.repo(), adm_a, a, pac_a, membro_id=pro_a)
    org.atribuir(b.repo(), adm_b, bb, pac_b, membro_id=cuid_b)
    return dict(adm_a=adm_a, a=a, adm_b=adm_b, b=bb, eq_a=eq_a, eq_b=eq_b, cuid_a=cuid_a, pro_a=pro_a,
                cuid_b=cuid_b, pac_a=pac_a, pac_b=pac_b)


def _atribuicoes(dados: dict) -> list[dict]:
    return [t for p in dados["pacientes"] for t in (p.get("atribuicoes") or [])]


def _funcoes_admin(c: dict, org_id: str, equipe: str, quem: str = "") -> list[tuple[str, dict]]:
    """Todas as funções de administração de instituição, apontadas para org_id.
    Remover membro aponta para OUTRA pessoa (remover a si mesmo é "sair", permitido a quem é membro)."""
    alvo = c["cuid_b"] if org_id == c["b"] else next(m for m in (c["cuid_a"], c["pro_a"]) if m != quem)
    return [
        ("org_painel", {"p_org": org_id}),
        ("org_convidar", {"p_org": org_id, "p_papel": "admin_institucional", "p_hash": _hash("ZZZZ9999"),
                          "p_expira": "2999-01-01T00:00:00Z"}),
        ("org_criar_equipe", {"p_org": org_id, "p_nome": "Invasora"}),
        ("org_equipe_membro", {"p_equipe": equipe, "p_membro": c["cuid_a"], "p_adicionar": True}),
        ("org_atribuir", {"p_org": org_id, "p_paciente": c["pac_a"], "p_equipe": None, "p_membro": c["cuid_a"]}),
        ("org_remover_membro", {"p_org": org_id, "p_membro": alvo}),
        ("org_atividade", {"p_org": org_id, "p_dias": 30}),
        ("org_historico_atribuicoes", {"p_org": org_id, "p_limite": 10}),
    ]


def _recusa_tudo_de_admin(b, quem: str, c: dict, org_id: str, equipe: str) -> None:
    for funcao, params in _funcoes_admin(c, org_id, equipe, quem):
        with pytest.raises(ErroConta, match=SO_ADMIN):
            _direto(b, funcao, p_ator=quem, **params)


def _recusa_plataforma(b, quem: str, org_id: str = ZERO) -> None:
    assert plataforma.eh_admin(b.repo(), quem) is False
    for funcao, params in [("plataforma_conceder", {"p_email": "alguem@exemplo.invalid"}),
                           ("plataforma_revogar", {"p_usuario": quem}),
                           ("plataforma_autorizados", {}), ("plataforma_instituicoes", {}),
                           ("plataforma_ativar_instituicao", {"p_org": org_id, "p_ativa": False}),
                           ("plataforma_revisar_instituicao", {"p_org": org_id})]:
        with pytest.raises(ErroConta, match=SO_PLATAFORMA):
            _direto(b, funcao, p_ator=quem, **params)


def _nao_cria(b, quem: str) -> None:
    assert plataforma.pode_criar_instituicao(b.repo(), quem) is False
    with pytest.raises(ErroConta, match=NEGADO_CRIAR):
        org.criar(b.repo(), quem, "Clínica Falsa", "clinica")
    with pytest.raises(ErroConta, match=NEGADO_CRIAR):
        _direto(b, "org_criar", p_ator=quem, p_nome="Clínica Falsa", p_tipo="clinica")


# =====================================================================================
# Cenário A — Paciente
# =====================================================================================
def test_A_paciente_usa_a_propria_area_e_cadastra_remedio(amb):
    pac = amb.conta("pac", com_exemplo=True)
    repo = amb.repo(pac)
    antes = len(repo.listar_medicamentos())
    repo.criar_medicamento({"nome": "Vitamina C", "dose": "500 mg", "unidade": "comprimido", "qtd_por_dose": 1,
                            "horarios": ["09:00"], "estoque": 10, "caixa": 10, "desde": hoje()})
    assert len(repo.listar_medicamentos()) == antes + 1
    med_id, horario = _uma_dose(repo)
    repo.marcar_dose(med_id, hoje(), horario)


def test_A_paciente_nao_cria_nao_ve_e_nao_administra_instituicao(b):
    c = _cenario(b)
    pac = b.conta("pacsolo", com_exemplo=True)
    _nao_cria(b, pac)
    assert org.minhas(b.repo(), pac) == []
    _recusa_tudo_de_admin(b, pac, c, c["a"], c["eq_a"])
    _recusa_plataforma(b, pac, c["a"])
    # paciente atendido pela instituição A vê só "Que atendem você", sem poder administrar
    assert org.minhas(b.repo(), c["pac_a"]) == []
    assert [o["nome"] for o in org.do_paciente(b.repo(), c["pac_a"])] == ["Clínica A"]
    _recusa_tudo_de_admin(b, c["pac_a"], c, c["a"], c["eq_a"])


# =====================================================================================
# Cenário B — Familiar
# =====================================================================================
def test_B_familiar_acompanha_conforme_permissoes(amb):
    pac, fam = amb.conta("pac", com_exemplo=True), amb.conta("fam")
    amb.vincular(pac, fam)
    ctx = montar(amb.repo(), fam, pac)
    assert ctx is not None and ctx.papel == "familiar" and set(ctx.permissoes) <= set(PADRAO["familiar"])
    repo = amb.protegido(fam, pac)
    assert repo.listar_medicamentos()
    amb.definir_papel(pac, fam, "familiar", [p for p in PADRAO["familiar"] if p != GERENCIAR_MEDICAMENTOS])
    repo = amb.protegido(fam, pac)
    with pytest.raises(AcessoNegado):
        repo.criar_medicamento({"nome": "Sem permissão", "dosagem": "1", "horarios": ["08:00"]})
    estranho = amb.conta("estranho", com_exemplo=True)
    assert montar(amb.repo(), fam, estranho) is None           # sem vínculo, nada


def test_B_familiar_nao_cria_nao_ve_e_nao_administra_instituicao(b):
    c = _cenario(b)
    fam = b.conta("fam")
    b.vincular(c["pac_a"], fam)                              # é familiar de um paciente da instituição A
    _nao_cria(b, fam)
    assert org.minhas(b.repo(), fam) == []
    _recusa_tudo_de_admin(b, fam, c, c["a"], c["eq_a"])
    _recusa_plataforma(b, fam, c["a"])
    assert not b.repo().pacientes_institucionais(fam)
    assert not b.repo().acesso_institucional(c["pac_a"], fam)


# =====================================================================================
# Cenário C — Cuidador individual
# =====================================================================================
def test_C_cuidador_individual_acompanha_sem_alterar_receita(amb):
    pac, cui = amb.conta("pac", com_exemplo=True), amb.conta("cui")
    amb.vincular(pac, cui)
    amb.definir_papel(pac, cui, "cuidador")
    ctx = montar(amb.repo(), cui, pac)
    assert ctx.papel == "cuidador" and set(ctx.permissoes) <= set(TETO["cuidador"])
    repo = amb.protegido(cui, pac)
    med_id, horario = _uma_dose(repo)
    repo.marcar_dose(med_id, hoje(), horario)               # recurso permitido
    with pytest.raises(AcessoNegado):
        repo.criar_medicamento({"nome": "X", "dosagem": "1", "horarios": ["08:00"]})


def test_C_cuidador_individual_nao_vira_administrador_nem_ve_instituicao(b):
    c = _cenario(b)
    cui = b.conta("cuisolo")
    b.vincular(c["pac_a"], cui)
    b.definir_papel(c["pac_a"], cui, "cuidador")
    _nao_cria(b, cui)
    _recusa_tudo_de_admin(b, cui, c, c["a"], c["eq_a"])
    _recusa_plataforma(b, cui, c["a"])
    assert org.minhas(b.repo(), cui) == []
    assert not b.repo().acesso_institucional(c["pac_a"], cui)
    with pytest.raises(ErroConta, match="Código"):            # código inventado não faz ninguém entrar
        org.aceitar(b.repo(), cui, "ABCD-2345")


# =====================================================================================
# Cenário D — Profissional da instituição
# =====================================================================================
def test_D_profissional_acessa_so_o_que_foi_atribuido_e_autorizado(b):
    c = _cenario(b)
    assert [(o["nome"], o["papel"]) for o in org.minhas(b.repo(), c["pro_a"])] == [("Clínica A", "profissional_saude")]
    ctx = montar(b.repo(), c["pro_a"], c["pac_a"])
    assert ctx is not None and set(ctx.permissoes) <= set(PADRAO["profissional_saude"])
    repo = b.protegido(c["pro_a"], c["pac_a"], ctx=ctx)
    assert repo.listar_medicamentos()
    med_id, horario = _uma_dose(b.repo(c["pac_a"]))
    with pytest.raises(AcessoNegado):                         # profissional de saúde não registra dose
        repo.marcar_dose(med_id, hoje(), horario)
    with pytest.raises(AcessoNegado):
        repo.criar_medicamento({"nome": "X", "dosagem": "1", "horarios": ["08:00"]})
    # paciente da mesma instituição, mas não atribuído: nada
    outro = _paciente(b, c["adm_a"], c["a"], "naoatribuido")
    assert montar(b.repo(), c["pro_a"], outro) is None


def test_D_profissional_nao_administra_nem_acessa_outra_instituicao(b):
    c = _cenario(b)
    for quem in (c["pro_a"], c["cuid_a"]):
        _nao_cria(b, quem)
        _recusa_tudo_de_admin(b, quem, c, c["a"], c["eq_a"])     # a própria
        _recusa_tudo_de_admin(b, quem, c, c["b"], c["eq_b"])     # a outra
        _recusa_plataforma(b, quem, c["a"])
        assert montar(b.repo(), quem, c["pac_b"]) is None
    # não se promove: não gera convite de administrador para si e não entra de novo com outro papel
    with pytest.raises(ErroConta, match=SO_ADMIN):
        org.gerar_convite(b.repo(), c["cuid_a"], c["a"], "admin_institucional")
    codigo = org.gerar_convite(b.repo(), c["adm_a"], c["a"], "admin_institucional")
    with pytest.raises(ErroConta, match="já faz parte"):
        org.aceitar(b.repo(), c["cuid_a"], codigo)
    assert org.minhas(b.repo(), c["cuid_a"])[0]["papel"] == "cuidador"


# =====================================================================================
# Cenário E — Administrador da instituição
# =====================================================================================
def test_E_administrador_administra_a_propria(b):
    c = _cenario(b)
    dados = org.painel(b.repo(), c["adm_a"], c["a"])
    assert dados["organizacao"]["nome"] == "Clínica A"
    novo = _membro(b, c["adm_a"], c["a"], "novo")
    org.equipe_membro(b.repo(), c["adm_a"], c["eq_a"], novo, True)
    org.atribuir(b.repo(), c["adm_a"], c["a"], c["pac_a"], equipe_id=c["eq_a"])
    org.remover_membro(b.repo(), c["adm_a"], c["a"], novo)
    assert org.historico_atribuicoes(b.repo(), c["adm_a"], c["a"]) is not None
    assert montar(b.repo(), c["adm_a"], c["pac_a"]) is None       # administrador não vê dados de saúde


def test_E_administrador_nao_mexe_em_outra_instituicao(b):
    c = _cenario(b)
    _recusa_tudo_de_admin(b, c["adm_a"], c, c["b"], c["eq_b"])
    # trocando ids: alvo da instituição B usado dentro da A, e vice-versa
    with pytest.raises(ErroConta, match="não está vinculado"):
        org.atribuir(b.repo(), c["adm_a"], c["a"], c["pac_b"], membro_id=c["cuid_a"])
    with pytest.raises(ErroConta, match="não é membro|Membro"):
        org.atribuir(b.repo(), c["adm_a"], c["a"], c["pac_a"], membro_id=c["cuid_b"])
    with pytest.raises(ErroConta, match="Equipe"):
        org.atribuir(b.repo(), c["adm_a"], c["a"], c["pac_a"], equipe_id=c["eq_b"])
    with pytest.raises(ErroConta, match="não é membro"):
        org.equipe_membro(b.repo(), c["adm_a"], c["eq_a"], c["cuid_b"], True)
    codigo_b = org.gerar_convite(b.repo(), c["adm_b"], c["b"], "cuidador")
    with pytest.raises(ErroConta, match=SO_ADMIN):
        org.cancelar_convite(b.repo(), c["adm_a"], _hash(codigo_b))
    atrib_b = _atribuicoes(org.painel(b.repo(), c["adm_b"], c["b"]))[0]["id"]
    with pytest.raises(ErroConta, match=SO_ADMIN):
        org.remover_atribuicao(b.repo(), c["adm_a"], atrib_b)
    with pytest.raises(ErroConta, match=SO_ADMIN):
        org.remover_membro(b.repo(), c["adm_a"], c["b"], c["cuid_b"])
    assert _atribuicoes(org.painel(b.repo(), c["adm_b"], c["b"]))        # B continua intacta
    assert org.minhas(b.repo(), c["cuid_b"])                              # e o membro dela também


def test_E_administrador_nao_assume_a_plataforma(b):
    c = _cenario(b)
    _recusa_plataforma(b, c["adm_a"], c["b"])
    adm2 = _membro(b, c["adm_a"], c["a"], "adm2", "admin_institucional")   # virou administrador por convite
    _recusa_plataforma(b, adm2, c["b"])
    _nao_cria(b, adm2)                  # administrar uma não dá direito de criar outra


# =====================================================================================
# Cenário F — Administrador da plataforma
# =====================================================================================
def test_F_plataforma_faz_as_operacoes_globais_e_nada_alem(b):
    c = _cenario(b)
    plat = b.conta("plat")
    b.admin_plataforma(plat)
    assert plataforma.eh_admin(b.repo(), plat)
    assert {str(o["id"]) for o in plataforma.instituicoes(b.repo(), plat)} >= {str(c["a"]), str(c["b"])}
    plataforma.ativar(b.repo(), plat, c["b"], False)
    plataforma.ativar(b.repo(), plat, c["b"], True)
    nova = org.criar(b.repo(), plat, "Da Plataforma", "outro")
    assert nova
    with pytest.raises(ErroConta, match=SO_ADMIN):        # não entra no painel das outras
        org.painel(b.repo(), plat, c["a"])
    assert montar(b.repo(), plat, c["pac_a"]) is None       # não vê pacientes


def test_F_plataforma_nao_vem_do_cadastro_nem_de_campo_editavel(b):
    from services import onboarding as onb
    eu = b.conta("eu")
    onb.iniciar(b.repo(), eu)
    estado = onb.carregar(b.repo(), eu, False, False)
    onb.escolher_perfil(b.repo(), eu, estado, "profissional")    # escolheu "Profissional" no cadastro
    b.repo(eu).salvar_perfil(nome="Administrador da Plataforma")  # nome não é cargo
    assert plataforma.eh_admin(b.repo(), eu) is False
    assert plataforma.pode_criar_instituicao(b.repo(), eu) is False
    with pytest.raises(Exception):                                 # o servidor do app não grava na tabela
        b.cliente.table("administradores_plataforma").insert({"usuario_id": eu}).execute()
    with pytest.raises(Exception):
        b.cliente.table("administradores_plataforma").update({"usuario_id": eu}).neq("usuario_id", ZERO).execute()


# =====================================================================================
# Tentativas de violação
# =====================================================================================
TABELAS = ["organizacoes", "organizacao_membros", "equipes", "equipe_membros", "autorizacoes_institucionais",
           "atribuicoes_paciente", "convites_organizacao", "administradores_plataforma", "permissoes_plataforma",
           "instituicoes_revisadas", "usuarios", "perfis", "medicamentos", "permissoes_paciente",
           "auditoria_acessos", "sessoes"]


@pytest.mark.parametrize("papel", ["anon", "authenticated"])
def test_violacao_chaves_publicas_nao_leem_nem_gravam_tabelas(b, papel):
    for t in TABELAS:
        assert "permission denied" in b.sql_como(papel, f"select 1 from public.{t} limit 1"), t
    assert "permission denied" in b.sql_como(
        papel, "insert into public.administradores_plataforma (usuario_id) select id from public.usuarios limit 1")
    assert "permission denied" in b.sql_como(
        papel, "update public.organizacao_membros set papel = 'admin_institucional'")


@pytest.mark.parametrize("papel", ["anon", "authenticated"])
def test_violacao_chaves_publicas_nao_executam_funcoes(b, papel):
    chamadas = [f"public.org_criar('{ZERO}', 'X', 'clinica')", f"public.org_painel('{ZERO}', '{ZERO}')",
                f"public.pode_criar_instituicao('{ZERO}')", f"public.plataforma_eh_admin('{ZERO}')",
                f"public.plataforma_conceder('{ZERO}', 'x@x')", f"public.plataforma_instituicoes('{ZERO}')",
                f"public.acesso_institucional('{ZERO}', '{ZERO}')", f"public.org_minhas('{ZERO}')"]
    for chamada in chamadas:
        assert "permission denied" in b.sql_como(papel, f"select {chamada}"), chamada


def test_violacao_nenhuma_funcao_do_banco_aberta_ao_publico(b):
    """Nenhuma função do esquema public (do app) pode ser executada pelas chaves públicas."""
    erro = b.sql_como("service_role", "select 1")
    assert erro == ""
    import subprocess
    from tests.conftest import PG
    r = subprocess.run(["psql", PG, "-qtAc", """
        select p.proname from pg_proc p
         where p.pronamespace = 'public'::regnamespace and p.prokind = 'f'
           and not exists (select 1 from pg_depend d where d.objid = p.oid and d.deptype = 'e')  -- de extensão
           and (has_function_privilege('anon', p.oid, 'execute')
                or has_function_privilege('authenticated', p.oid, 'execute'))"""],
                       capture_output=True, text=True, check=True)
    abertas = [x for x in r.stdout.split() if x]
    assert abertas == [], abertas


def test_violacao_ninguem_muda_o_proprio_papel(b):
    c = _cenario(b)
    import subprocess
    from tests.conftest import PG
    if not PG:
        pytest.skip("precisa de DOSECERTA_TESTE_PG")
    # não existe função do app que altere o papel de um membro
    r = subprocess.run(["psql", PG, "-qtAc", """
        select p.proname from pg_proc p
         where p.pronamespace = 'public'::regnamespace and p.prokind = 'f'
           and p.prosrc ~* 'update\\s+organizacao_membros\\s+set[^;]*papel'"""],
                       capture_output=True, text=True, check=True)
    assert r.stdout.strip() == ""
    # convite para a própria instituição com outro papel não troca o papel de quem já é membro
    with pytest.raises(ErroConta, match="já faz parte"):
        org.aceitar(b.repo(), c["pro_a"], org.gerar_convite(b.repo(), c["adm_a"], c["a"], "supervisor"))
    assert org.minhas(b.repo(), c["pro_a"])[0]["papel"] == "profissional_saude"


def test_violacao_id_de_outro_usuario_nao_abre_paciente(amb):
    """A tela não escolhe de quem é o acesso: montar() confere o vínculo no banco para o par (ator, paciente)."""
    pac, fam, intruso = amb.conta("pac", com_exemplo=True), amb.conta("fam"), amb.conta("intruso")
    amb.vincular(pac, fam)
    assert montar(amb.repo(), intruso, pac) is None
    with pytest.raises(AssertionError, match="sem vínculo"):
        amb.protegido(intruso, pac)
    assert montar(amb.repo(), None, pac) is None and montar(amb.repo(), fam, None) is None


def test_violacao_ids_inventados_sao_recusados(b):
    c = _cenario(b)
    with pytest.raises(ErroConta):
        _direto(b, "org_painel", p_ator=ZERO, p_org=c["a"])
    with pytest.raises(ErroConta):
        _direto(b, "org_painel", p_ator=c["adm_a"], p_org=ZERO)
    antes = _atribuicoes(org.painel(b.repo(), c["adm_a"], c["a"]))
    _direto(b, "org_remover_atribuicao", p_ator=c["adm_a"], p_atribuicao=ZERO)   # id inexistente: não faz nada
    assert _atribuicoes(org.painel(b.repo(), c["adm_a"], c["a"])) == antes
    with pytest.raises(ErroConta):
        _direto(b, "org_equipe_membro", p_ator=c["adm_a"], p_equipe=ZERO, p_membro=c["cuid_a"], p_adicionar=True)
    with pytest.raises(ErroConta, match="Instituição não encontrada|administração"):
        _direto(b, "plataforma_ativar_instituicao", p_ator=ZERO, p_org=ZERO, p_ativa=False)


def test_violacao_app_so_chama_funcoes_de_instituicao_e_plataforma(b):
    """O repositório recusa nomes de função fora da lista (ex.: tentar chamar algo do banco pela porta do rpc_org)."""
    for nome in ("adotar_dados_antigos", "login_ok", "permissoes_padrao", "pg_sleep"):
        with pytest.raises(ValueError):
            b.repo().rpc_org(nome, {})


def test_violacao_sair_de_instituicao_alheia_nao_suja_a_auditoria(b):
    c = _cenario(b)
    antes = len(b.cliente.table("auditoria_acessos").select("id").eq("organizacao_id", c["b"]).execute().data)
    with pytest.raises(ErroConta):
        _direto(b, "org_remover_membro", p_ator=c["adm_a"], p_org=c["b"], p_membro=c["adm_a"])
    with pytest.raises(ErroConta, match="não é membro"):    # administrador "removendo" quem não é de lá
        org.remover_membro(b.repo(), c["adm_b"], c["b"], c["cuid_a"])
    depois = len(b.cliente.table("auditoria_acessos").select("id").eq("organizacao_id", c["b"]).execute().data)
    assert depois == antes
    assert org.minhas(b.repo(), c["cuid_a"])                 # e ninguém de verdade foi tirado de lugar nenhum


def test_sair_da_propria_instituicao_continua_funcionando(b):
    c = _cenario(b)
    org.remover_membro(b.repo(), c["cuid_a"], c["a"], c["cuid_a"])
    assert org.minhas(b.repo(), c["cuid_a"]) == []
    assert montar(b.repo(), c["cuid_a"], c["pac_a"]) is None
    with pytest.raises(ErroConta, match="pelo menos um administrador"):
        org.remover_membro(b.repo(), c["adm_a"], c["a"], c["adm_a"])
