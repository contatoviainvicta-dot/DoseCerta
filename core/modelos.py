"""Modelos de dados usados pelas telas e pelos serviços."""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from core.config import META_FREQUENCIA, META_GLICEMIA, META_PRESSAO
from core.tempo import para_data, para_datetime


def plural(n: int, palavra: str) -> str:
    if n == 1:
        return f"{n} {palavra}"
    return f"{n} {palavra[:-2] + 'ões' if palavra.endswith('ão') else palavra + 's'}"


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
    alergias: list[str] = field(default_factory=list)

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
    # Frequência (prescrição): "diaria" | "intervalo" (a cada N dias) | "semanal" (dias da semana)
    # | "mensal" (um dia do mês) | "ciclo" (N dias de uso, M dias de pausa). Conta a partir de "desde".
    frequencia: str = "diaria"
    intervalo: int = 1               # a cada quantos dias (intervalo): 2 = dias alternados, 15 = quinzenal
    dias_semana: list[int] = field(default_factory=list)   # 0 = segunda … 6 = domingo (semanal)
    dia_mes: int | None = None       # 1 a 31 (mensal; nos meses mais curtos, o último dia)
    ciclo_uso: int | None = None     # dias tomando (ciclo)
    ciclo_pausa: int | None = None   # dias de pausa (ciclo)
    # Injeções
    injetavel: bool = False
    locais_aplicacao: list[str] = field(default_factory=list)
    rotacao_dias: int | None = None  # não repetir o mesmo local+lado antes de N dias (None = sem aviso)
    principio_ativo: str = ""        # substância(s), ex.: "losartana + hidroclorotiazida"

    @classmethod
    def de_dict(cls, d: dict) -> "Medicamento":
        return cls(
            id=str(d["id"]), nome=d["nome"], dose=d.get("dose") or "",
            unidade=d.get("unidade") or "comprimido", qtd_por_dose=int(d.get("qtd_por_dose") or 1),
            horarios=sorted(d.get("horarios") or []), instrucao=d.get("instrucao") or "",
            estoque=int(d.get("estoque") or 0), caixa=int(d.get("caixa") or 30),
            desde=para_data(d["desde"]) if d.get("desde") else None,
            ate=para_data(d["ate"]) if d.get("ate") else None,
            frequencia=d.get("frequencia") or "diaria", intervalo=int(d.get("intervalo") or 1),
            dias_semana=sorted(int(x) for x in (d.get("dias_semana") or [])),
            dia_mes=int(d["dia_mes"]) if d.get("dia_mes") else None,
            ciclo_uso=int(d["ciclo_uso"]) if d.get("ciclo_uso") else None,
            ciclo_pausa=int(d["ciclo_pausa"]) if d.get("ciclo_pausa") is not None and d.get("ciclo_uso") else None,
            injetavel=bool(d.get("injetavel")), locais_aplicacao=list(d.get("locais_aplicacao") or []),
            rotacao_dias=int(d["rotacao_dias"]) if d.get("rotacao_dias") else None,
            principio_ativo=d.get("principio_ativo") or "",
        )

    def vigente_em(self, dia: date) -> bool:
        """O tratamento está em andamento neste dia (entre o início e o término)?"""
        return not (self.desde and self.desde > dia) and not (self.ate and self.ate < dia)

    def programado_em(self, dia: date) -> bool:
        """Tem dose neste dia, conforme a frequência da prescrição?"""
        if not self.vigente_em(dia):
            return False
        return frequencia_bate(self.frequencia, dia, self.desde, self.intervalo, self.dias_semana, self.dia_mes,
                               self.ciclo_uso, self.ciclo_pausa)

    @property
    def diario(self) -> bool:
        return self.frequencia == "diaria" or (self.frequencia == "intervalo" and self.intervalo <= 1)

    @property
    def texto_frequencia(self) -> str:
        return texto_frequencia(self.frequencia, self.intervalo, self.dias_semana, self.dia_mes,
                                self.ciclo_uso, self.ciclo_pausa)

    def proximo_dia(self, dia: date, limite: int = 400) -> date | None:
        """Primeiro dia com dose a partir de `dia` (inclusive)."""
        for i in range(limite):
            d = dia + timedelta(days=i)
            if self.ate and d > self.ate:
                return None
            if self.programado_em(d):
                return d
        return None

    def dias_estoque(self, dia: date, limite: int = 730) -> int | None:
        """Quantos dias corridos o estoque cobre, a partir de `dia`, seguindo a frequência.

        None = sem horários (não dá para calcular). Todos os dias: estoque ÷ uso do dia."""
        if not self.uso_no_dia:
            return None
        resta = self.estoque
        for i in range(limite):
            d = dia + timedelta(days=i)
            if self.ate and d > self.ate:
                return limite                          # o estoque dá até o fim do tratamento
            if self.programado_em(d):
                if resta < self.uso_no_dia:
                    return i
                resta -= self.uso_no_dia
        return limite

    def doses_entre(self, inicio: date, fim: date) -> int:
        """Quantas unidades (comprimidos, gotas…) a prescrição usa de `inicio` a `fim`, inclusive."""
        dias = sum(self.programado_em(inicio + timedelta(days=i)) for i in range((fim - inicio).days + 1))
        return dias * self.uso_no_dia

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
    def uso_no_dia(self) -> int:
        """Quanto usa em um dia com dose."""
        return len(self.horarios) * self.qtd_por_dose

    @property
    def uso_diario(self) -> float:
        """Uso médio por dia, considerando a frequência (todos os dias = uso do dia)."""
        return self.uso_no_dia * fracao_dias(self.frequencia, self.intervalo, self.dias_semana,
                                             self.ciclo_uso, self.ciclo_pausa)


# ---------------------------------------------------------------- frequência das doses
FREQUENCIAS = {"diaria": "Todos os dias", "alternados": "Dias alternados", "semanal": "Dias da semana",
               "quinzenal": "A cada 15 dias", "mensal": "Uma vez por mês", "intervalo": "A cada X dias",
               "ciclo": "Em ciclos (uso e pausa)"}
DIAS_SEMANA = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
DIAS_SEMANA_LONGO = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]


def frequencia_bate(freq: str, dia: date, desde: date | None, intervalo: int = 1, dias_semana=(),
                    dia_mes: int | None = None, ciclo_uso: int | None = None, ciclo_pausa: int | None = None) -> bool:
    if freq == "diaria" or not desde:
        return True
    n = (dia - desde).days
    if n < 0:
        return False
    if freq == "intervalo":
        return n % max(intervalo, 1) == 0
    if freq == "semanal":
        return dia.weekday() in (dias_semana or [desde.weekday()])
    if freq == "mensal":
        alvo = dia_mes or desde.day
        return dia.day == min(alvo, calendar.monthrange(dia.year, dia.month)[1])
    if freq == "ciclo":
        uso, pausa = max(ciclo_uso or 1, 1), max(ciclo_pausa or 0, 0)
        return n % (uso + pausa) < uso
    return True


def fracao_dias(freq: str, intervalo: int = 1, dias_semana=(), ciclo_uso: int | None = None,
                ciclo_pausa: int | None = None) -> float:
    if freq == "intervalo":
        return 1 / max(intervalo, 1)
    if freq == "semanal":
        return max(len(dias_semana), 1) / 7
    if freq == "mensal":
        return 12 / 365
    if freq == "ciclo":
        uso = max(ciclo_uso or 1, 1)
        return uso / (uso + max(ciclo_pausa or 0, 0))
    return 1.0


def texto_frequencia(freq: str, intervalo: int = 1, dias_semana=(), dia_mes: int | None = None,
                     ciclo_uso: int | None = None, ciclo_pausa: int | None = None) -> str:
    if freq == "intervalo":
        return {1: "Todos os dias", 2: "Dias alternados", 7: "Uma vez por semana", 15: "A cada 15 dias"}.get(
            intervalo, f"A cada {intervalo} dias")
    if freq == "semanal":
        dias = list(dias_semana)
        if len(dias) == 1:
            return f"Toda {DIAS_SEMANA_LONGO[dias[0]]}" if dias[0] < 5 else f"Todo {DIAS_SEMANA_LONGO[dias[0]]}"
        return "Toda semana: " + ", ".join(DIAS_SEMANA[d] for d in dias) if dias else "Uma vez por semana"
    if freq == "mensal":
        return f"Todo dia {dia_mes} do mês" if dia_mes else "Uma vez por mês"
    if freq == "ciclo":
        return f"Ciclos: {ciclo_uso} {'dia' if ciclo_uso == 1 else 'dias'} de uso e {ciclo_pausa or 0} de pausa"
    return "Todos os dias"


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


TIPOS_CONSULTA = {"consulta": "Consulta", "exame": "Exame", "retorno": "Retorno", "vacina": "Vacina"}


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
