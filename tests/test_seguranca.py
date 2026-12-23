"""Fase 5: limite de tentativas de login, histórico de acessos e checagens gerais de segurança."""
from __future__ import annotations

import re
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest

from core.tempo import agora, hoje
from services import auditoria, autenticacao as aut
from services import organizacoes as org
from services.autenticacao import ErroConta
from services.autorizador import PADRAO, AcessoNegado

RAIZ = Path(__file__).resolve().parent.parent


def _conta_com_senha(amb, nome="maria"):
    email = f"teste-{nome}-{agora().timestamp():.0f}{id(amb) % 1000}@exemplo.invalid"
    u = aut.cadastrar(amb.repo(), email, "senha-certa", "senha-certa")
    return str(u["id"]), email


# ---------- limite de tentativas de login ----------
def test_login_bloqueia_depois_de_5_senhas_erradas(amb):
    uid, email = _conta_com_senha(amb)
    for _ in range(4):
        with pytest.raises(ErroConta, match="incorretos"):
            aut.entrar(amb.repo(), email, "errada")
    with pytest.raises(ErroConta, match="Muitas tentativas"):
        aut.entrar(amb.repo(), email, "errada")
    with pytest.raises(ErroConta, match="Muitas tentativas"):   # nem a senha certa entra durante o bloqueio
        aut.entrar(amb.repo(), email, "senha-certa")
    reg = auditoria.da_conta(amb.repo(), uid, uid)
    assert any(r.texto.startswith("bloqueada por 15 min") and r.resultado == "negado" for r in reg)


def test_bloqueio_nao_revela_se_o_email_existe(amb):
    email = "ninguem-tem-este@exemplo.invalid"
    for _ in range(4):
        with pytest.raises(ErroConta, match="incorretos"):
            aut.entrar(amb.repo(), email, "x")
    with pytest.raises(ErroConta, match="Muitas tentativas"):
        aut.entrar(amb.repo(), email, "x")
    amb.repo().login_ok(aut._chave_login(email))


def test_acerto_zera_a_contagem_e_codigo_tira_o_bloqueio(amb):
    uid, email = _conta_com_senha(amb, "joao")
    for _ in range(4):
        with pytest.raises(ErroConta):
            aut.entrar(amb.repo(), email, "errada")
    assert aut.entrar(amb.repo(), email, "senha-certa")["id"] == uid
    for _ in range(4):                                           # contou do zero de novo
        with pytest.raises(ErroConta, match="incorretos"):
            aut.entrar(amb.repo(), email, "errada")
    with pytest.raises(ErroConta, match="Muitas"):
        aut.entrar(amb.repo(), email, "errada")
    amb.repo().salvar_codigo(uid, aut._hash_codigo("123456"), agora() + timedelta(minutes=10))
    aut.redefinir_com_codigo(amb.repo(), email, "123456", "outra-senha", "outra-senha")
    assert aut.entrar(amb.repo(), email, "outra-senha")["id"] == uid


def test_banco_nao_guarda_o_email_de_quem_errou(amb):
    if amb.tipo != "supabase":
        pytest.skip("só no banco real")
    _, email = _conta_com_senha(amb, "lia")
    with pytest.raises(ErroConta):
        aut.entrar(amb.repo(), email, "errada")
    linhas = amb.cliente.table("tentativas_login").select("*").eq("chave", aut._chave_login(email)).execute().data
    assert linhas and email not in str(linhas)


# ---------- histórico de acessos ----------
def test_historico_da_conta_so_para_o_proprio_paciente(amb):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("carla")
    amb.vincular(p, c)
    with pytest.raises(ErroConta):
        auditoria.da_conta(amb.repo(), c, p)
    reg = auditoria.da_conta(amb.repo(), p, p)
    assert any("acompanhar" in r.texto for r in reg) or amb.tipo == "memoria"


def test_historico_mostra_tentativa_negada_sem_dado_clinico(amb):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("carla")
    amb.vincular(p, c)
    amb.definir_papel(p, c, "cuidador")
    repo = amb.protegido(c, p, "bloquear")
    with pytest.raises(AcessoNegado):
        repo.criar_medicamento({"nome": "Losartana 50 mg"})
    reg = auditoria.da_conta(amb.repo(), p, p)
    negado = [r for r in reg if r.resultado == "negado"]
    assert negado and "sem permissão" in negado[0].texto and negado[0].quem.startswith("teste-carla")
    assert "losartana" not in str(reg).lower()


def test_historico_da_instituicao_so_para_o_administrador(amb):
    if amb.tipo != "supabase":
        pytest.skip("instituições só no banco real")
    adm = amb.conta("adm")
    o = org.criar(amb.repo(), adm, "Clínica Lua", "clinica")
    c = amb.conta("c")
    org.aceitar(amb.repo(), c, org.gerar_convite(amb.repo(), adm, o, "cuidador"))
    reg = auditoria.da_instituicao(amb.repo(), adm, o)
    assert {"criou a instituição", "entrou na instituição"} <= {r.texto for r in reg}
    with pytest.raises(ErroConta, match="administrador"):
        auditoria.da_instituicao(amb.repo(), c, o)


# ---------- checagens gerais ----------
def test_rpc_org_so_chama_funcoes_de_instituicao(amb):
    if amb.tipo != "supabase":
        pytest.skip("só no banco real")
    with pytest.raises(ValueError):
        amb.repo().rpc_org("apagar_tudo", {})


def test_nenhum_segredo_no_repositorio():
    arquivos = subprocess.run(["git", "ls-files", "-z"], cwd=RAIZ, capture_output=True, text=True).stdout.split("\0")
    arquivos = [a for a in arquivos if a and (RAIZ / a).is_file()]
    if not arquivos:                                   # pasta baixada em ZIP (sem git): confere tudo, menos o segredo local
        arquivos = [str(p.relative_to(RAIZ)) for p in RAIZ.rglob("*")
                    if p.is_file() and p.name != "secrets.toml" and "__pycache__" not in p.parts]
    assert arquivos
    assert not any(a.endswith("secrets.toml") for a in arquivos)
    jwt = re.compile(r"eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.")        # chaves do Supabase
    token_tg = re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b")                 # token do robô do Telegram
    for a in arquivos:
        if not a.endswith((".py", ".sql", ".toml", ".md", ".txt", ".json", ".yml", ".yaml", ".cfg")):
            continue
        texto = (RAIZ / a).read_text(errors="ignore")
        assert not jwt.search(texto), a
        assert not token_tg.search(texto), a


def test_os_15_testes_obrigatorios_existem():
    nomes = " ".join(re.findall(r"^def (test_\w+)", "\n".join(
        p.read_text() for p in (RAIZ / "tests").glob("test_*.py")), re.M))
    for n in range(1, 16):
        assert re.search(rf"test_{n:02d}_|test_\d\d_e_{n:02d}_", nomes), f"falta o teste obrigatório {n}"


def test_regressao_cuidador_registra_dose_com_autor(amb):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("carla")
    amb.vincular(p, c)
    repo = amb.protegido(c, p, "bloquear")
    med = next(m for m in repo.listar_medicamentos() if m.get("horarios"))
    repo.marcar_dose(med["id"], hoje(), sorted(med["horarios"])[0])
    assert amb.repo(p).doses_no_periodo(hoje(), hoje())
    assert PADRAO["cuidador"] <= PADRAO["familiar"]
