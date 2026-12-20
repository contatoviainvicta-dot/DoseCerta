"""Lista de compras: quantas caixas comprar para os próximos dias."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

from core.modelos import Medicamento, Perfil, plural

PERIODOS_COMPRA = (15, 30, 60)


@dataclass
class ItemCompra:
    med: Medicamento
    faltam: int                 # unidades que faltam para cobrir o período
    caixas: int
    dias_estoque: int           # para quantos dias o estoque atual dá

    @property
    def unidades(self) -> int:
        return self.caixas * self.med.caixa

    @property
    def texto_caixas(self) -> str:
        return f"{plural(self.caixas, 'caixa')} ({plural(self.unidades, self.med.unidade)})"

    @property
    def texto_estoque(self) -> str:
        if self.dias_estoque == 0:
            return f"Restam {plural(self.med.estoque, self.med.unidade)} · acaba hoje"
        if self.dias_estoque == 1:
            return f"Restam {plural(self.med.estoque, self.med.unidade)} · acaba amanhã"
        return f"Restam {plural(self.med.estoque, self.med.unidade)} · dá para {self.dias_estoque} dias"


def montar_lista(meds: list[Medicamento], dias: int, hoje: date) -> list[ItemCompra]:
    """Remédios que não chegam ao fim do período, do mais urgente ao menos urgente.

    Tratamento com prazo conta só os dias que faltam até o último dia.
    """
    itens = []
    for m in meds:
        if not m.uso_no_dia or (m.ate and m.ate < hoje):
            continue
        fim = hoje + timedelta(days=dias - 1)
        if m.ate:
            fim = min(fim, m.ate)
        faltam = m.doses_entre(hoje, fim) - m.estoque          # segue a frequência da prescrição
        if faltam <= 0:
            continue
        itens.append(ItemCompra(med=m, faltam=faltam, caixas=math.ceil(faltam / (m.caixa or 1)),
                                dias_estoque=m.dias_estoque(hoje) or 0))
    return sorted(itens, key=lambda i: (i.dias_estoque, i.med.nome))


def texto_telegram(perfil: Perfil, itens: list[ItemCompra], dias: int, hoje: date) -> str:
    linhas = ["🛒 Lista de compras · DoseCerta"]
    if perfil.nome:
        linhas.append(f"Paciente: {perfil.nome}")
    linhas.append(f"Para os próximos {dias} dias (a partir de {hoje:%d/%m}):")
    linhas.append("")
    for i in itens:
        linhas.append(f"• {i.med.nome_completo}: {i.texto_caixas}")
        linhas.append(f"   {i.texto_estoque}")
    total = sum(i.caixas for i in itens)
    linhas += ["", f"Total: {plural(total, 'caixa')}.",
               "Depois da compra, toque em “Já comprei” no app para atualizar o estoque."]
    return "\n".join(linhas)
