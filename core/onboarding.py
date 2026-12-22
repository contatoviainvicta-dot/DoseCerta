"""Onboarding (configuração inicial guiada): etapas de cada perfil e regras do progresso.

Sem banco e sem Streamlit: só decide qual é a próxima etapa, o que é obrigatório e como tratar
contas antigas. O perfil escolhido muda só as telas; nunca dá permissão a ninguém.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime

PERFIS = {
    "paciente": ("Cuido dos meus remédios", "Quero lembretes, controle das caixas e alguém de olho comigo."),
    "familiar": ("Acompanho um familiar", "Quero ajudar alguém da família (e, se quiser, cuidar dos meus também)."),
    "profissional": ("Sou cuidador(a) profissional", "Trabalho cuidando de pacientes, sozinho(a) ou numa instituição."),
}

# nome da etapa -> (título curto, obrigatória?)
ETAPAS = {
    "boas_vindas": ("Boas-vindas", True),
    "perfil": ("Como você vai usar", True),
    "identificacao": ("Sobre você", True),
    "tratamento": ("Seus remédios", False),
    "rotina": ("Sua rotina", False),
    "rede": ("Rede de cuidado", False),
    "telegram": ("Telegram", False),
    "objetivo": ("O que você quer fazer", True),
    "codigo": ("Código de convite", False),
    "modo": ("Como você vai trabalhar", True),
    "instituicao": ("Sua instituição", False),
    "pacientes": ("Seus pacientes", False),
    "permissoes": ("O que você pode fazer", False),
    "central": ("Central de cuidados", False),
    "conclusao": ("Pronto", True),
}

ROTEIROS = {
    None: ["boas_vindas", "perfil"],
    "paciente": ["boas_vindas", "perfil", "identificacao", "tratamento", "rotina", "rede", "telegram", "conclusao"],
    "familiar": ["boas_vindas", "perfil", "identificacao", "objetivo", "codigo", "permissoes", "central",
                 "conclusao"],
    "profissional": ["boas_vindas", "perfil", "identificacao", "modo", "codigo", "instituicao", "pacientes",
                     "central", "conclusao"],
}


@dataclass(frozen=True)
class Estado:
    perfil: str | None = None
    etapa_atual: str = "boas_vindas"
    concluidas: tuple = ()
    puladas: tuple = ()
    concluido_em: datetime | None = None
    adiado: bool = False            # tocou em "Continuar depois": usa o app e retoma pelo cartão do Início
    origem: str = "app"             # app | legado (conta que já usava antes do onboarding)
    extra: dict = field(default_factory=dict, compare=False)

    @property
    def concluido(self) -> bool:
        return self.concluido_em is not None

    @property
    def roteiro(self) -> list[str]:
        return roteiro(self.perfil)

    @property
    def obrigatorias_feitas(self) -> bool:
        """Já fez as etapas obrigatórias antes da conclusão (pode sair e continuar depois)."""
        return all(e in self.concluidas for e in self.roteiro if ETAPAS[e][1] and e != "conclusao") \
            and self.perfil is not None

    @property
    def progresso(self) -> tuple[int, int]:
        """(número da etapa atual, total de etapas) para o 'Etapa 3 de 8'."""
        r = self.roteiro
        n = r.index(self.etapa_atual) + 1 if self.etapa_atual in r else 1
        return n, len(r) if self.perfil else len(ROTEIROS["paciente"])

    @property
    def pendentes(self) -> list[str]:
        """Etapas opcionais puladas ou ainda não feitas (para o resumo e o cartão 'Continue')."""
        return [e for e in self.roteiro if not ETAPAS[e][1] and e not in self.concluidas]


def roteiro(perfil: str | None) -> list[str]:
    return list(ROTEIROS.get(perfil) or ROTEIROS[None])


def proxima(estado: Estado) -> str:
    r = estado.roteiro
    i = r.index(estado.etapa_atual) if estado.etapa_atual in r else 0
    return r[min(i + 1, len(r) - 1)]


def anterior(estado: Estado) -> str:
    r = estado.roteiro
    i = r.index(estado.etapa_atual) if estado.etapa_atual in r else 0
    return r[max(i - 1, 0)]


def avancar(estado: Estado, pulou: bool = False) -> Estado:
    """Marca a etapa atual como feita (ou pulada, se for opcional) e vai para a próxima."""
    atual = estado.etapa_atual
    if pulou and ETAPAS.get(atual, ("", True))[1]:
        raise ValueError(f"A etapa {atual} não pode ser pulada.")
    concluidas = tuple(e for e in estado.concluidas if e != atual) + (() if pulou else (atual,))
    puladas = tuple(e for e in estado.puladas if e != atual) + ((atual,) if pulou else ())
    novo = replace(estado, concluidas=concluidas, puladas=puladas)
    return replace(novo, etapa_atual=proxima(novo))


def voltar(estado: Estado) -> Estado:
    return replace(estado, etapa_atual=anterior(estado))


def escolher_perfil(estado: Estado, perfil: str) -> Estado:
    if perfil not in PERFIS:
        raise ValueError(perfil)
    mudou = estado.perfil != perfil
    concluidas = tuple(e for e in estado.concluidas if e in ("boas_vindas",) or not mudou) + ("perfil",)
    novo = replace(estado, perfil=perfil, concluidas=tuple(dict.fromkeys(concluidas)),
                   puladas=() if mudou else estado.puladas)
    return replace(novo, etapa_atual=proxima(replace(novo, etapa_atual="perfil")))


def pular_ate(estado: Estado, alvo: str) -> Estado:
    """Pula de uma vez as etapas opcionais entre a atual e `alvo` (ex.: familiar sem código vai direto ao fim:
    'o que você pode fazer' e 'Central' não fazem sentido sem ninguém acompanhado)."""
    r = estado.roteiro
    if alvo not in r or estado.etapa_atual not in r or r.index(alvo) <= r.index(estado.etapa_atual):
        raise ValueError(alvo)
    meio = r[r.index(estado.etapa_atual):r.index(alvo)]
    if any(ETAPAS[x][1] for x in meio):
        raise ValueError("Há etapa obrigatória no caminho.")
    puladas = tuple(x for x in estado.puladas if x not in meio) + tuple(x for x in meio if x not in estado.concluidas)
    return replace(estado, puladas=puladas, etapa_atual=alvo)


def avancar_para(estado: Estado, alvo: str) -> Estado:
    """Conclui a etapa atual e vai direto para `alvo`, pulando as opcionais do meio (ex.: profissional com
    código não passa por 'Sua instituição'; quem vai administrar não passa pelo código)."""
    r = estado.roteiro
    if alvo not in r or estado.etapa_atual not in r or r.index(alvo) <= r.index(estado.etapa_atual):
        raise ValueError(alvo)
    meio = r[r.index(estado.etapa_atual) + 1:r.index(alvo)]
    if any(ETAPAS[x][1] for x in meio):
        raise ValueError("Há etapa obrigatória no caminho.")
    feito = _concluir_etapa(estado, estado.etapa_atual)
    puladas = tuple(x for x in feito.puladas if x not in meio) + tuple(x for x in meio if x not in feito.concluidas)
    return replace(feito, puladas=puladas, etapa_atual=alvo)


def _concluir_etapa(estado: Estado, etapa: str) -> Estado:
    return replace(estado, concluidas=tuple(x for x in estado.concluidas if x != etapa) + (etapa,),
                   puladas=tuple(x for x in estado.puladas if x != etapa))


def virar_paciente(estado: Estado) -> Estado:
    """Familiar que escolheu cuidar dos próprios remédios: segue o caminho do paciente a partir do
    cadastro, sem repetir boas-vindas, perfil e identificação."""
    feitas = tuple(x for x in ("boas_vindas", "perfil", "identificacao") if x in estado.concluidas)
    return replace(estado, perfil="paciente", concluidas=feitas, puladas=(), etapa_atual="tratamento")


def ir_para(estado: Estado, etapa: str) -> Estado:
    """Reabrir uma etapa (pelo cartão 'Continue' ou pelo resumo). Só etapas do roteiro do perfil."""
    if etapa not in estado.roteiro:
        raise ValueError(etapa)
    return replace(estado, etapa_atual=etapa, adiado=False)


def legado(tem_tratamento: bool, acompanha: bool, em_instituicao: bool) -> Estado | None:
    """Conta sem registro de onboarding. Quem já usava o app é tratado como concluído
    (nada muda para ele); quem não tem nada começa o onboarding (None)."""
    if not (tem_tratamento or acompanha or em_instituicao):
        return None
    perfil = "paciente" if tem_tratamento else "profissional" if em_instituicao else "familiar"
    return Estado(perfil=perfil, etapa_atual="conclusao", concluidas=tuple(roteiro(perfil)),
                  concluido_em=datetime.min, origem="legado")


# marcador de "já concluída nesta sessão" (o app não consulta o banco de novo a cada clique)
ESTADO_CONCLUIDO = Estado(concluido_em=datetime.min, origem="legado")
