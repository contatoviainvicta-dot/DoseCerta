"""Leitura em lote para a Central de cuidados (arquivo database/29).

`RepoLote` responde às leituras do resumo de UM paciente a partir dos dados que vieram de uma
consulta só para todos. Ele fica DENTRO do RepoProtegido (mesmo autorizador de sempre): o que a pessoa
não pode ver continua bloqueado ou registrado, operação por operação. Qualquer pedido fora do que veio
no lote (outro período, outra operação) vai ao banco normalmente.

`BaseLote` responde "qual é o vínculo de X com Y" a partir da lista de vínculos do ator, lida uma vez
nesta mesma execução. O restante (auditoria, acesso institucional...) vai ao banco.
"""
from __future__ import annotations

from datetime import date, datetime

from core.tempo import agora, para_data, para_datetime


class RepoLote:
    def __init__(self, dados: dict, real, desde: date, dia: date, sinais_desde: datetime, aplic_desde: datetime,
                 cache_farmacos: dict):
        self.__dict__.update(_d=dados or {}, _real=real, _desde=desde, _dia=dia, _sinais_desde=sinais_desde,
                             _aplic_desde=aplic_desde, _farmacos=cache_farmacos)

    # quem é o paciente e quem registra: repassa para o repositório real (usado se algo cair nele)
    def __setattr__(self, nome, valor):
        if nome in ("uid", "autor"):
            setattr(self._real, nome, valor)
        else:
            raise AttributeError(nome)

    def __getattr__(self, nome):      # fora do lote: vai ao banco do jeito de sempre
        return getattr(self._real, nome)

    @property
    def uid(self):
        return self._real.uid

    @property
    def autor(self):
        return self._real.autor

    def _lista(self, chave):
        return [dict(x) for x in self._d.get(chave) or []]

    def obter_perfil(self, criar: bool = True) -> dict:
        if self._d.get("perfil") is None:
            return self._real.obter_perfil(criar=False)
        return dict(self._d["perfil"])

    def listar_medicamentos(self) -> list[dict]:
        hoje = agora().date()
        return [m for m in self._lista("medicamentos") if not m.get("ate") or para_data(m["ate"]) >= hoje]

    def medicamentos_desde(self, inicio: date) -> list[dict]:
        if inicio < self._desde:
            return self._real.medicamentos_desde(inicio)
        return [m for m in self._lista("medicamentos") if not m.get("ate") or para_data(m["ate"]) >= inicio]

    def _periodo(self, chave, real, inicio: date, fim: date) -> list[dict]:
        if inicio < self._desde or fim > self._dia:
            return real(inicio, fim)
        return [x for x in self._lista(chave) if inicio <= para_data(x["data"]) <= fim]

    def doses_no_periodo(self, inicio: date, fim: date) -> list[dict]:
        return self._periodo("doses", self._real.doses_no_periodo, inicio, fim)

    def recusas_no_periodo(self, inicio: date, fim: date) -> list[dict]:
        return self._periodo("recusas", self._real.recusas_no_periodo, inicio, fim)

    def listar_sinais(self, desde: datetime) -> list[dict]:
        if desde < self._sinais_desde:
            return self._real.listar_sinais(desde)
        return [s for s in self._lista("sinais") if para_datetime(s["medido_em"]) >= desde]

    def listar_consultas(self, desde: date) -> list[dict]:
        if desde < self._dia:
            return self._real.listar_consultas(desde)
        return [c for c in self._lista("consultas") if para_data(c["data"]) >= desde]

    def listar_aplicacoes(self, desde: datetime, med_id: str | None = None) -> list[dict]:
        if desde < self._aplic_desde:
            return self._real.listar_aplicacoes(desde, med_id)
        return [a for a in self._lista("aplicacoes") if para_datetime(a["aplicado_em"]) >= desde
                and (not med_id or str(a.get("medicamento_id")) == str(med_id))]

    def listar_conferencias(self) -> list[dict]:
        return self._lista("conferencias")

    def ultimo_registro(self) -> dict | None:
        return dict(self._d["ultimo"]) if self._d.get("ultimo") else None

    def farmaco_cache(self, chaves: list[str]) -> dict[str, dict]:
        """Cache de bulas (igual para todos): cada chave é lida do banco uma vez por tela."""
        faltam = [c for c in chaves if c not in self._farmacos]
        if faltam:
            achados = self._real.farmaco_cache(faltam) or {}
            for c in faltam:
                self._farmacos[c] = achados.get(c)
        return {c: self._farmacos[c] for c in chaves if self._farmacos.get(c) is not None}


class BaseLote:
    """Repositório sem paciente que já conhece os vínculos ativos do ator (lidos uma vez)."""

    def __init__(self, real, ator_id: str, vinculos: list[dict]):
        self.__dict__.update(_real=real, _ator=str(ator_id), _inst={},
                             _vinc={str(v["paciente_id"]): v for v in vinculos})

    def __getattr__(self, nome):
        return getattr(self._real, nome)

    def permissoes_vinculo(self, paciente_id: str, ator_id: str) -> dict | None:
        if str(ator_id) != self._ator:
            return self._real.permissoes_vinculo(paciente_id, ator_id)
        return self._vinc.get(str(paciente_id))

    def acesso_institucional(self, paciente_id: str, ator_id: str) -> list[dict]:
        chave = (str(paciente_id), str(ator_id))
        if chave not in self._inst:
            self._inst[chave] = self._real.acesso_institucional(paciente_id, ator_id)
        return self._inst[chave]
