"""Verificador de segurança medicamentosa.

Aponta, para conferência de um profissional de saúde (médico ou farmacêutico):
  * remédio cadastrado duas vezes;
  * o mesmo princípio ativo em remédios diferentes (ex.: genérico + comercial, ou combinado);
  * remédio que combina com uma alergia cadastrada (inclusive do mesmo grupo, ex.: penicilinas);
  * remédios do mesmo grupo farmacológico (classe da FDA);
  * bula oficial (FDA) de um remédio que cita outro remédio da lista nas seções de interações
    ou contraindicações.

O app NÃO decide que uma combinação é proibida nem recomenda mudar ou parar remédios:
só sinaliza o que vale conferir, mostrando de onde veio a informação.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from core.farmacos import GRUPOS_ALERGIA, conhecida, em_ingles, normalizar, substancias
from core.modelos import Medicamento
from services import bulas as fonte_bulas

AVISO = ("Estes sinais servem para conferir com o médico ou o farmacêutico. Eles não querem dizer que uma "
         "combinação é proibida ou perigosa no seu caso. Não pare, não troque e não mude a dose de nenhum "
         "remédio por conta própria.")

TIPOS = {  # ordem de exibição
    "alergia": ("Alergia cadastrada", ":material/allergy:"),
    "duplicidade": ("Remédio cadastrado mais de uma vez", ":material/content_copy:"),
    "principio": ("Mesmo princípio ativo", ":material/science:"),
    "interacao": ("Interação citada em bula", ":material/compare_arrows:"),
    "classe": ("Mesmo grupo farmacológico", ":material/category:"),
}

SECOES = {"interacoes": "Interações medicamentosas", "contraindicacoes": "Contraindicações"}


@dataclass
class ItemMed:
    med: Medicamento
    substancias: list[str]           # em português, sem acento: ["losartana", "hidroclorotiazida"]

    @property
    def ingles(self) -> list[str]:
        return [em_ingles(s) for s in self.substancias]


@dataclass
class Trecho:
    fonte: str
    texto: str
    link: str = ""


@dataclass
class Sinal:
    tipo: str
    texto: str
    meds: list[str]
    chave: str
    trechos: list[Trecho] = field(default_factory=list)
    conferido: dict | None = None
    resumo: str = ""                 # versão curta (PDF); vazio = usa o texto

    @property
    def curto(self) -> str:
        return self.resumo or self.texto

    @property
    def titulo(self) -> str:
        return TIPOS[self.tipo][0]

    @property
    def icone(self) -> str:
        return TIPOS[self.tipo][1]


@dataclass
class Resultado:
    sinais: list[Sinal]
    sem_principio: list[Medicamento]      # não deu para saber a substância
    sem_bula: list[str]                   # substâncias sem bula na FDA (ex.: dipirona)
    falhas: list[str]                     # substâncias que não deu para consultar agora
    alergias: list[str]
    tem_bulas: bool = True                # falso quando nada foi consultado na FDA

    @property
    def pendentes(self) -> list[Sinal]:
        return [s for s in self.sinais if not s.conferido]

    @property
    def conferidos(self) -> list[Sinal]:
        return [s for s in self.sinais if s.conferido]


def nome_substancia(s: str) -> str:
    """"vitamina d3" -> "Vitamina D3"; "acido folico" -> "Acido folico"."""
    partes = [p.upper() if (len(p) <= 3 and any(c.isdigit() for c in p)) or len(p) == 1 or p == "aas" else p
              for p in s.split()]
    texto = " ".join(partes)
    return texto[:1].upper() + texto[1:]


def itens(meds: list[Medicamento]) -> list[ItemMed]:
    lista = []
    for m in meds:
        base = m.principio_ativo.strip() or (m.nome if conhecida(m.nome) else "")
        lista.append(ItemMed(m, substancias(base) if base else []))
    return lista


def _chave(tipo: str, meds: list[Medicamento], extra: str = "") -> str:
    return f"{tipo}:{'|'.join(sorted(m.id for m in meds))}:{extra}"[:300]


def _nomes(meds: list[Medicamento]) -> list[str]:
    return [m.nome_completo for m in meds]


def _lista(nomes: list[str]) -> str:
    return nomes[0] if len(nomes) == 1 else ", ".join(nomes[:-1]) + " e " + nomes[-1]


# ---------- trechos de bula ----------
def _padrao(termo: str) -> re.Pattern | None:
    termo = termo.strip().lower()
    if len(termo) < 4:
        return None
    partes = [r"(?:2|ii)" if p in ("2", "ii") else re.escape(p) for p in re.split(r"[\s-]+", termo)]
    return re.compile(r"\b" + r"[\s-]+".join(partes) + r"(?:s|es)?\b", re.I)


def _frase(texto: str, ini: int, fim: int, limite: int = 360) -> str:
    a = max(texto.rfind(". ", 0, ini) + 2, texto.rfind("• ", 0, ini) + 2, 0)
    b = texto.find(". ", fim)
    b = len(texto) if b < 0 else b + 1
    a = max(a, ini - limite // 2)
    b = min(b, fim + limite // 2)
    trecho = re.sub(r"\s+", " ", texto[a:b]).strip()
    return ("…" if a > 0 and texto[a - 2:a] != ". " else "") + trecho + ("…" if b < len(texto) and not trecho.endswith(".") else "")


def _citacao(bula: fonte_bulas.Bula, termos: list[str]) -> list[tuple[str, str]]:
    """Primeira frase de cada seção que cita um dos termos: [(seção, frase)]."""
    achados = []
    for campo, secao in SECOES.items():
        texto = getattr(bula, campo)
        if not texto:
            continue
        for termo in termos:
            if (p := _padrao(termo)) and (m := p.search(texto)):
                achados.append((secao, _frase(texto, m.start(), m.end())))
                break
    return achados


def _fonte(bula: fonte_bulas.Bula, secao: str) -> str:
    data = f", versão de {bula.data_versao}" if bula.data_versao else ""
    return f"Bula FDA de {bula.generico or bula.chave.upper()}{data}, seção “{secao}”"


# ---------- verificação ----------
def verificar(meds: list[Medicamento], alergias: list[str], bulas: dict[str, fonte_bulas.Bula]) -> list[Sinal]:
    lista = itens(meds)
    sinais: list[Sinal] = []

    # 1. mesmo nome cadastrado mais de uma vez
    por_nome: dict[str, list[Medicamento]] = {}
    for m in meds:
        por_nome.setdefault(normalizar(m.nome), []).append(m)
    for grupo in por_nome.values():
        if len(grupo) > 1:
            sinais.append(Sinal("duplicidade", f"{grupo[0].nome} aparece {len(grupo)} vezes na lista de remédios "
                                f"({_lista(_nomes(grupo))}). Pode ser proposital (ex.: doses diferentes em "
                                "horários diferentes) ou um cadastro repetido.", _nomes(grupo), _chave("duplicidade", grupo)))
    mesmo_nome = {frozenset(m.id for m in g) for g in por_nome.values() if len(g) > 1}

    # 2. mesma substância em remédios diferentes
    por_sub: dict[str, list[tuple[Medicamento, str]]] = {}
    for it in lista:
        for s in it.substancias:
            por_sub.setdefault(em_ingles(s), []).append((it.med, s))
    for en, ocorr in por_sub.items():
        grupo = list({m.id: m for m, _ in ocorr}.values())
        if len(grupo) < 2 or frozenset(m.id for m in grupo) in mesmo_nome:
            continue
        sub = nome_substancia(ocorr[0][1])
        sinais.append(Sinal("principio", f"{_lista(_nomes(grupo))} têm o mesmo princípio ativo: {sub}. "
                            "Somando os remédios, a quantidade da substância pode ficar maior que a prevista.",
                            _nomes(grupo), _chave("principio", grupo, en)))

    # 3. alergias
    for alergia in alergias:
        a = normalizar(alergia)
        if len(a) < 3:
            continue
        grupos = [g for g in GRUPOS_ALERGIA
                  if any(re.search(rf"\b{re.escape(p)}\b", a) for p in g["palavras"]) or a in g["palavras"]]
        for it in lista:
            motivo = None
            nome = normalizar(it.med.nome)
            for s in it.substancias:
                if s == a or (len(s) >= 4 and re.search(rf"\b{re.escape(s)}\b", a)):
                    motivo = f"{it.med.nome_completo} contém {nome_substancia(s)}, e “{alergia}” está na sua lista de alergias."
                    break
            if not motivo and len(a) >= 4 and re.search(rf"\b{re.escape(a)}\b", nome):
                motivo = f"O nome {it.med.nome_completo} combina com “{alergia}”, que está na sua lista de alergias."
            if not motivo:
                for g in grupos:
                    for s in it.substancias:
                        b = bulas.get(em_ingles(s))
                        classes = " | ".join(b.classes).lower() if b else ""
                        mesmo = em_ingles(s) in {em_ingles(x) for x in g["substancias"]}
                        if mesmo and len(g["substancias"]) <= 2 and not g["classes"]:  # grupo de uma substância só
                            motivo = (f"{it.med.nome_completo} contém {nome_substancia(s)}, a mesma substância de "
                                      f"“{alergia}”, que está na sua lista de alergias.")
                        elif mesmo or any(c in classes for c in g["classes"]):
                            motivo = (f"{it.med.nome_completo} contém {nome_substancia(s)}, do grupo {g['nome']}, "
                                      f"relacionado à alergia cadastrada “{alergia}”. Pode haver reação cruzada.")
                        if motivo:
                            break
                    if motivo:
                        break
            if not motivo and len(a) >= 4:
                for s in it.substancias:
                    if a in s:  # ex.: alergia "amoxi" e substância "amoxicilina"
                        motivo = (f"{it.med.nome_completo} contém {nome_substancia(s)}, parecido com “{alergia}”, "
                                  "que está na sua lista de alergias.")
                        break
            if motivo:
                sinais.append(Sinal("alergia", motivo, [it.med.nome_completo], _chave("alergia", [it.med], a)))

    # 4. bula de um remédio que cita outro da lista (interações / contraindicações)
    pares: dict[tuple[str, str], Sinal] = {}
    quem_cita: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for x in lista:
        for y in lista:
            if x.med.id == y.med.id:
                continue
            comuns = set(x.ingles) & set(y.ingles)
            for pt_x, sx in zip(x.substancias, x.ingles):
                bx = bulas.get(sx)
                if not bx or not bx.encontrada:
                    continue
                for sy in y.ingles:
                    if sy in comuns:
                        continue
                    by = bulas.get(sy)
                    termos = [sy] + (list(by.classes) if by and by.encontrada else [])
                    for secao, frase in _citacao(bx, termos):
                        par = tuple(sorted((x.med.id, y.med.id)))
                        s = pares.get(par)
                        if not s:
                            meds_par = [x.med, y.med] if par[0] == x.med.id else [y.med, x.med]
                            s = pares[par] = Sinal("interacao", "", _nomes(meds_par), _chave("interacao", meds_par))
                        direcao = (pt_x, x.med.nome_completo, y.med.nome_completo)
                        if direcao not in quem_cita.setdefault(par, []):
                            quem_cita[par].append(direcao)
                        if len(s.trechos) < 4:
                            s.trechos.append(Trecho(_fonte(bx, secao), frase, bx.link))
    for par, s in pares.items():
        frases = [f"a bula oficial da substância {nome_substancia(sub)} (de {a}) cita {b} ou o grupo dele"
                  for sub, a, b in quem_cita[par]]
        s.resumo = _lista(frases)[0].upper() + _lista(frases)[1:] + "."
        s.texto = (_lista(frases)[0].upper() + _lista(frases)[1:] + " ao falar de interações ou contraindicações. "
                   "Isso não quer dizer que a combinação seja proibida; muitas vezes ela é usada com "
                   "acompanhamento. Vale conferir com o profissional.")
    sinais.extend(pares.values())

    # 5. mesmo grupo farmacológico (classe da FDA), substâncias diferentes
    por_classe: dict[str, dict[str, Medicamento]] = {}
    subs_por_classe: dict[str, set[str]] = {}
    for it in lista:
        for s in it.ingles:
            b = bulas.get(s)
            for c in (b.classes if b and b.encontrada else []):
                por_classe.setdefault(c, {})[it.med.id] = it.med
                subs_por_classe.setdefault(c, set()).add(s)
    vistos: set[frozenset] = set()
    for c, grupo_d in por_classe.items():
        grupo = list(grupo_d.values())
        ids = frozenset(grupo_d)
        if len(grupo) < 2 or len(subs_por_classe[c]) < 2 or ids in vistos:
            continue
        vistos.add(ids)
        sinais.append(Sinal("classe", f"{_lista(_nomes(grupo))} são do mesmo grupo farmacológico "
                            f"(classe da FDA: “{c}”). Às vezes isso é proposital; às vezes é uma duplicidade "
                            "de tratamento.", _nomes(grupo), _chave("classe", grupo, c.lower()[:80])))

    ordem = list(TIPOS)
    return sorted(sinais, key=lambda s: ordem.index(s.tipo))


def carregar(repo, meds: list[Medicamento], alergias: list[str], buscar: bool = True) -> Resultado:
    """Junta tudo: substâncias, bulas (guardadas ou da openFDA) e o que já foi conferido."""
    lista = itens(meds)
    chaves = sorted({en for it in lista for en in it.ingles})
    bulas, falhas = fonte_bulas.obter(repo, chaves, buscar=buscar)
    sinais = verificar(meds, alergias, bulas)
    try:
        conferidos = {c["chave"]: c for c in repo.listar_conferencias()}
    except Exception:  # arquivo database/20 ainda não rodado
        conferidos = {}
    for s in sinais:
        s.conferido = conferidos.get(s.chave)
    pt = {em_ingles(s): s for it in lista for s in it.substancias}
    return Resultado(
        sinais=sinais, sem_principio=[it.med for it in lista if not it.substancias],
        sem_bula=sorted(nome_substancia(pt[c]) for c, b in bulas.items() if not b.encontrada),
        falhas=sorted(nome_substancia(pt[c]) for c in falhas), alergias=list(alergias),
        tem_bulas=bool(bulas),
    )
