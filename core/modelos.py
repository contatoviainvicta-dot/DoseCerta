"""Modelos de dados usados pelas telas e pelos serviços."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from core.config import META_FREQUENCIA, META_GLICEMIA, META_PRESSAO
from core.tempo import para_data, para_datetime


def plural(n: int, palavra: str) -> str:
    return f"{n} {palavra if n == 1 else palavra + 's'}"


@dataclass
class Perfil:
    nome: str = ""
    fonte: str = "padrao"
    paleta: str = "petroleo"
    alerta_cuidador: bool = True
    alerta_sonoro: bool = True
    lembrete_agua: bool = False
    agua_meta: int = 8
    cuidador_nome: str | None = None
    cuidador_relacao: str | None = None
    cuidador_telefone: str | None = None
    iniciado_em: date | None = None
    telegram_chat_id: int | None = None
    telegram_codigo: str | None = None
    lembrete_telegram: bool = True
    cuidador_telegram_chat_id: int | None = None
    cuidador_telegram_codigo: str | None = None

    @classmethod
    def de_dict(cls, d: dict | None) -> "Perfil":
        d = d or {}
        campos = {k: d[k] for k in cls.__dataclass_fields__ if k in d and d[k] is not None}
        if campos.get("iniciado_em"):
            campos["iniciado_em"] = para_data(campos["iniciado_em"])
        return cls(**campos)

    @property
    def tem_cuidador(self) -> bool:
        return bool(self.cuidador_nome)

    @property
    def cuidador_primeiro_nome(self) -> str:
        return (self.cuidador_nome or "").split(" ")[0]


@dataclass
class Medicamento:
    id: str
    nome: str
    dose: str = ""
    unidade: str = "comprimido"
    qtd_por_dose: int = 1
    horarios: list[str] = field(default_factory=list)
    instrucao: str = ""
    estoque: int = 0
    caixa: int = 30
    desde: date | None = None
    ate: date | None = None          # último dia do tratamento; None = uso contínuo

    @classmethod
    def de_dict(cls, d: dict) -> "Medicamento":
        return cls(
            id=str(d["id"]), nome=d["nome"], dose=d.get("dose") or "",
            unidade=d.get("unidade") or "comprimido", qtd_por_dose=int(d.get("qtd_por_dose") or 1),
            horarios=sorted(d.get("horarios") or []), instrucao=d.get("instrucao") or "",
            estoque=int(d.get("estoque") or 0), caixa=int(d.get("caixa") or 30),
            desde=para_data(d["desde"]) if d.get("desde") else None,
            ate=para_data(d["ate"]) if d.get("ate") else None,
        )

    def vigente_em(self, dia: date) -> bool:
        """O remédio faz parte da rotina neste dia?"""
        return not (self.desde and self.desde > dia) and not (self.ate and self.ate < dia)

    def dias_restantes(self, dia: date) -> int | None:
        """Quantos dias de tratamento faltam, contando hoje (None = uso contínuo)."""
        return (self.ate - dia).days + 1 if self.ate else None

    def texto_prazo(self, dia: date) -> str:
        faltam = self.dias_restantes(dia)
        if faltam is None:
            return ""
        if faltam <= 1:
            return "Último dia hoje"
        return f"Até {self.ate:%d/%m} · faltam {faltam} dias"

    @property
    def nome_completo(self) -> str:
        return f"{self.nome} {self.dose}".strip()

    @property
    def por_dose(self) -> str:
        return plural(self.qtd_por_dose, self.unidade)

    @property
    def uso_diario(self) -> int:
        return len(self.horarios) * self.qtd_por_dose


@dataclass
class Dose:
    med: Medicamento
    horario: str
    tomado_em: datetime | None
    status: str  # "tomada" | "recusada" | "pendente" | "agora" | "atrasada"
    recusa: str | None = None        # motivo, quando a pessoa avisou que não vai tomar

    @property
    def chave(self) -> str:
        return f"{self.med.id}_{self.horario.replace(':', '')}"

    @property
    def tomada(self) -> bool:
        return self.tomado_em is not None

    @property
    def recusada(self) -> bool:
        return self.recusa is not None and not self.tomada


# tipo -> (nome, unidade). O peso é guardado em décimos de kg (72,5 kg = 725).
TIPOS_SINAL = {"pressao": ("Pressão", "mmHg"), "glicemia": ("Glicemia", "mg/dL"),
               "frequencia": ("Frequência cardíaca", "bpm"), "peso": ("Peso", "kg")}


def kg(decimos: int) -> str:
    return f"{decimos / 10:.1f}".replace(".", ",")


@dataclass
class SinalVital:
    id: str
    tipo: str  # "pressao" | "glicemia" | "frequencia" | "peso"
    valor1: int
    valor2: int | None
    medido_em: datetime
    registrado_por: str | None = None
    registrado_via: str | None = None

    @classmethod
    def de_dict(cls, d: dict) -> "SinalVital":
        return cls(id=str(d["id"]), tipo=d["tipo"], valor1=int(d["valor1"]),
                   valor2=int(d["valor2"]) if d.get("valor2") is not None else None,
                   medido_em=para_datetime(d["medido_em"]),
                   registrado_por=str(d["registrado_por"]) if d.get("registrado_por") else None,
                   registrado_via=d.get("registrado_via"))

    @property
    def nome(self) -> str:
        return TIPOS_SINAL.get(self.tipo, (self.tipo, ""))[0]

    @property
    def valor(self) -> str:
        if self.tipo == "pressao":
            return f"{self.valor1} / {self.valor2}"
        return kg(self.valor1) if self.tipo == "peso" else str(self.valor1)

    @property
    def numero(self) -> float:
        """Valor para gráficos (peso em kg)."""
        return self.valor1 / 10 if self.tipo == "peso" else self.valor1

    @property
    def unidade(self) -> str:
        return TIPOS_SINAL.get(self.tipo, ("", ""))[1]

    @property
    def na_meta(self) -> bool | None:
        """Dentro da referência geral? None = medida sem referência (peso)."""
        if self.tipo == "pressao":
            return self.valor1 < META_PRESSAO[0] and (self.valor2 or 0) < META_PRESSAO[1]
        if self.tipo == "glicemia":
            return META_GLICEMIA[0] <= self.valor1 <= META_GLICEMIA[1]
        if self.tipo == "frequencia":
            return META_FREQUENCIA[0] <= self.valor1 <= META_FREQUENCIA[1]
        return None


TIPOS_CONSULTA = {"consulta": "Consulta", "exame": "Exame", "retorno": "Retorno"}


@dataclass
class Consulta:
    id: str
    tipo: str
    titulo: str
    data: date
    hora: str | None = None
    local: str = ""
    observacao: str = ""

    @classmethod
    def de_dict(cls, d: dict) -> "Consulta":
        return cls(id=str(d["id"]), tipo=d.get("tipo") or "consulta", titulo=d["titulo"],
                   data=para_data(d["data"]), hora=d.get("hora") or None,
                   local=d.get("local") or "", observacao=d.get("observacao") or "")

    @property
    def nome_tipo(self) -> str:
        return TIPOS_CONSULTA.get(self.tipo, "Consulta")

    def dias_ate(self, dia: date) -> int:
        return (self.data - dia).days

    def quando(self, dia: date) -> str:
        n = self.dias_ate(dia)
        hora = f" às {self.hora}" if self.hora else ""
        if n == 0:
            return f"Hoje{hora}"
        if n == 1:
            return f"Amanhã{hora}"
        semana = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"][self.data.weekday()]
        return f"{semana.capitalize()}, {self.data:%d/%m}{hora}" + (f" · em {n} dias" if 1 < n <= 30 else "")
