"""Auditoria de segurança da Central (etapa 1): falhas negam acesso, perfil mínimo, identidade e teto por papel."""
from __future__ import annotations

import pytest

from data.fabrica import modo_autorizacao
from services import compartilhar
from services.autorizador import PADRAO, AcessoNegado, RepoProtegido
from services.contexto import INDISPONIVEL, VerificacaoIndisponivel, migracao_ausente, montar


class _Falha:
    """Base que falha numa operação (simula rede/banco) e repassa o resto."""

    def __init__(self, base, operacao: str, erro: Exception):
        self._b, self._op, self._erro = base, operacao, erro

    def __getattr__(self, nome):
        if nome == self._op:
            def falhar(*a, **k):
                raise self._erro
            return falhar
        return getattr(self._b, nome)


class _ErroBanco(Exception):
    def __init__(self, codigo):
        super().__init__({"code": codigo, "message": "x"})
        self.code = codigo


def _par(amb, permissoes=None):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("carla")
    amb.vincular(p, c)
    if permissoes is not None:
        compartilhar.definir_permissoes(amb.repo(), p, p, c, "cuidador", permissoes)
    return p, c


# ---------- 1.1 falha na consulta de permissões / banco indisponível ----------
def test_falha_na_consulta_de_permissoes_nega_em_vez_de_virar_familiar(amb):
    p, c = _par(amb, ["visualizar_consultas"])
    for erro in (ConnectionError("timeout"), TimeoutError(), _ErroBanco("57014"), RuntimeError("?")):
        with pytest.raises(VerificacaoIndisponivel):
            montar(_Falha(amb.repo(), "permissoes_vinculo", erro), c, p)


def test_migracao_ausente_usa_vinculo_antigo_e_so_ele(amb):
    p, c = _par(amb)
    estranho = amb.conta("estranho")
    base = _Falha(amb.repo(), "permissoes_vinculo", _ErroBanco("PGRST202"))
    assert montar(base, c, p).papel == "familiar"           # vínculo antigo conferido na tabela acessos
    assert montar(base, estranho, p) is None                # quem não tem vínculo continua sem nada
    lista_falha = _Falha(base, "listar_pacientes", ConnectionError())
    with pytest.raises(VerificacaoIndisponivel):
        montar(lista_falha, c, p)


def test_codigos_de_migracao_ausente():
    assert migracao_ausente(_ErroBanco("42P01")) and migracao_ausente(_ErroBanco("PGRST205"))
    assert not migracao_ausente(_ErroBanco("PGRST301")) and not migracao_ausente(ConnectionError())


def test_falha_no_acesso_institucional_nega(amb):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("carla")
    with pytest.raises(VerificacaoIndisponivel):
        montar(_Falha(amb.repo(), "acesso_institucional", ConnectionError()), c, p)
    assert montar(_Falha(amb.repo(), "acesso_institucional", _ErroBanco("PGRST202")), c, p) is None


def test_repositorio_protegido_nega_tudo_se_nao_der_para_conferir(amb):
    p, c = _par(amb)
    ctx = montar(amb.repo(), c, p)
    avisos = []
    repo = RepoProtegido(amb.repo(p), ctx, _Falha(amb.repo(), "permissoes_vinculo", ConnectionError()),
                         "observar", ao_negar=avisos.append)
    for operacao in (lambda: repo.listar_medicamentos(), lambda: repo.obter_perfil(),
                     lambda: repo.exigir("visualizar_relatorios", "pdf")):
        with pytest.raises(AcessoNegado, match="conferir seu acesso"):
            operacao()
    assert avisos and avisos[0] == INDISPONIVEL


def test_gravacao_nega_se_a_reconferencia_falhar(amb):
    p, c = _par(amb)
    ctx = montar(amb.repo(), c, p)
    base = _Falha(amb.repo(), "-", None)
    repo = RepoProtegido(amb.repo(p), ctx, base, "observar")
    med = next(m for m in repo.listar_medicamentos() if m.get("horarios"))
    base._op, base._erro = "permissoes_vinculo", ConnectionError()   # cai a conexão com a tela aberta
    from core.tempo import hoje
    with pytest.raises(AcessoNegado, match="conferir"):
        repo.marcar_dose(med["id"], hoje(), sorted(med["horarios"])[0])
    assert not amb.repo(p).doses_no_periodo(hoje(), hoje()) or all(
        str(d.get("registrado_por")) != c for d in amb.repo(p).doses_no_periodo(hoje(), hoje()))


def test_modo_na_duvida_bloqueia(amb):
    class Base:
        def __init__(self, valor=None, erro=None):
            self.valor, self.erro = valor, erro

        def obter_config(self, chave):
            if self.erro:
                raise self.erro
            return self.valor
    assert modo_autorizacao(Base(erro=ConnectionError())) == "bloquear"
    assert modo_autorizacao(Base("bloquear")) == "bloquear"
    assert modo_autorizacao(Base("qualquer coisa")) == "bloquear"
    assert modo_autorizacao(Base("observar")) == "observar"
    assert modo_autorizacao(Base(None)) == "observar"       # instalação antiga, sem a configuração


def test_banco_fora_do_ar_de_verdade_nega():
    """Cliente apontando para um endereço sem banco: a checagem nega (não libera e não quebra com outro erro)."""
    from data.supabase_repo import SupabaseRepo
    from tests.conftest import _ClienteLocal
    base = SupabaseRepo(_ClienteLocal("http://127.0.0.1:9"))
    with pytest.raises(VerificacaoIndisponivel):
        montar(base, "00000000-0000-0000-0000-000000000001", "00000000-0000-0000-0000-000000000002")
    assert modo_autorizacao(base) == "bloquear"


# ---------- regressão das regras já existentes ----------
def test_vinculo_revogado_e_permissao_retirada_continuam_valendo(amb):
    p, c = _par(amb)
    aberto = amb.protegido(c, p, "observar")
    compartilhar.definir_permissoes(amb.repo(), p, p, c, "cuidador",
                                    [x for x in PADRAO["cuidador"] if x != "visualizar_consultas"])
    with pytest.raises(AcessoNegado):
        amb.protegido(c, p, "observar").listar_consultas()
    amb.desvincular(p, c, p)
    assert montar(amb.repo(), c, p) is None
    with pytest.raises(AcessoNegado):
        aberto.criar_sintoma({"descricao": "x"})


# ---------- 1.2 perfil com informações restritas ----------
def _perfil_completo(amb, p):
    amb.repo(p).salvar_perfil(alergias=["Dipirona"], telegram_codigo="S1" + p[:8], cuidador_telegram_codigo="S2" + p[:8],
                              cuidador_nome="Rui", cuidador_telefone="61999990000", telegram_chat_id=123,
                              agua_meta=2000)


def test_perfil_minimo_para_quem_so_ve_consultas(amb):
    p, c = _par(amb, ["visualizar_consultas"])
    _perfil_completo(amb, p)
    perfil = amb.protegido(c, p, "bloquear").obter_perfil()
    for campo in ("alergias", "telegram_codigo", "cuidador_telegram_codigo", "cuidador_telefone", "cuidador_nome",
                  "telegram_chat_id", "agua_meta"):
        assert campo not in perfil, campo
    assert perfil["nome"] == "Ana"


def test_cuidador_ve_alergias_mas_nao_contatos_nem_codigos(amb):
    p, c = _par(amb, sorted(PADRAO["cuidador"]))
    _perfil_completo(amb, p)
    perfil = amb.protegido(c, p, "bloquear").obter_perfil()
    assert perfil["alergias"] == ["Dipirona"] and perfil["agua_meta"] == 2000
    assert not {"telegram_codigo", "cuidador_telegram_codigo", "cuidador_telefone", "telegram_chat_id"} & set(perfil)


def test_codigo_do_telegram_nunca_sai_nem_para_familiar(amb):
    p, c = _par(amb)                                         # familiar: quase tudo
    _perfil_completo(amb, p)
    perfil = amb.protegido(c, p, "observar").obter_perfil()
    assert "telegram_codigo" not in perfil and "cuidador_telegram_codigo" not in perfil
    assert perfil["alergias"] == ["Dipirona"]
    with pytest.raises(AcessoNegado):                        # nem grava, mesmo no modo observar
        amb.protegido(c, p, "observar").salvar_perfil(telegram_codigo="M" + p[:8])


def test_paciente_ve_o_proprio_perfil_inteiro(amb):
    p = amb.conta("ana", com_exemplo=True)
    _perfil_completo(amb, p)
    perfil = amb.protegido(p, p).obter_perfil()
    assert perfil["telegram_codigo"] == "S1" + p[:8] and perfil["cuidador_telefone"] == "61999990000"


def test_ler_perfil_de_quem_acompanha_nao_cria_linha(amb):
    if amb.tipo != "supabase":
        pytest.skip("só no banco real")
    p, c = amb.conta("ana"), amb.conta("carla")              # paciente sem perfil gravado
    amb.vincular(p, c)
    amb.protegido(c, p, "observar").obter_perfil()
    assert not amb.cliente.table("perfis").select("usuario_id").eq("usuario_id", p).execute().data


# ---------- 1.3 identidade do cuidador nunca confundida com a do paciente ----------
def test_registros_do_cuidador_ficam_em_nome_dele(amb):
    from datetime import timedelta
    from core.tempo import agora, hoje
    from services import sintomas
    p, c = _par(amb)
    repo = amb.protegido(c, p, "bloquear")
    meds = repo.listar_medicamentos()
    med = next(m for m in meds if m.get("horarios"))
    hs = sorted(med["horarios"])
    repo.marcar_dose(med["id"], hoje(), hs[0])
    repo.recusar_dose(med["id"], hoje() - timedelta(days=1), hs[0], "esqueceu")
    repo.criar_sinal("pressao", 120, 80)
    repo.criar_sintoma(sintomas.dados("Tontura", 3, agora(), "menos_1h", "", []))
    dono = amb.repo(p)
    desde = agora() - timedelta(days=2)
    linhas = (dono.doses_no_periodo(hoje(), hoje()) + dono.recusas_no_periodo(hoje() - timedelta(days=1), hoje())
              + dono.listar_sinais(desde) + dono.listar_sintomas(desde))
    deles = [l for l in linhas if l.get("registrado_via") == "app" and str(l.get("registrado_por")) == c]
    assert len(deles) >= 4                                  # dose, recusa, sinal e sintoma: todos com o id dela


def test_gravacao_sem_autor_e_recusada(amb):
    from core.tempo import hoje
    p = amb.conta("ana", com_exemplo=True)
    repo = amb.repo(p)
    med = next(m for m in repo.listar_medicamentos() if m.get("horarios"))
    repo.autor = None
    with pytest.raises(RuntimeError, match="sem autor"):
        repo.marcar_dose(med["id"], hoje(), sorted(med["horarios"])[0])
    with pytest.raises(RuntimeError, match="sem autor"):
        repo.criar_sinal("pressao", 120, 80)


def test_autor_e_paciente_nao_podem_ser_trocados_pela_tela(amb):
    p, c = _par(amb)
    repo = amb.protegido(c, p, "bloquear")
    for campo, valor in (("autor", p), ("uid", c), ("_repo", None), ("_ctx", None)):
        with pytest.raises(AttributeError):
            setattr(repo, campo, valor)
    assert repo.autor == c and repo.uid == p


def test_codigo_nao_contorna_o_repositorio_protegido():
    """Regra de código, conferida aqui: fora do autorizador ninguém usa as partes internas do RepoProtegido."""
    import re
    from pathlib import Path
    raiz = Path(__file__).resolve().parent.parent
    proibido = re.compile(r"\._repo\b|\._base\b|_RepoProtegido__|\.__dict__\[")
    for arq in list(raiz.glob("*.py")) + [a for d in ("views", "ui", "services", "data") for a in (raiz / d).glob("*.py")]:
        if arq.name == "autorizador.py":
            continue
        assert not proibido.search(arq.read_text()), arq.name


# ---------- 1.4 teto por papel: cuidador profissional não altera receita ----------
def test_cuidador_nao_recebe_permissao_de_receita(amb):
    p, c = _par(amb)
    with pytest.raises(Exception, match="não pode alterar remédios"):
        compartilhar.definir_permissoes(amb.repo(), p, p, c, "cuidador", ["gerenciar_medicamentos"])
    compartilhar.definir_permissoes(amb.repo(), p, p, c, "familiar", ["gerenciar_medicamentos"])   # familiar pode
    assert "gerenciar_medicamentos" in montar(amb.repo(), c, p).permissoes


def test_vinculo_antigo_fora_do_teto_e_limitado_pelo_app(amb):
    """Linha antiga (anterior à trava) com cuidador + receita: o app não deixa usar."""
    p, c = _par(amb)
    if amb.tipo == "memoria":
        amb.definir_papel(p, c, "cuidador", ["gerenciar_medicamentos", "visualizar_medicamentos"])
    else:
        with pytest.raises(Exception, match="permissoes_teto_papel"):   # o banco recusa gravar fora do teto
            amb.definir_papel(p, c, "cuidador", ["gerenciar_medicamentos", "visualizar_medicamentos"])
        pytest.skip("no banco a trava impede criar a linha; linhas antigas são cobertas na memória")
    ctx = montar(amb.repo(), c, p)
    assert ctx.permissoes == {"visualizar_medicamentos"}
    with pytest.raises(AcessoNegado):
        amb.protegido(c, p, "bloquear").criar_medicamento({"nome": "X"})


def test_teto_vale_para_todos_os_papeis_profissionais():
    from services.autorizador import TETO
    for papel in ("cuidador", "supervisor", "profissional_saude", "admin_institucional"):
        assert "gerenciar_medicamentos" not in TETO[papel] and "gerenciar_cuidadores" not in TETO[papel]
        assert PADRAO[papel] <= TETO[papel]
    assert PADRAO["familiar"] <= TETO["familiar"]


def test_lista_de_contas_com_banco_fora_nao_joga_para_a_propria_conta(monkeypatch):
    """Antes: a falha virava 'lista vazia' e a pessoa caía na própria conta. Agora: avisa e não troca."""
    import ui.sessao as sessao

    class Base:
        def listar_pacientes(self, uid):
            raise ConnectionError("fora do ar")
    monkeypatch.setattr(sessao, "obter_repositorio", lambda *a: Base())
    with pytest.raises(VerificacaoIndisponivel):
        sessao.escolher_conta({"id": "eu"})
