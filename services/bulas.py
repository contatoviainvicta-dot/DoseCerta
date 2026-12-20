"""Bulas oficiais da FDA (agência de medicamentos dos EUA), pela openFDA.

Fonte: https://open.fda.gov (rótulos de medicamentos, endpoint drug/label). Dados públicos.
Só o nome da substância é enviado na busca: nada do paciente sai do app.
Cada bula consultada fica guardada (tabela farmaco_cache) e é renovada depois de 60 dias.
As bulas são dos EUA e em inglês; alguns remédios vendidos no Brasil (ex.: dipirona) não têm bula lá.
"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import timedelta

from core.config import segredo
from core.tempo import agora, para_datetime

URL = "https://api.fda.gov/drug/label.json"
FONTE = "openFDA (bulas oficiais da FDA, EUA)"
AVISO_FONTE = ("A própria openFDA avisa que seus dados não são validados para decisões sobre tratamento: "
               "por isso o app só sinaliza para conferir.")
VALIDADE = timedelta(days=60)
VALIDADE_SEM_BULA = timedelta(days=15)
_MAX_TEXTO = 30000
ESPERA_APOS_FALHA = timedelta(minutes=10)
_falhas_recentes: dict[str, object] = {}   # substância -> quando falhou (vale para todo o servidor)


@dataclass
class Bula:
    chave: str                       # substância em inglês, ex.: "simvastatin"
    encontrada: bool = False
    generico: str = ""               # nome na bula, ex.: "SIMVASTATIN"
    marca: str = ""
    classes: list[str] = field(default_factory=list)   # classe farmacológica (EPC), ex.: "HMG-CoA Reductase Inhibitor"
    interacoes: str = ""             # seção "Drug Interactions"
    contraindicacoes: str = ""       # seção "Contraindications"
    set_id: str = ""
    versao: str = ""                 # data da bula, AAAAMMDD

    @property
    def data_versao(self) -> str:
        v = self.versao
        return f"{v[6:8]}/{v[4:6]}/{v[:4]}" if len(v) == 8 else ""

    @property
    def link(self) -> str:
        return f"https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?setid={self.set_id}" if self.set_id else ""

    def dados(self) -> dict:
        return {k: getattr(self, k) for k in self.__dataclass_fields__ if k != "chave"}

    @classmethod
    def de_dados(cls, chave: str, d: dict) -> "Bula":
        return cls(chave=chave, **{k: d[k] for k in cls.__dataclass_fields__ if k in d and k != "chave"})


class ErroBula(Exception):
    pass


def _texto(item: dict, campo: str) -> str:
    return " ".join(item.get(campo) or [])[:_MAX_TEXTO]


def _nome(item: dict) -> str:
    nomes = (item.get("openfda") or {}).get("generic_name") or []
    return nomes[0].lower() if nomes else ""


def _sozinha(item: dict) -> bool:
    """Produto com uma substância só (pela lista oficial de substâncias da bula)."""
    nome = _nome(item)
    subs = (item.get("openfda") or {}).get("substance_name") or []
    return len(subs) <= 1 and " and " not in nome and "," not in nome and " - " not in nome


def _aceitavel(item: dict, chave: str) -> bool:
    """Só a bula da substância sozinha: a de um produto combinado traria interações da outra substância."""
    return chave in _nome(item) and _sozinha(item)


def _escolher(resultados: list[dict], chave: str) -> dict | None:
    """Prefere a bula da substância sozinha, com seção de interações, e a mais recente."""
    validos = [i for i in resultados if _aceitavel(i, chave)]
    if not validos:
        return None
    return max(validos, key=lambda i: (bool(i.get("drug_interactions")),
                                       _nome(i).startswith(chave), i.get("effective_time") or ""))


def _classes(resultados: list[dict], chave: str) -> list[str]:
    """Classe farmacológica (EPC) juntando as bulas da substância sozinha: nem toda bula traz esse campo."""
    vistas: list[str] = []
    for i in resultados:
        if _aceitavel(i, chave):
            for c in (i.get("openfda") or {}).get("pharm_class_epc") or []:
                c = c.replace(" [EPC]", "").strip()
                if c not in vistas and "allergen" not in c.lower():
                    vistas.append(c)
    return vistas


def _consultar(busca: str, limite: int, tempo_limite: float, api: str | None = None) -> list[dict]:
    params = {"search": busca, "limit": str(limite)}
    if api:
        params["api_key"] = api
    pedido = urllib.request.Request(f"{URL}?{urllib.parse.urlencode(params)}",
                                    headers={"User-Agent": "DoseCerta/1.0"})
    try:
        with urllib.request.urlopen(pedido, timeout=tempo_limite) as r:
            return json.load(r).get("results") or []
    except urllib.error.HTTPError as erro:
        if erro.code == 404:          # a openFDA responde 404 quando não acha nada
            return []
        raise ErroBula(f"openFDA respondeu {erro.code}") from erro
    except (urllib.error.URLError, TimeoutError, ValueError) as erro:
        raise ErroBula("sem conexão com a openFDA") from erro


def buscar_na_fda(chave: str, tempo_limite: float = 12.0, api: str | None = None) -> Bula:
    termo = f'openfda.generic_name:"{chave.replace(chr(34), "")}"'
    resultados = _consultar(termo, 50, tempo_limite, api)
    item = _escolher(resultados, chave)
    if not item:
        return Bula(chave=chave)
    o = item.get("openfda") or {}
    classes = _classes(resultados, chave)
    if not classes:  # nem toda bula traz a classe: procura uma que traga
        classes = _classes(_consultar(f"{termo} AND _exists_:openfda.pharm_class_epc", 20, tempo_limite, api), chave)
    return Bula(
        chave=chave, encontrada=True, generico=(o.get("generic_name") or [""])[0],
        marca=(o.get("brand_name") or [""])[0],
        classes=classes,
        interacoes=_texto(item, "drug_interactions"), contraindicacoes=_texto(item, "contraindications"),
        set_id=item.get("set_id") or "", versao=item.get("effective_time") or "",
    )


def obter(repo, chaves: list[str], buscar: bool = True) -> tuple[dict[str, Bula], list[str]]:
    """Bulas das substâncias. Usa a cópia guardada; busca na openFDA o que falta ou venceu.

    Devolve (bulas, falhas): falhas = substâncias que não deu para consultar agora.
    Com buscar=False, só usa o que já está guardado (para telas que não podem esperar a internet).
    """
    chaves = sorted({c for c in chaves if c})
    try:
        guardadas = repo.farmaco_cache(chaves)
    except Exception:  # arquivo database/20 ainda não rodado
        guardadas = {}
    bulas, falhas, buscar_agora, momento = {}, [], [], agora()
    for c in chaves:
        g = guardadas.get(c)
        if g:
            bula = Bula.de_dados(c, g["dados"])
            validade = VALIDADE if bula.encontrada else VALIDADE_SEM_BULA
            if not buscar or momento - para_datetime(g["buscado_em"]) < validade:
                bulas[c] = bula
                continue
        quando = _falhas_recentes.get(c)
        if buscar and not (quando and momento - quando < ESPERA_APOS_FALHA):
            buscar_agora.append(c)
        elif g:
            bulas[c] = Bula.de_dados(c, g["dados"])  # vencida, mas a openFDA falhou há pouco
        elif buscar:
            falhas.append(c)  # falhou há pouco: não fica esperando a openFDA de novo
    if not buscar_agora:
        return bulas, falhas

    api = segredo("OPENFDA_API_KEY")  # lido aqui, fora das consultas paralelas

    def tentar(c):
        try:
            return c, buscar_na_fda(c, api=api)
        except ErroBula:
            return c, None

    with ThreadPoolExecutor(max_workers=4) as grupo:   # até 4 consultas ao mesmo tempo
        for c, bula in grupo.map(tentar, buscar_agora):
            if bula is None:
                _falhas_recentes[c] = momento
                if g := guardadas.get(c):
                    bulas[c] = Bula.de_dados(c, g["dados"])  # vencida, mas melhor que nada
                else:
                    falhas.append(c)
                continue
            bulas[c] = bula
            _falhas_recentes.pop(c, None)
            try:
                repo.guardar_farmaco(c, bula.dados())
            except Exception:
                pass
    return bulas, falhas
