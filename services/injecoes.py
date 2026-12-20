"""Injeções: locais de aplicação, histórico e rodízio.

O rodízio segue o que o paciente cadastrou a partir da orientação do medicamento e do
profissional de saúde. O app só informa (local usado há pouco, local usado há mais tempo);
não recomenda local, dose nem conduta.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from core.config import FUSO, LADOS, LOCAIS_APLICACAO
from core.modelos import Medicamento
from core.tempo import para_data, para_datetime

AVISO = ("O rodízio de locais deve seguir a orientação específica do medicamento e do profissional de saúde. "
         "O app só organiza os registros e avisa conforme o intervalo que você cadastrou.")
FEMININOS = {"coxa", "barriga", "nádega", "região"}


def nome_local(local: str, lado: str) -> str:
    """'Coxa' + 'direito' -> 'Coxa direita'; sem lado -> 'Coxa'."""
    if not lado:
        return local
    texto = LADOS.get(lado, lado).lower()
    if local.split(" ")[0].lower() in FEMININOS:
        texto = texto[:-1] + "a"
    return f"{local} {texto}"


@dataclass
class Aplicacao:
    id: str
    medicamento_id: str
    data: date
    horario: str | None
    aplicado_em: datetime
    local: str
    lado: str = ""
    observacao: str = ""
    registrado_por: str | None = None
    registrado_via: str | None = None

    @classmethod
    def de_dict(cls, d: dict) -> "Aplicacao":
        return cls(id=str(d["id"]), medicamento_id=str(d["medicamento_id"]), data=para_data(d["data"]),
                   horario=d.get("horario") or None, aplicado_em=para_datetime(d["aplicado_em"]).astimezone(FUSO),
                   local=d["local"], lado=d.get("lado") or "", observacao=d.get("observacao") or "",
                   registrado_por=str(d["registrado_por"]) if d.get("registrado_por") else None,
                   registrado_via=d.get("registrado_via"))

    @property
    def onde(self) -> str:
        return nome_local(self.local, self.lado)

    @property
    def sitio(self) -> tuple[str, str]:
        return self.local.strip().lower(), self.lado


def listar(repo, desde: datetime, med_id: str | None = None) -> list[Aplicacao] | None:
    """None = arquivo database/19_injecoes.sql ainda não rodado."""
    try:
        return [Aplicacao.de_dict(a) for a in repo.listar_aplicacoes(desde, med_id)]
    except Exception:
        return None


def dados(med_id: str, quando: datetime, local: str, lado: str, observacao: str = "", horario: str | None = None) -> dict:
    return {"medicamento_id": med_id, "data": quando.date(), "horario": horario, "aplicado_em": quando,
            "local": local.strip()[:40], "lado": lado if lado in LADOS else "", "observacao": observacao.strip()[:300]}


def locais_do(med: Medicamento) -> list[str]:
    return med.locais_aplicacao or LOCAIS_APLICACAO


def do_remedio(aplicacoes: list[Aplicacao], med_id: str) -> list[Aplicacao]:
    return sorted((a for a in aplicacoes if a.medicamento_id == med_id), key=lambda a: a.aplicado_em, reverse=True)


@dataclass
class Sitio:
    local: str
    lado: str
    ultima: datetime | None

    @property
    def onde(self) -> str:
        return nome_local(self.local, self.lado)

    def dias(self, agora_: datetime) -> int | None:
        return None if self.ultima is None else (agora_.date() - self.ultima.astimezone(FUSO).date()).days


def mapa(med: Medicamento, aplicacoes: list[Aplicacao]) -> list[Sitio]:
    """Cada local × lado do protocolo, com a última aplicação (mais os locais usados fora da lista)."""
    ultimas: dict[tuple[str, str], datetime] = {}
    nomes: dict[tuple[str, str], str] = {}
    for a in do_remedio(aplicacoes, med.id):
        ultimas.setdefault(a.sitio, a.aplicado_em)
        nomes.setdefault(a.sitio, a.local)
    sitios = [Sitio(loc, lado, ultimas.get((loc.lower(), lado))) for loc in locais_do(med) for lado in LADOS]
    conhecidos = {(s.local.lower(), s.lado) for s in sitios}
    sitios += [Sitio(nomes[k], k[1], v) for k, v in ultimas.items() if k not in conhecidos]
    return sitios


def usado_ha_mais_tempo(med: Medicamento, aplicacoes: list[Aplicacao]) -> Sitio | None:
    """Local do protocolo usado há mais tempo (ou nunca usado). Só informa; quem orienta é o profissional."""
    sitios = [s for s in mapa(med, aplicacoes) if s.local in locais_do(med)]
    if not sitios:
        return None
    return min(sitios, key=lambda s: (s.ultima is not None, s.ultima or datetime.min.replace(tzinfo=FUSO)))


def conflito(med: Medicamento, aplicacoes: list[Aplicacao], local: str, lado: str, quando: datetime,
             ignorar_id: str | None = None) -> Aplicacao | None:
    """Aplicação anterior no mesmo local e lado dentro do intervalo do protocolo (se houver rodízio)."""
    if not med.rotacao_dias or not local:
        return None
    limite = quando - timedelta(days=med.rotacao_dias)
    for a in do_remedio(aplicacoes, med.id):
        if a.id != ignorar_id and a.sitio == (local.strip().lower(), lado) and limite < a.aplicado_em <= quando:
            return a
    return None


def texto_conflito(med: Medicamento, anterior: Aplicacao, quando: datetime) -> str:
    dias = (quando.date() - anterior.aplicado_em.date()).days
    ha = "hoje" if dias == 0 else "ontem" if dias == 1 else f"há {dias} dias"
    return (f"{anterior.onde} já recebeu uma aplicação de {med.nome} {ha} ({anterior.aplicado_em:%d/%m}). "
            f"O intervalo cadastrado para repetir o mesmo local é de {med.rotacao_dias} dias.")


def repeticoes(med: Medicamento, aplicacoes: list[Aplicacao]) -> list[tuple[Aplicacao, Aplicacao]]:
    """Pares (aplicação, anterior no mesmo local) que ficaram dentro do intervalo do protocolo."""
    if not med.rotacao_dias:
        return []
    lista = sorted(do_remedio(aplicacoes, med.id), key=lambda a: a.aplicado_em)
    pares = []
    for i, a in enumerate(lista):
        for b in reversed(lista[:i]):
            if b.sitio == a.sitio:
                if (a.aplicado_em - b.aplicado_em) < timedelta(days=med.rotacao_dias):
                    pares.append((a, b))
                break
    return pares
