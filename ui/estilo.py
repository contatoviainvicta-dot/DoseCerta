"""CSS do app: paleta e tamanho do texto vêm do perfil."""
import streamlit as st

from core.config import PALETAS, TAMANHOS_FONTE
from core.modelos import Perfil

_FONTE = "https://fonts.googleapis.com/css2?family=Atkinson+Hyperlegible:wght@400;700&display=swap"

_CSS = """
@import url('%(fonte_url)s');
:root{%(vars)s}
html{font-size:%(fs)spx}
.stApp{background:var(--bg)}
.stApp,.stApp p,.stApp li,.stApp label,.stApp input,.stApp textarea,.stApp h1,.stApp h2,.stApp h3,.stApp button p,
.stApp [data-testid="stMarkdownContainer"],.dc{font-family:'Atkinson Hyperlegible',system-ui,sans-serif!important}
[data-testid="stHeader"]{background:transparent;height:0}
.block-container{max-width:520px!important;padding:1rem 1rem 9rem!important}
h1,h2,h3{color:var(--ink)}

/* botões grandes e com bom contraste */
.stButton button,.stLinkButton a,.stDownloadButton button,.stFormSubmitButton button{min-height:3.3rem;border-radius:14px;font-weight:700}
.stButton button p,.stLinkButton a p,.stDownloadButton button p,.stFormSubmitButton button p{font-size:1.05rem;font-weight:700}
.stButton button[kind=primary],.stDownloadButton button[kind=primary],.stFormSubmitButton button[kind=primary],.stLinkButton a[kind=primary]{background:var(--p)!important;border-color:var(--p)!important;color:#fff!important}
.stButton button[kind=secondary],.stLinkButton a[kind=secondary],.stFormSubmitButton button[kind=secondary]{background:var(--card);border:2px solid var(--p);color:var(--p)}
.stApp [class*="st-key-ok_"] button[kind]{background:var(--ok)!important;border-color:var(--ok)!important;color:#fff!important}
.stApp [class*="st-key-perigo"] button[kind]{border-color:var(--bad)!important;color:var(--bad)!important}

.stApp button .stMarkdownEllipsis p,.stApp a .stMarkdownEllipsis p{white-space:normal!important;overflow:visible!important;text-overflow:clip!important;line-height:1.2}
.stApp h3{font-size:1.3rem!important;line-height:1.25!important}
/* seletores e interruptores maiores */
.stApp [data-testid="stButtonGroup"] button{min-height:3rem}
.stApp [data-testid="stButtonGroup"] button p{font-size:1rem!important;font-weight:700}
.stApp [data-testid="stButtonGroup"] button[aria-checked="true"]{background:var(--p)!important;border-color:var(--p)!important;color:#fff!important}
.stApp .stCheckbox label p,.stApp [data-testid="stWidgetLabel"] p{font-size:1.05rem!important}
.stApp .stCheckbox label > div:first-of-type{transform:scale(1.45);transform-origin:left center;margin-right:1.1rem}

/* cartões */
[class*="st-key-card"],[class*="st-key-dose_"],[class*="st-key-est_"]{background:var(--card);border:var(--bw) solid var(--line)!important;border-radius:20px!important;box-shadow:var(--sh);padding:1.1rem!important}
[class*="st-key-dose_tomada"]{border-color:var(--ok)!important}
[class*="st-key-dose_atrasada"],[class*="st-key-est_critico"]{border-color:var(--bad)!important}

/* no celular, colunas continuam lado a lado */
.stApp [data-testid="stHorizontalBlock"]{flex-wrap:nowrap!important}
.stApp [data-testid="stColumn"]{min-width:0!important}

/* campos */
.stTextInput input,.stNumberInput input,.stTimeInput input,.stSelectbox div[data-baseweb=select]>div{min-height:3.3rem;font-size:1.05rem}
.stTextInput label p,.stNumberInput label p,.stSelectbox label p,.stTimeInput label p,.stToggle label p{font-weight:700}

/* topo da tela Hoje */
.st-key-topo{position:relative}
.st-key-lembranca{display:none!important}
.st-key-aa{position:absolute;top:1rem;right:1rem;width:auto!important;z-index:2}
.st-key-aa button{background:rgba(255,255,255,.14)!important;border:2px solid #fff!important;color:#fff!important;min-width:3.2rem}

/* barra de navegação inferior */
.st-key-nav{position:fixed;bottom:0;left:50%%;transform:translateX(-50%%);width:100%%;max-width:520px;z-index:99;
  background:var(--card);border-top:var(--bw) solid var(--line);padding:.45rem .3rem calc(.6rem + env(safe-area-inset-bottom));gap:.15rem!important}
.st-key-nav [class*="st-key-nav_"]{flex:1 1 0;min-width:0}
.st-key-nav .stButton{width:100%%}
.st-key-nav{flex-wrap:nowrap!important}
.st-key-nav button span[data-has-shortcut]{display:flex!important;flex-direction:column!important;align-items:center;gap:.1rem}
.st-key-nav .stMarkdownEllipsis p{white-space:nowrap}
.st-key-nav button{width:100%%;min-height:4rem;border:none!important;background:transparent!important;color:var(--mu)!important;flex-direction:column;gap:0;padding:.3rem .1rem}
.st-key-nav button p{font-size:12px!important;white-space:nowrap!important;letter-spacing:-.2px}
.st-key-nav button div,.st-key-nav button span{white-space:nowrap!important;max-width:none!important}
.st-key-nav button[kind=primary]{background:var(--ps)!important;color:var(--p)!important}
.st-key-nav [data-testid="stIconMaterial"]{font-size:1.7rem}

/* calendário */
.st-key-cal_topo{flex-wrap:nowrap!important}
.st-key-cal_topo .stMarkdown{flex:1 1 auto;min-width:0}
.stApp .cal-mes{margin:0!important;text-align:center;font-weight:700;font-size:clamp(.95rem,4.3vw,1.15rem)!important;color:var(--ink);white-space:nowrap}
.st-key-cal_topo button{min-height:2.6rem;padding:.2rem .55rem!important}
.cal-cab{display:flex;margin:.2rem 0 0;padding-bottom:.45rem}.cal-cab span{flex:1 1 0;text-align:center;font-weight:700;color:var(--mu);font-size:.85rem}
[class*="st-key-cal_sem_"]{flex-wrap:nowrap!important;gap:3px!important}
.st-key-card_calendario{gap:.35rem!important}
[class*="st-key-cald_"]{flex:1 1 0!important;min-width:0!important;width:auto!important}
[class*="st-key-cald_"] .stButton,[class*="st-key-cald_"] button{width:100%%!important}
[class*="st-key-cald_"] button{min-height:3.3rem;padding:.15rem 0!important;border-radius:12px!important;border:1px solid transparent!important;
  background:transparent!important;color:var(--ink)!important;box-shadow:none!important}
[class*="st-key-cald_"] button p{margin:0!important;line-height:1.15!important;font-size:1rem!important;font-weight:700}
[class*="st-key-cald_"] button p+p{font-size:.68rem!important;font-weight:400;letter-spacing:-1px;white-space:nowrap}
[class*="st-key-cald_"] [data-testid="stMarkdownContainer"]{display:flex;flex-direction:column;align-items:center}
[class*="st-key-cald_ok_"] button{background:var(--oks)!important}
[class*="st-key-cald_falta_"] button{background:var(--bads)!important}
[class*="st-key-cald_hoje_"] button{border:2px solid var(--p)!important}
[class*="st-key-cald_sel_"] button{background:var(--p)!important;color:#fff!important}
[class*="st-key-cald_"][class*="_f_"] button{opacity:.42}
.cal-amostra{display:inline-block;width:14px;height:14px;border-radius:4px;vertical-align:-2px}
.cal-amostra.ok{background:var(--oks)}.cal-amostra.falta{background:var(--bads)}
.cal-item{display:flex;gap:.6rem;align-items:flex-start;padding:.45rem 0;border-bottom:1px solid var(--line)}
.stApp .cal-hora{color:var(--p);min-width:3rem}

/* mapa de rodízio das injeções */
.apl-mapa{width:100%%;border-collapse:separate;border-spacing:4px;margin:.4rem 0;font-size:.92rem}
.apl-mapa th{text-align:left;font-weight:700;color:var(--ink);padding:.2rem .3rem}
.apl-mapa td{background:var(--ps);border-radius:10px;padding:.45rem .5rem;text-align:center;color:var(--ink)}
.apl-mapa td:empty{background:transparent}
.apl-mapa td.perto{background:var(--was);color:var(--wa);font-weight:700}

/* botão flutuante */
.st-key-fab{position:fixed;right:max(1rem,calc(50vw - 244px));bottom:calc(6.2rem + env(safe-area-inset-bottom));z-index:98;width:auto!important}
.st-key-fab button{min-height:4rem;border-radius:999px;padding:0 1.4rem;box-shadow:0 6px 18px rgba(0,0,0,.25)}

/* alarme: o player fica escondido */
.st-key-alarme{position:absolute;width:1px;height:1px;overflow:hidden;opacity:0}

/* tela de entrada */
.dc-login{text-align:center;padding:2rem 0 1.2rem}
.dc-logo{width:5rem;height:5rem;margin:0 auto .8rem;border-radius:24px;background:var(--p);color:#fff;display:flex;align-items:center;justify-content:center}
.stApp .dc-login h1{font-size:2.2rem!important;margin:0;padding:0;color:var(--p)}
.stApp .dc-login p{color:var(--mu);font-size:1.15rem;margin:.2rem 0 0}
.st-key-card_conta .dc-mu{word-break:break-all}

/* componentes em HTML */
.dc-top{background:var(--p);color:#fff;border-radius:22px;padding:1.3rem 1.2rem 1.2rem}
.dc-top p,.dc-top h1{color:#fff!important;margin:0}
.stApp .dc-top h1{font-size:1.75rem!important;line-height:1.15;padding:0}
.dc-top .data{margin-top:.5rem}
.dc-prog{background:var(--card);border-radius:16px;padding:1rem;margin-top:1rem;color:var(--ink)}
.dc-prog p{color:var(--ink)!important}
.stApp .dc-big{font-size:1.4rem!important;font-weight:700;line-height:1.2;margin:.3rem 0 .7rem!important}
.dc-bar{height:16px;border-radius:8px;background:var(--ps);overflow:hidden}
.dc-bar>i{display:block;height:100%%;border-radius:8px;background:var(--ok)}
.dc-bar.fina{height:12px}
.dc-mu{color:var(--mu)!important}
.dc-row{display:flex;justify-content:space-between;align-items:center;gap:.6rem;flex-wrap:wrap}
.dc-chip{display:inline-flex;align-items:center;gap:.35rem;font-weight:700;border-radius:999px;padding:.15rem .75rem;background:var(--ps);color:var(--p);white-space:nowrap}
.dc-chip.ok{background:var(--oks);color:var(--ok)}.dc-chip.wa{background:var(--was);color:var(--wa)}.dc-chip.bad{background:var(--bads);color:var(--bad)}
.dc-badge{display:inline-flex;align-items:center;gap:.5rem;border-radius:12px;padding:.5rem .75rem;font-weight:700}
.dc-badge.ok{background:var(--oks);color:var(--ok)}.dc-badge.atencao{background:var(--was);color:var(--wa)}.dc-badge.critico{background:var(--bads);color:var(--bad)}
.stApp .dc-hora{font-weight:700;font-size:1.15rem!important;color:var(--p)}
.stApp .dc-nome{font-size:1.35rem!important;font-weight:700;line-height:1.2;margin:.35rem 0 .1rem!important;color:var(--ink)}
.dc-aviso{border-radius:18px;padding:.9rem 1rem;display:flex;gap:.7rem;align-items:flex-start;font-weight:700;background:var(--bads);color:var(--bad)}
.dc-aviso.ok{background:var(--oks);color:var(--ok)}.dc-aviso.wa{background:var(--was);color:var(--wa)}
.dc-aviso p{color:inherit!important;margin:0}
.dc-aviso svg{flex:none}
.dc-alerta{display:flex;gap:.7rem;align-items:flex-start;padding:.6rem .1rem .6rem .75rem;margin-top:.55rem;border-left:4px solid var(--wa)}
.dc-alerta.bad{border-left-color:var(--bad)}.dc-alerta.bad svg{color:var(--bad)}.dc-alerta.wa svg{color:var(--wa)}
.dc-alerta svg{flex:none;margin-top:.1rem}.dc-alerta p{margin:0;line-height:1.35}.dc-alerta .dc-mu{font-size:.9rem}
.dc-turno{display:flex;align-items:center;gap:.6rem;margin:1.2rem 0 .2rem}
.stApp .dc-turno h2{font-size:1.3rem!important;margin:0;padding:0}
.dc-turno svg{color:var(--p)}
.dc-turno>span{margin-left:auto}
.stApp .dc-titulo h1{font-size:1.75rem!important;line-height:1.15;padding:0;margin:0}
.dc-prem{display:inline-flex;align-items:center;gap:.35rem;background:var(--was);color:var(--wa);font-weight:700;border-radius:999px;padding:.3rem .75rem}
.dc-avatar{width:4rem;height:4rem;border-radius:50%%;background:var(--ps);color:var(--p);display:flex;align-items:center;justify-content:center;font-weight:700;font-size:1.3rem;flex:none}
.stApp .dc-pct{font-size:2.6rem!important;font-weight:700;color:var(--ok);line-height:1.05}
.dc-legenda{display:flex;gap:1rem;flex-wrap:wrap;font-size:.9rem}
.dc-legenda span{display:flex;align-items:center;gap:.35rem}
.dc-legenda i{width:14px;height:14px;border-radius:3px;display:inline-block}
@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
"""


def aplicar_estilo(perfil: Perfil) -> None:
    cores = PALETAS.get(perfil.paleta, PALETAS["petroleo"])
    variaveis = ";".join(f"--{k}:{v}" for k, v in cores.items())
    css = _CSS % {"fonte_url": _FONTE, "vars": variaveis, "fs": TAMANHOS_FONTE.get(perfil.fonte, 18)}
    st.html(f"<style>{css}</style>")
