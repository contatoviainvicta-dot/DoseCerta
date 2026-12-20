"""Histórico de alterações no tratamento: o que mudou em cada remédio, quando, por quê e por quem."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from core.modelos import Medicamento, plural, texto_frequencia
from core.tempo import para_data, para_datetime

TIPOS = {"inicio": "Início", "alteracao": "Alteração", "exclusao": "Exclusão"}


@dataclass
class Alteracao:
    id: str
    medicamento_id: str
    medicamento: str
    tipo: str
    mudancas: str
    motivo: str
    registrado_em: datetime
    registrado_por: str | None = None
    registrado_via: str | None = None

    @classmethod
    def de_dict(cls, d: dict) -> "Alteracao":
        return cls(id=str(d["id"]), medicamento_id=str(d["medicamento_id"]),
                   medicamento=d.get("medicamento") or "", tipo=d["tipo"],
                   mudancas=d.get("mudancas") or "", motivo=d.get("motivo") or "",
                   registrado_em=para_datetime(d["registrado_em"]),
                   registrado_por=str(d["registrado_por"]) if d.get("registrado_por") else None,
                   registrado_via=d.get("registrado_via"))

    @property
    def nome_tipo(self) -> str:
        return TIPOS.get(self.tipo, self.tipo)


def _duracao(ate: date | None) -> str:
    return "uso contínuo" if ate is None else f"até {ate:%d/%m/%Y}"


def _posologia(qtd: int, unidade: str) -> str:
    return plural(int(qtd), unidade)


def resumo_inicio(dados: dict) -> str:
    """'1 comprimido às 08:00 e 20:00 · Em jejum · uso contínuo'."""
    horarios = list(dados.get("horarios") or [])
    hs = " e ".join([", ".join(horarios[:-1]), horarios[-1]]) if len(horarios) > 1 else "".join(horarios)
    partes = [f"{_posologia(dados.get('qtd_por_dose', 1), dados.get('unidade', 'comprimido'))} às {hs}"]
    if dados.get("instrucao"):
        partes.append(dados["instrucao"])
    if dados.get("frequencia", "diaria") != "diaria":
        partes.append(_freq(dados))
    if dados.get("injetavel"):
        partes.append(_inj(dados))
    partes.append(_duracao(para_data(dados["ate"]) if dados.get("ate") else None))
    return " · ".join(partes)


def _inj(d) -> str:
    g = d.get if isinstance(d, dict) else lambda k, padrao=None: getattr(d, k, padrao)
    if not g("injetavel"):
        return "não é injeção"
    locais = ", ".join(g("locais_aplicacao") or []) or "locais não informados"
    rod = f"rodízio a cada {g('rotacao_dias')} dias" if g("rotacao_dias") else "sem rodízio"
    return f"injeção ({locais}; {rod})"


def _freq(d) -> str:
    """Texto da frequência a partir de um dicionário ou de um Medicamento."""
    g = d.get if isinstance(d, dict) else lambda k, padrao=None: getattr(d, k, padrao)
    return texto_frequencia(g("frequencia", "diaria") or "diaria", g("intervalo", 1) or 1, g("dias_semana", []) or [],
                            g("dia_mes"), g("ciclo_uso"), g("ciclo_pausa"))


def mudancas(antes: Medicamento, dados: dict) -> list[str]:
    """O que mudou no tratamento (estoque e caixa não contam)."""
    saida = []
    if dados.get("nome", antes.nome) != antes.nome:
        saida.append(f"Nome: {antes.nome} → {dados['nome']}")
    if (dados.get("dose") or "") != (antes.dose or ""):
        saida.append(f"Dosagem: {antes.dose or 'sem dosagem'} → {dados.get('dose') or 'sem dosagem'}")
    if "principio_ativo" in dados and (dados.get("principio_ativo") or "") != (antes.principio_ativo or ""):
        saida.append(f"Princípio ativo: {antes.principio_ativo or 'não informado'} → "
                     f"{dados.get('principio_ativo') or 'não informado'}")
    novo_qtd, nova_un = int(dados.get("qtd_por_dose", antes.qtd_por_dose)), dados.get("unidade", antes.unidade)
    if (novo_qtd, nova_un) != (antes.qtd_por_dose, antes.unidade):
        saida.append(f"Quantidade por vez: {antes.por_dose} → {_posologia(novo_qtd, nova_un)}")
    novos = sorted(dados.get("horarios") or antes.horarios)
    if novos != sorted(antes.horarios):
        saida.append(f"Horários: {', '.join(sorted(antes.horarios))} → {', '.join(novos)}")
    if (dados.get("instrucao") or "") != (antes.instrucao or ""):
        saida.append(f"Instrução: {antes.instrucao or 'nenhuma'} → {dados.get('instrucao') or 'nenhuma'}")
    if "frequencia" in dados and _freq(dados) != _freq(antes):
        saida.append(f"Frequência: {_freq(antes)} → {_freq(dados)}")
    novo_desde = para_data(dados["desde"]) if dados.get("desde") else None
    if novo_desde and antes.desde and novo_desde != antes.desde:
        saida.append(f"Início: {antes.desde:%d/%m/%Y} → {novo_desde:%d/%m/%Y}")
    if "injetavel" in dados and _inj(dados) != _inj(antes):
        saida.append(f"Aplicação: {_inj(antes)} → {_inj(dados)}")
    novo_ate = para_data(dados["ate"]) if dados.get("ate") else None
    if "ate" in dados and novo_ate != antes.ate:
        saida.append(f"Duração: {_duracao(antes.ate)} → {_duracao(novo_ate)}")
    return saida


def registrar(repo, med_id: str, nome: str, tipo: str, texto: str, motivo: str = "") -> None:
    """Guarda a alteração. Sem o arquivo database/15_alteracoes.sql, não faz nada."""
    try:
        repo.registrar_alteracao(med_id, nome, tipo, texto[:1000], motivo.strip()[:300])
    except Exception:
        pass


def listar(repo, desde: datetime | None = None, med_id: str | None = None) -> list[Alteracao]:
    try:
        linhas = repo.listar_alteracoes(desde, med_id)
    except Exception:  # arquivo database/15_alteracoes.sql ainda não rodado
        return []
    return sorted((Alteracao.de_dict(l) for l in linhas), key=lambda a: a.registrado_em, reverse=True)
