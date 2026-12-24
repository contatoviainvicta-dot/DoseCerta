"""Quem registrou o quê (Fase 3): registro de dose com aviso de registro simultâneo
e linha do tempo dos registros de um paciente.

A linha do tempo mostra QUEM fez e QUANDO, sem valores clínicos (sem medidas,
intensidades ou observações): só o tipo do registro e o remédio.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from core.config import FUSO
from core.modelos import TIPOS_SINAL, Medicamento
from core.tempo import agora, para_datetime
from services import autorizador as az
from services.autorizador import AcessoNegado
from services.compartilhar import nome_exibicao, mascarar_email


def _algum(repo, *permissoes) -> bool:
    return any(az.pode(repo, p) for p in permissoes)


def nomes_autores(repo) -> dict[str, str]:
    """id da conta -> nome para mostrar (o paciente e quem o acompanha)."""
    nomes = {str(repo.uid): "o paciente"}
    try:
        perfil = repo.obter_perfil()
        if perfil.get("nome"):
            nomes[str(repo.uid)] = perfil["nome"].split()[0]
        if _algum(repo, az.VISUALIZAR_RELATORIOS, az.GERENCIAR_CUIDADORES):
            for c in repo.listar_cuidadores(repo.uid):
                nomes[str(c["id"])] = nome_exibicao(c)
            try:  # pessoas de instituições (arquivo database/23)
                for c in repo.atendentes_institucionais(repo.uid):
                    nomes.setdefault(str(c["id"]), f'{mascarar_email(c.get("nome"))} ({c.get("organizacao")})')
            except Exception:
                pass
    except Exception:  # sem permissão de ver a lista: mostra só "outra pessoa"
        pass
    return nomes


def _quem(nomes: dict, autor, via: str | None, eu: str | None) -> str:
    if via == "telegram":
        return "pelo Telegram"
    if autor and eu and str(autor) == str(eu):
        return "você"
    return nomes.get(str(autor), "outra pessoa") if autor else "sem autor registrado"


def registrar_dose(repo, med_id: str, dia: date, horario: str, tomado_em: datetime | None = None) -> str | None:
    """Registra a dose. Se outra pessoa registrou primeiro, devolve um aviso (e nada muda).

    O banco aceita um único registro por remédio, dia e horário; quem chega depois só é avisado.
    """
    repo.marcar_dose(med_id, dia, horario, tomado_em)
    # "or []": dentro de um botão, uma leitura barrada (acesso retirado com a tela aberta) devolve None
    linha = next((d for d in (repo.doses_no_periodo(dia, dia) or [])
                  if str(d["medicamento_id"]) == str(med_id) and d["horario"] == horario), None)
    if not linha or str(linha.get("registrado_por") or "") == str(repo.autor):
        return None
    quem = _quem(nomes_autores(repo), linha.get("registrado_por"), linha.get("registrado_via"), repo.autor)
    hora = para_datetime(linha["tomado_em"]).astimezone(FUSO).strftime("%H:%M")
    return f"Esta dose já tinha sido registrada por {quem} às {hora}. Nada foi alterado."


@dataclass
class Evento:
    quando: datetime
    tipo: str          # dose | recusa | aplicacao | sinal | sintoma
    titulo: str        # ex.: "Dose registrada"
    detalhe: str       # ex.: "Metformina 850mg · 08:00" (sem valores clínicos)
    autor: str         # nome para mostrar


def linha_do_tempo(repo, dias: int = 7, eu: str | None = None) -> tuple[list[Evento], list[str]]:
    """Registros dos últimos `dias`, do mais novo para o mais antigo.

    Devolve (eventos, partes_sem_permissao): o que a pessoa não pode ver fica de fora.
    """
    fim = agora().astimezone(FUSO).date()
    ini = fim - timedelta(days=dias)
    desde = datetime.combine(ini, time.min, FUSO)
    nomes = nomes_autores(repo)
    eventos: list[Evento] = []
    faltou: list[str] = []
    ler_doses = (az.VISUALIZAR_HISTORICO_DOSES, az.REGISTRAR_DOSES, az.VISUALIZAR_RELATORIOS)
    try:
        if not _algum(repo, az.VISUALIZAR_MEDICAMENTOS, az.REGISTRAR_DOSES, az.VISUALIZAR_RELATORIOS):
            raise AcessoNegado("")
        meds = {str(m["id"]): Medicamento.de_dict(m).nome_completo for m in repo.medicamentos_desde(ini)}
    except AcessoNegado:
        meds = {}

    def med(i) -> str:
        return meds.get(str(i), "remédio")

    def parte(nome: str, func, *permissoes):
        if not _algum(repo, *permissoes):
            faltou.append(nome)
            return
        try:
            func()
        except AcessoNegado:
            faltou.append(nome)
        except Exception:  # tabela de um arquivo SQL ainda não rodado
            pass

    def doses():
        for d in repo.doses_no_periodo(ini, fim):
            eventos.append(Evento(para_datetime(d["tomado_em"]), "dose", "Dose registrada",
                                  f'{med(d["medicamento_id"])} · {d["horario"]}',
                                  _quem(nomes, d.get("registrado_por"), d.get("registrado_via"), eu)))

    def recusas():
        for r in repo.recusas_no_periodo(ini, fim):
            eventos.append(Evento(para_datetime(r["registrado_em"]), "recusa", "Dose marcada como não tomada",
                                  f'{med(r["medicamento_id"])} · {r["horario"]}',
                                  _quem(nomes, r.get("registrado_por"), r.get("registrado_via"), eu)))

    def aplicacoes():
        for a in repo.listar_aplicacoes(desde):
            eventos.append(Evento(para_datetime(a.get("registrado_em") or a["aplicado_em"]), "aplicacao",
                                  "Local da aplicação informado", med(a["medicamento_id"]),
                                  _quem(nomes, a.get("registrado_por"), a.get("registrado_via"), eu)))

    def sinais():
        for s in repo.listar_sinais(desde):
            eventos.append(Evento(para_datetime(s.get("registrado_em") or s["medido_em"]), "sinal",
                                  "Sinal vital registrado", TIPOS_SINAL.get(s["tipo"], (s["tipo"],))[0],
                                  _quem(nomes, s.get("registrado_por"), s.get("registrado_via"), eu)))

    def sintomas():
        for s in repo.listar_sintomas(desde):
            eventos.append(Evento(para_datetime(s.get("registrado_em") or s["inicio"]), "sintoma",
                                  "Sintoma registrado", "diário de sintomas",
                                  _quem(nomes, s.get("registrado_por"), s.get("registrado_via"), eu)))

    parte("doses", doses, *ler_doses)
    parte("doses marcadas como não tomadas", recusas, *ler_doses)
    parte("aplicações", aplicacoes, *ler_doses)
    parte("sinais vitais", sinais, az.REGISTRAR_SINAIS_VITAIS, az.VISUALIZAR_RELATORIOS)
    parte("sintomas", sintomas, az.REGISTRAR_SINTOMAS, az.VISUALIZAR_RELATORIOS)
    eventos.sort(key=lambda ev: ev.quando, reverse=True)
    return [ev for ev in eventos if ev.quando >= desde], faltou
