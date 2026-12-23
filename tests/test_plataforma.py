"""Administração da plataforma e autorização para criar instituições (database/32_plataforma.sql).

As recusas são conferidas no SERVIÇO e também no BANCO (chamando a função direto, sem passar pela tela
nem pelo serviço), como faria alguém tentando contornar o app.
"""
from __future__ import annotations

import pytest

from services import organizacoes as org
from services import plataforma
from services.autenticacao import ErroConta
from tests.test_organizacoes import _clinica, _membro, _paciente

NEGADO_CRIAR = "autorização para criar instituições"
SO_PLATAFORMA = "administração da plataforma"


@pytest.fixture
def b(amb):
    if amb.tipo != "supabase":
        pytest.skip("instituições só existem no banco real")
    return amb


def _direto(b, funcao, **params):
    """Chama a função do banco sem passar pelo serviço (como um cliente tentando contornar a tela)."""
    from data.supabase_repo import ErroBanco
    try:
        return b.repo().rpc_org(funcao, params)
    except ErroBanco as erro:
        raise ErroConta(str(erro)) from erro


# ---------- ninguém cria instituição sem autorização ----------
def test_paciente_familiar_e_cuidador_nao_criam_instituicao(b):
    paciente = b.conta("paciente", com_exemplo=True)
    familiar, cuidador = b.conta("familiar"), b.conta("cuidador")
    b.vincular(paciente, familiar)
    b.vincular(paciente, cuidador)
    b.definir_papel(paciente, cuidador, "cuidador")
    for quem in (paciente, familiar, cuidador):
        assert plataforma.pode_criar_instituicao(b.repo(), quem) is False
        with pytest.raises(ErroConta, match=NEGADO_CRIAR):                    # serviço
            org.criar(b.repo(), quem, "Clínica Falsa", "clinica")
        with pytest.raises(ErroConta, match=NEGADO_CRIAR):                    # banco, direto
            _direto(b, "org_criar", p_ator=quem, p_nome="Clínica Falsa", p_tipo="clinica")
        assert org.minhas(b.repo(), quem) == []


def test_profissional_e_admin_de_instituicao_nao_criam_outra_sem_autorizacao(b):
    adm, o = _clinica(b)
    pro = _membro(b, adm, o, "pro", "profissional_saude")
    adm2 = _membro(b, adm, o, "adm2", "admin_institucional")    # virou administrador por convite
    for quem in (pro, adm2):
        with pytest.raises(ErroConta, match=NEGADO_CRIAR):
            _direto(b, "org_criar", p_ator=quem, p_nome="Outra", p_tipo="clinica")


def test_autorizado_cria_e_vira_administrador_so_da_sua(b):
    dono = b.conta("dono")
    b.autorizar_criar(dono)
    assert plataforma.pode_criar_instituicao(b.repo(), dono) is True
    o = org.criar(b.repo(), dono, "Clínica Sol", "clinica")
    assert [(x["nome"], x["papel"]) for x in org.minhas(b.repo(), dono)] == [("Clínica Sol", "admin_institucional")]
    _outro, alheia = _clinica(b, "Clínica Alheia")
    with pytest.raises(ErroConta, match="administrador"):
        org.painel(b.repo(), dono, alheia)
    assert org.painel(b.repo(), dono, o)["organizacao"]["nome"] == "Clínica Sol"


def test_id_vazio_ou_inventado_nao_cria(b):
    with pytest.raises(ErroConta):
        org.criar(b.repo(), "", "Clínica", "clinica")
    with pytest.raises(ErroConta, match=NEGADO_CRIAR):
        _direto(b, "org_criar", p_ator="00000000-0000-0000-0000-000000000000", p_nome="Clínica", p_tipo="clinica")


# ---------- funções da plataforma: só o administrador da plataforma ----------
@pytest.mark.parametrize("funcao,params", [
    ("plataforma_conceder", {"p_email": "x@exemplo.invalid"}),
    ("plataforma_revogar", {"p_usuario": "00000000-0000-0000-0000-000000000000"}),
    ("plataforma_autorizados", {}),
    ("plataforma_instituicoes", {}),
    ("plataforma_ativar_instituicao", {"p_org": "00000000-0000-0000-0000-000000000000", "p_ativa": False}),
    ("plataforma_revisar_instituicao", {"p_org": "00000000-0000-0000-0000-000000000000"}),
])
def test_quem_nao_e_da_plataforma_e_recusado_no_banco(b, funcao, params):
    adm, _o = _clinica(b)                     # nem administrador de instituição passa
    for quem in (b.conta("qualquer"), adm):
        with pytest.raises(ErroConta, match=SO_PLATAFORMA):
            _direto(b, funcao, p_ator=quem, **params)


def test_ninguem_se_autoriza_nem_vira_admin_da_plataforma_pelo_app(b):
    eu = b.conta("eu")
    assert plataforma.eh_admin(b.repo(), eu) is False
    with pytest.raises(Exception):            # o servidor do app nem consegue gravar nessa tabela
        b.cliente.table("administradores_plataforma").insert({"usuario_id": eu}).execute()
    assert plataforma.eh_admin(b.repo(), eu) is False


def test_admin_da_plataforma_autoriza_retira_e_nao_ve_pacientes(b):
    plat = b.conta("plat")
    b.admin_plataforma(plat)
    assert plataforma.eh_admin(b.repo(), plat) and plataforma.pode_criar_instituicao(b.repo(), plat)
    with pytest.raises(ErroConta, match="si mesmo"):
        plataforma.conceder(b.repo(), plat, _email(b, plat))
    pessoa = b.conta("pessoa")
    plataforma.conceder(b.repo(), plat, _email(b, pessoa))
    plataforma.conceder(b.repo(), plat, _email(b, pessoa))          # repetir não duplica
    assert [x["usuario_id"] for x in plataforma.autorizados(b.repo(), plat)].count(pessoa) == 1
    o = org.criar(b.repo(), pessoa, "Casa Nova", "casa_repouso")
    plataforma.revogar(b.repo(), plat, pessoa)
    with pytest.raises(ErroConta, match=NEGADO_CRIAR):
        org.criar(b.repo(), pessoa, "Mais Uma", "clinica")
    assert org.painel(b.repo(), pessoa, o)["organizacao"]["nome"] == "Casa Nova"   # a que já tem continua
    # a plataforma não entra no painel e não vê ninguém clinicamente
    with pytest.raises(ErroConta, match="administrador"):
        org.painel(b.repo(), plat, o)
    from services.contexto import montar
    paciente = _paciente(b, pessoa, o, "maria")
    assert montar(b.repo(), plat, paciente) is None
    linha = next(x for x in plataforma.instituicoes(b.repo(), plat) if str(x["id"]) == str(o))
    assert set(linha) == {"id", "nome", "tipo", "ativa", "criado_em", "criado_por", "sem_autorizacao", "revisada",
                          "membros", "administradores", "pacientes"}
    assert linha["pacientes"] == 1 and linha["sem_autorizacao"] is False


def test_desativar_corta_acesso_na_hora_e_reativar_devolve(b):
    plat = b.conta("plat")
    b.admin_plataforma(plat)
    adm, o = _clinica(b)
    cuid = _membro(b, adm, o, "cuid")
    pac = _paciente(b, adm, o, "ana")
    org.atribuir(b.repo(), adm, o, pac, membro_id=cuid)
    from services.contexto import montar
    assert montar(b.repo(), cuid, pac) is not None
    codigo = org.gerar_convite(b.repo(), adm, o, "cuidador")
    plataforma.ativar(b.repo(), plat, o, False)
    assert montar(b.repo(), cuid, pac) is None                       # perdeu o acesso
    assert org.minhas(b.repo(), adm) == []
    with pytest.raises(ErroConta, match="administrador"):
        org.painel(b.repo(), adm, o)
    with pytest.raises(ErroConta, match="Código"):
        org.aceitar(b.repo(), b.conta("novo"), codigo)
    plataforma.ativar(b.repo(), plat, o, True)
    assert montar(b.repo(), cuid, pac) is not None


def test_instituicao_antiga_aparece_para_conferir_e_some_ao_marcar(b):
    plat = b.conta("plat")
    b.admin_plataforma(plat)
    criador = b.conta("antigo")
    b.autorizar_criar(criador)
    o = org.criar(b.repo(), criador, "Antiga", "clinica")
    # simula instituição criada ANTES do arquivo 32 (sem autorização na época)
    b.cliente.table("permissoes_plataforma").update({"concedida_em": "2999-01-01T00:00:00Z"}) \
        .eq("usuario_id", criador).execute()
    linha = next(x for x in plataforma.instituicoes(b.repo(), plat) if str(x["id"]) == str(o))
    assert linha["sem_autorizacao"] is True and linha["revisada"] is False
    plataforma.revisar(b.repo(), plat, o)
    linha = next(x for x in plataforma.instituicoes(b.repo(), plat) if str(x["id"]) == str(o))
    assert linha["revisada"] is True
    assert org.painel(b.repo(), criador, o)["organizacao"]["nome"] == "Antiga"   # ninguém foi rebaixado


def test_auditoria_registra_acoes_da_plataforma_sem_dado_clinico(b):
    plat = b.conta("plat")
    b.admin_plataforma(plat)
    adm, o = _clinica(b)
    plataforma.ativar(b.repo(), plat, o, False)
    plataforma.ativar(b.repo(), plat, o, True)
    linhas = (b.cliente.table("auditoria_acessos").select("acao,detalhes").eq("ator_id", plat).execute().data)
    assert {"plataforma_instituicao_desativada", "plataforma_instituicao_reativada"} <= {x["acao"] for x in linhas}
    assert all(set(x["detalhes"]) <= {"usuario", "permissao"} for x in linhas)


def _email(b, uid: str) -> str:
    return b.cliente.table("usuarios").select("email").eq("id", uid).execute().data[0]["email"]


# ---------- modo demonstração e banco sem o arquivo 32 ----------
def test_na_duvida_ninguem_pode(amb):
    eu = amb.conta("eu")
    assert plataforma.eh_admin(amb.repo(), eu) is False
    assert plataforma.pode_criar_instituicao(amb.repo(), eu) is False
    assert plataforma.pode_criar_instituicao(amb.repo(), None) is False

    class Quebrado:
        def rpc_org(self, *_a):
            raise RuntimeError("sem banco")
    assert plataforma.pode_criar_instituicao(Quebrado(), eu) is False
    assert plataforma.eh_admin(Quebrado(), eu) is False
