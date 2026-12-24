"""Conta compartilhada: o paciente convida, o cuidador entra com o próprio login."""
from __future__ import annotations

import hashlib
import re
import secrets
from datetime import timedelta
from urllib.parse import quote

from core.tempo import agora
from services import autorizador as az
from services.autenticacao import ErroConta

CONVITE_HORAS = 48
_LETRAS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"     # sem 0/O e 1/I/L, que confundem


def normalizar_codigo(codigo: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (codigo or "").upper())


def _hash(codigo: str) -> str:
    return "sha256$" + hashlib.sha256(normalizar_codigo(codigo).encode()).hexdigest()


def gerar_convite(repo, paciente_id: str, papel: str = "familiar") -> str:
    """Cria um código como 'K7QM-3XPA', válido por 48 horas e uma vez só."""
    if papel not in PAPEIS:
        raise ErroConta("Papel inválido.")
    cru = "".join(secrets.choice(_LETRAS) for _ in range(8))
    repo.criar_convite(_hash(cru), paciente_id, agora() + timedelta(hours=CONVITE_HORAS), papel, paciente_id)
    return f"{cru[:4]}-{cru[4:]}"


ERRO_PROPRIO = ("Este convite foi criado por você mesmo. Envie o link para a pessoa que vai acompanhar você: "
                "ela abre no celular dela e entra com o e-mail dela. Para testar neste aparelho, abra o link "
                "numa janela anônima do navegador.")


def consultar(repo, codigo: str) -> dict | None:
    """Olha o convite sem gastar: {"paciente_id", "nome", "valido"} ou None."""
    if len(normalizar_codigo(codigo)) != 8:
        return None
    return repo.ver_convite(_hash(codigo))


def aceitar(repo, codigo: str, cuidador_id: str) -> str:
    """Devolve o id do paciente. Erro com mensagem pronta se o código não vale."""
    if len(normalizar_codigo(codigo)) != 8:
        raise ErroConta("O código tem 8 letras e números, como K7QM-3XPA.")
    info = repo.ver_convite(_hash(codigo))
    if info and info["paciente_id"] == cuidador_id:
        raise ErroConta(ERRO_PROPRIO)
    paciente = repo.aceitar_convite(_hash(codigo), cuidador_id)
    if not paciente:
        raise ErroConta("Código errado, vencido, cancelado ou já usado. Peça um código novo para a pessoa.")
    return paciente


def link_convite(url_app: str, codigo: str) -> str:
    base = (url_app or "").split("?")[0].split("/~/")[0].rstrip("/")   # no Streamlit Cloud o app roda em /~/+/
    return f"{base}/?convite={normalizar_codigo(codigo)}" if base else ""


def mensagem_whatsapp(nome_paciente: str, codigo: str, link: str) -> str:
    quem = nome_paciente or "eu"
    texto = (f"Oi! Quero que você me ajude a acompanhar meus remédios no DoseCerta.\n"
             f"1. Abra: {link}\n" if link else "Oi! Quero que você me ajude a acompanhar meus remédios no DoseCerta.\n")
    texto += (f"{'2' if link else '1'}. Entre ou crie sua conta com o seu e-mail.\n"
              f"{'3' if link else '2'}. Se pedir, use o código {codigo} (vale {CONVITE_HORAS} horas).\n"
              f"— {quem}")
    return quote(texto)


def nome_exibicao(conta: dict) -> str:
    return (conta.get("nome") or "").strip() or conta.get("email", "")


# ---------- papéis e permissões escolhidos pelo paciente (Central 3.0) ----------
PAPEIS = {
    "familiar": ("Familiar", "Pode fazer quase tudo: registrar doses, ajustar remédios, consultas e estoque."),
    "cuidador": ("Cuidador(a)", "Registra doses, sinais e sintomas e vê tudo, mas não altera a receita nem o estoque."),
}

# o que o paciente pode ligar ou desligar para cada pessoa (gerenciar cuidadores fica só com ele)
PERMISSOES_EDITAVEIS = [
    (az.VISUALIZAR_MEDICAMENTOS, "Ver os remédios"),
    (az.REGISTRAR_DOSES, "Registrar doses"),
    (az.VISUALIZAR_HISTORICO_DOSES, "Ver o histórico de doses"),
    (az.GERENCIAR_MEDICAMENTOS, "Alterar remédios e alergias (receita) — só Familiar"),
    (az.REGISTRAR_SINAIS_VITAIS, "Registrar sinais vitais e água"),
    (az.REGISTRAR_SINTOMAS, "Registrar sintomas"),
    (az.VISUALIZAR_CONSULTAS, "Ver consultas"),
    (az.GERENCIAR_CONSULTAS, "Alterar consultas"),
    (az.VISUALIZAR_ESTOQUE, "Ver o estoque"),
    (az.GERENCIAR_ESTOQUE, "Repor o estoque"),
    (az.VISUALIZAR_RELATORIOS, "Ver relatórios e gerar PDF"),
    (az.EDITAR_PERFIL, "Alterar o perfil (nome, letra grande, meta de água)"),
]


def _so_o_paciente(quem: str | None, paciente_id: str) -> None:
    """A tela manda ids; aqui o servidor confere que quem está logado é o próprio paciente."""
    if not quem or str(quem) != str(paciente_id):
        raise ErroConta("Só o próprio paciente pode mudar isso.")


def definir_permissoes(repo, quem: str, paciente_id: str, ator_id: str, papel: str, permissoes) -> None:
    _so_o_paciente(quem, paciente_id)
    if papel not in PAPEIS:
        raise ErroConta("Papel inválido.")
    permitidas = {p for p, _ in PERMISSOES_EDITAVEIS}
    escolhidas = set(permissoes)
    if not escolhidas <= permitidas:
        raise ErroConta("Permissão inválida.")
    if escolhidas - az.TETO[papel]:
        raise ErroConta(f"{PAPEIS[papel][0]} não pode alterar remédios e alergias (receita). "
                        "Para isso, escolha o papel Familiar.")
    if not repo.permissoes_vinculo(paciente_id, ator_id):
        raise ErroConta("Essa pessoa não acompanha mais você.")
    repo.definir_permissoes(paciente_id, ator_id, papel, sorted(escolhidas), quem)
    try:  # auditoria: só o papel e a lista de permissões (nenhum dado clínico)
        repo.registrar_auditoria({"ator_id": quem, "paciente_id": paciente_id, "acao": "permissoes_alteradas",
                                  "resultado": "permitido",
                                  "detalhes": {"para": ator_id, "papel": papel, "permissoes": sorted(escolhidas)}})
    except Exception:
        pass


def cancelar_convite(repo, quem: str, paciente_id: str, codigo_hash: str) -> None:
    _so_o_paciente(quem, paciente_id)
    repo.cancelar_convite(paciente_id, codigo_hash)
    try:
        repo.registrar_auditoria({"ator_id": quem, "paciente_id": paciente_id, "acao": "convite_cancelado",
                                  "resultado": "permitido"})
    except Exception:
        pass


# ---------- revisão dos vínculos antigos (auditoria, etapa 2) ----------
def vinculos_a_revisar(repo, quem: str, paciente_id: str) -> list[dict]:
    """Pessoas cujas permissões o paciente nunca escolheu (migradas como familiar). Só o paciente vê."""
    _so_o_paciente(quem, paciente_id)
    try:
        return repo.revisao_vinculos(paciente_id)
    except Exception:   # arquivo database/27_revisao_permissoes.sql ainda não rodado
        return []


def confirmar_permissoes(repo, quem: str, paciente_id: str, ator_id: str) -> None:
    """O paciente confirma as permissões como estão. A partir daí elas valem sempre (mesmo no modo observar)."""
    _so_o_paciente(quem, paciente_id)
    if not repo.confirmar_vinculo(paciente_id, ator_id):
        raise ErroConta("Essa pessoa não acompanha mais você.")


def mascarar_email(email: str | None) -> str:
    """'carla.souza@gmail.com' -> 'ca•••@gmail.com': dá para reconhecer sem expor o endereço."""
    if not email or "@" not in email:
        return email or ""
    usuario, dominio = email.split("@", 1)
    return f"{usuario[:2]}•••@{dominio}"
