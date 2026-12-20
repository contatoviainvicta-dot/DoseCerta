"""Nomes de substâncias: português (DCB) -> inglês (como aparecem nas bulas da FDA).

Só entram aqui os nomes que mudam de uma língua para a outra. Quando o nome é igual
(ex.: atenolol, captopril, tramadol), o app usa o próprio nome digitado.
Também ficam aqui os grupos usados para conferir alergias.
"""
from __future__ import annotations

import re
import unicodedata

PT_EN = {
    # dor, febre e inflamação
    "acido acetilsalicilico": "aspirin", "aas": "aspirin", "paracetamol": "acetaminophen",
    "dipirona": "metamizole", "metamizol": "metamizole", "ibuprofeno": "ibuprofen",
    "diclofenaco": "diclofenac", "naproxeno": "naproxen", "cetoprofeno": "ketoprofen",
    "nimesulida": "nimesulide", "celecoxibe": "celecoxib", "etoricoxibe": "etoricoxib",
    "indometacina": "indomethacin", "codeina": "codeine", "morfina": "morphine",
    "oxicodona": "oxycodone", "metadona": "methadone", "buprenorfina": "buprenorphine",
    "fentanila": "fentanyl", "ciclobenzaprina": "cyclobenzaprine", "orfenadrina": "orphenadrine",
    "prednisona": "prednisone", "prednisolona": "prednisolone", "dexametasona": "dexamethasone",
    "hidrocortisona": "hydrocortisone", "betametasona": "betamethasone",
    "metilprednisolona": "methylprednisolone", "deflazacorte": "deflazacort",
    # pressão e coração
    "losartana": "losartan", "valsartana": "valsartan", "olmesartana": "olmesartan",
    "telmisartana": "telmisartan", "candesartana": "candesartan", "irbesartana": "irbesartan",
    "anlodipino": "amlodipine", "nifedipino": "nifedipine", "levanlodipino": "levamlodipine",
    "hidroclorotiazida": "hydrochlorothiazide", "hctz": "hydrochlorothiazide", "clortalidona": "chlorthalidone",
    "indapamida": "indapamide", "furosemida": "furosemide", "espironolactona": "spironolactone",
    "amilorida": "amiloride", "metildopa": "methyldopa", "clonidina": "clonidine",
    "hidralazina": "hydralazine", "digoxina": "digoxin", "amiodarona": "amiodarone",
    "propafenona": "propafenone", "ivabradina": "ivabradine", "isossorbida": "isosorbide",
    "mononitrato de isossorbida": "isosorbide mononitrate", "dinitrato de isossorbida": "isosorbide dinitrate",
    "trimetazidina": "trimetazidine", "sacubitril": "sacubitril", "doxazosina": "doxazosin",
    "prazosina": "prazosin",
    # colesterol
    "sinvastatina": "simvastatin", "atorvastatina": "atorvastatin", "rosuvastatina": "rosuvastatin",
    "pravastatina": "pravastatin", "pitavastatina": "pitavastatin", "lovastatina": "lovastatin",
    "ezetimiba": "ezetimibe", "fenofibrato": "fenofibrate", "ciprofibrato": "ciprofibrate",
    "genfibrozila": "gemfibrozil", "bezafibrato": "bezafibrate",
    # anticoagulantes e antiagregantes
    "varfarina": "warfarin", "rivaroxabana": "rivaroxaban", "apixabana": "apixaban",
    "dabigatrana": "dabigatran", "edoxabana": "edoxaban", "enoxaparina": "enoxaparin",
    "heparina": "heparin", "cilostazol": "cilostazol", "pentoxifilina": "pentoxifylline",
    # diabetes
    "metformina": "metformin", "glibenclamida": "glyburide", "gliclazida": "gliclazide",
    "glimepirida": "glimepiride", "glipizida": "glipizide", "sitagliptina": "sitagliptin",
    "vildagliptina": "vildagliptin", "linagliptina": "linagliptin", "saxagliptina": "saxagliptin",
    "alogliptina": "alogliptin", "dapagliflozina": "dapagliflozin", "empagliflozina": "empagliflozin",
    "canagliflozina": "canagliflozin", "pioglitazona": "pioglitazone", "acarbose": "acarbose",
    "insulina": "insulin", "semaglutida": "semaglutide", "liraglutida": "liraglutide",
    "dulaglutida": "dulaglutide", "tirzepatida": "tirzepatide",
    # tireoide, ossos, vitaminas
    "levotiroxina": "levothyroxine", "metimazol": "methimazole", "tiamazol": "methimazole",
    "propiltiouracila": "propylthiouracil", "alendronato": "alendronate", "risedronato": "risedronate",
    "ibandronato": "ibandronate", "colecalciferol": "cholecalciferol", "vitamina d": "cholecalciferol",
    "vitamina d3": "cholecalciferol", "carbonato de calcio": "calcium carbonate",
    "sulfato ferroso": "ferrous sulfate", "acido folico": "folic acid",
    "cianocobalamina": "cyanocobalamin", "vitamina b12": "cyanocobalamin", "calcitriol": "calcitriol",
    # estômago e intestino
    "omeprazol": "omeprazole", "pantoprazol": "pantoprazole", "esomeprazol": "esomeprazole",
    "lansoprazol": "lansoprazole", "rabeprazol": "rabeprazole", "famotidina": "famotidine",
    "ranitidina": "ranitidine", "domperidona": "domperidone", "metoclopramida": "metoclopramide",
    "bromoprida": "bromopride", "ondansetrona": "ondansetron", "simeticona": "simethicone",
    "lactulose": "lactulose", "loperamida": "loperamide", "mesalazina": "mesalamine",
    "sulfassalazina": "sulfasalazine", "escopolamina": "scopolamine",
    # saúde mental e neurologia
    "sertralina": "sertraline", "fluoxetina": "fluoxetine", "paroxetina": "paroxetine",
    "venlafaxina": "venlafaxine", "desvenlafaxina": "desvenlafaxine", "duloxetina": "duloxetine",
    "bupropiona": "bupropion", "mirtazapina": "mirtazapine", "trazodona": "trazodone",
    "amitriptilina": "amitriptyline", "nortriptilina": "nortriptyline", "clomipramina": "clomipramine",
    "imipramina": "imipramine", "vortioxetina": "vortioxetine", "agomelatina": "agomelatine",
    "clonazepam": "clonazepam", "diazepam": "diazepam", "lorazepam": "lorazepam",
    "bromazepam": "bromazepam", "zolpidem": "zolpidem", "quetiapina": "quetiapine",
    "risperidona": "risperidone", "olanzapina": "olanzapine", "aripiprazol": "aripiprazole",
    "ziprasidona": "ziprasidone", "clozapina": "clozapine", "clorpromazina": "chlorpromazine",
    "levomepromazina": "levomepromazine", "litio": "lithium", "carbonato de litio": "lithium carbonate",
    "carbamazepina": "carbamazepine", "oxcarbazepina": "oxcarbazepine",
    "acido valproico": "valproic acid", "valproato": "valproic acid", "divalproato": "divalproex",
    "lamotrigina": "lamotrigine", "topiramato": "topiramate", "fenitoina": "phenytoin",
    "fenobarbital": "phenobarbital", "gabapentina": "gabapentin", "pregabalina": "pregabalin",
    "metilfenidato": "methylphenidate", "lisdexanfetamina": "lisdexamfetamine",
    "donepezila": "donepezil", "memantina": "memantine", "rivastigmina": "rivastigmine",
    "galantamina": "galantamine", "pramipexol": "pramipexole", "ropinirol": "ropinirole",
    "biperideno": "biperiden", "rasagilina": "rasagiline", "flunarizina": "flunarizine",
    "cinarizina": "cinnarizine", "betaistina": "betahistine", "sumatriptana": "sumatriptan",
    "naratriptana": "naratriptan",
    # urologia
    "tansulosina": "tamsulosin", "finasterida": "finasteride", "dutasterida": "dutasteride",
    "sildenafila": "sildenafil", "tadalafila": "tadalafil", "oxibutinina": "oxybutynin",
    "solifenacina": "solifenacin", "mirabegrona": "mirabegron",
    # infecções
    "amoxicilina": "amoxicillin", "ampicilina": "ampicillin", "clavulanato": "clavulanate",
    "penicilina": "penicillin", "benzilpenicilina": "penicillin g", "azitromicina": "azithromycin",
    "claritromicina": "clarithromycin", "eritromicina": "erythromycin", "cefalexina": "cephalexin",
    "cefadroxila": "cefadroxil", "cefuroxima": "cefuroxime", "ceftriaxona": "ceftriaxone",
    "ciprofloxacino": "ciprofloxacin", "levofloxacino": "levofloxacin", "moxifloxacino": "moxifloxacin",
    "norfloxacino": "norfloxacin", "sulfametoxazol": "sulfamethoxazole", "trimetoprima": "trimethoprim",
    "nitrofurantoina": "nitrofurantoin", "metronidazol": "metronidazole", "doxiciclina": "doxycycline",
    "clindamicina": "clindamycin", "fluconazol": "fluconazole", "itraconazol": "itraconazole",
    "aciclovir": "acyclovir", "valaciclovir": "valacyclovir", "oseltamivir": "oseltamivir",
    "ivermectina": "ivermectin", "albendazol": "albendazole", "hidroxicloroquina": "hydroxychloroquine",
    "rifampicina": "rifampin", "isoniazida": "isoniazid",
    # alergia e respiração
    "loratadina": "loratadine", "desloratadina": "desloratadine", "cetirizina": "cetirizine",
    "levocetirizina": "levocetirizine", "fexofenadina": "fexofenadine", "bilastina": "bilastine",
    "dexclorfeniramina": "dexchlorpheniramine", "prometazina": "promethazine", "hidroxizina": "hydroxyzine",
    "montelucaste": "montelukast", "salbutamol": "albuterol", "budesonida": "budesonide",
    "formoterol": "formoterol", "salmeterol": "salmeterol", "fluticasona": "fluticasone",
    "beclometasona": "beclomethasone", "tiotropio": "tiotropium", "brometo de tiotropio": "tiotropium",
    "ipratropio": "ipratropium", "teofilina": "theophylline",
    # hormônios e outros
    "etinilestradiol": "ethinyl estradiol", "levonorgestrel": "levonorgestrel",
    "drospirenona": "drospirenone", "desogestrel": "desogestrel", "estradiol": "estradiol",
    "progesterona": "progesterone", "medroxiprogesterona": "medroxyprogesterone",
    "ciproterona": "cyproterone", "testosterona": "testosterone", "alopurinol": "allopurinol",
    "colchicina": "colchicine", "febuxostate": "febuxostat", "metotrexato": "methotrexate",
    "leflunomida": "leflunomide", "tamoxifeno": "tamoxifen", "anastrozol": "anastrozole",
    "letrozol": "letrozole", "ciclosporina": "cyclosporine", "tacrolimo": "tacrolimus",
    "micofenolato": "mycophenolate", "azatioprina": "azathioprine", "levodopa": "levodopa",
    "carbidopa": "carbidopa", "benserazida": "benserazide",
}

# palavras de sal/forma que não mudam a substância (ex.: "cloridrato de metformina")
_SAIS = {
    "cloridrato", "dicloridrato", "maleato", "besilato", "mesilato", "succinato", "tartarato", "fumarato",
    "hemifumarato", "citrato", "bromidrato", "valerato", "acetato", "potassica", "potassico", "sodica",
    "sodico", "potassio", "sodio", "calcica", "calcico", "magnesica", "magnesico", "monoidratado", "monoidratada", "di", "hidratado",
    "hidratada", "triidratado", "triidratada", "hiclato", "medoxomila", "cilexetila", "dipropionato",
    "propionato", "furoato", "xinafoato", "fosfato", "sulfato", "nitrato", "oxalato", "de", "do", "da",
}

# separa por + / , ; e pelas palavras "e"/"com" entre dois nomes ("vitamina e" continua uma substância só)
_SEPARA = re.compile(r"\s*(?:\+|/|,|;)\s*|(?<=\w{3})\s+(?:e|com)\s+(?=\w{3})")


def normalizar(txt: str) -> str:
    """Minúsculas, sem acento e sem pontuação: "Ácido Fólico" -> "acido folico"."""
    s = unicodedata.normalize("NFKD", txt or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9+/,; ]", " ", s)).strip()


def _sem_sal(nome: str) -> str:
    if nome in PT_EN:
        return nome
    resto = " ".join(p for p in nome.split() if p not in _SAIS) or nome
    primeira = resto.split()[0]
    if resto not in PT_EN and len(primeira) >= 5 and primeira in PT_EN:  # "insulina humana nph" -> "insulina"
        return primeira
    return resto


def substancias(texto: str) -> list[str]:
    """Separa "Losartana potássica + Hidroclorotiazida" em ["losartana", "hidroclorotiazida"]."""
    vistos: list[str] = []
    for parte in _SEPARA.split(normalizar(texto)):
        parte = parte.strip()
        if len(parte) < 3:
            continue
        s = _sem_sal(parte)
        if s not in vistos:
            vistos.append(s)
    return vistos


def em_ingles(substancia: str) -> str:
    """Nome usado na busca da openFDA."""
    return PT_EN.get(substancia, substancia)


def conhecida(nome: str) -> str | None:
    """Se o nome digitado já é uma substância conhecida (ex.: "Losartana"), devolve ela."""
    s = substancias(nome)
    return s[0] if len(s) == 1 and s[0] in PT_EN else None


# Grupos para conferir alergias: palavras que a pessoa costuma escrever -> substâncias do grupo
# e trechos da classe farmacológica da FDA (campo "pharm_class_epc") que indicam o mesmo grupo.
GRUPOS_ALERGIA = [
    {"nome": "das penicilinas", "palavras": ["penicilina", "penicilinas", "betalactamico", "betalactamicos"],
     "substancias": ["penicilina", "benzilpenicilina", "amoxicilina", "ampicilina", "oxacilina", "piperacilina"],
     "classes": ["penicillin"]},
    {"nome": "das cefalosporinas", "palavras": ["cefalosporina", "cefalosporinas"],
     "substancias": ["cefalexina", "cefadroxila", "cefuroxima", "ceftriaxona", "cefazolina"],
     "classes": ["cephalosporin"]},
    {"nome": "das sulfas (antibióticos)", "palavras": ["sulfa", "sulfas", "sulfonamida", "sulfonamidas"],
     "substancias": ["sulfametoxazol", "sulfadiazina", "sulfassalazina"],
     "classes": ["sulfonamide antibacterial"]},
    {"nome": "dos anti-inflamatórios (AINEs)", "palavras": ["aine", "aines", "anti inflamatorio", "anti inflamatorios",
                                                         "antiinflamatorio", "antiinflamatorios"],
     "substancias": ["ibuprofeno", "diclofenaco", "naproxeno", "cetoprofeno", "nimesulida", "meloxicam",
                     "piroxicam", "celecoxibe", "etoricoxibe", "indometacina", "acido acetilsalicilico"],
     "classes": ["nonsteroidal anti-inflammatory"]},
    {"nome": "AAS", "palavras": ["aas", "aspirina", "acido acetilsalicilico"],
     "substancias": ["acido acetilsalicilico"], "classes": []},
    {"nome": "dipirona", "palavras": ["dipirona", "metamizol"], "substancias": ["dipirona", "metamizol"], "classes": []},
    {"nome": "das quinolonas", "palavras": ["quinolona", "quinolonas", "fluoroquinolona", "fluoroquinolonas"],
     "substancias": ["ciprofloxacino", "levofloxacino", "moxifloxacino", "norfloxacino"],
     "classes": ["quinolone"]},
    {"nome": "dos macrolídeos", "palavras": ["macrolideo", "macrolideos"],
     "substancias": ["azitromicina", "claritromicina", "eritromicina"], "classes": ["macrolide"]},
    {"nome": "dos opioides", "palavras": ["opioide", "opioides", "opiaceo", "opiaceos"],
     "substancias": ["codeina", "tramadol", "morfina", "oxicodona", "metadona", "fentanila"],
     "classes": ["opioid agonist"]},
]

ALERGIAS_COMUNS = ["Penicilina", "Sulfa", "Dipirona", "AAS", "Anti-inflamatórios (AINEs)", "Cefalosporinas",
                   "Quinolonas", "Codeína"]
