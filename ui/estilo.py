"""Design system DoseCerta 2.0: cores e tamanho do texto vêm do perfil (paleta e fonte).

Só a camada visual mora aqui. As telas marcam os elementos com chaves (st.container(key=...))
e classes "dc-*" (ui/componentes.py), e este CSS dá a aparência.
Tokens: cores em PALETAS (core/config.py), tipografia Inter, cartões de 18 px de raio.
"""
import streamlit as st

from core.config import PALETAS, TAMANHOS_FONTE
from core.modelos import Perfil

_FONTE = "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap"

_CSS = """
@import url('%(fonte_url)s');
:root{%(vars)s;--r:18px;--r-sm:12px;--nav-h:4.6rem}
html{font-size:%(fs)spx}
.stApp{background:var(--bg)}
.stApp,:is(.stApp,[role=dialog]) p,:is(.stApp,[role=dialog]) li,:is(.stApp,[role=dialog]) label,:is(.stApp,[role=dialog]) input,:is(.stApp,[role=dialog]) textarea,:is(.stApp,[role=dialog]) h1,:is(.stApp,[role=dialog]) h2,:is(.stApp,[role=dialog]) h3,:is(.stApp,[role=dialog]) h4,:is(.stApp,[role=dialog]) button p,
:is(.stApp,[role=dialog]) [data-testid="stMarkdownContainer"],.dc,:is(.stApp,[role=dialog]) [data-baseweb]{font-family:'Inter',system-ui,-apple-system,'Segoe UI',sans-serif!important}
.stApp{-webkit-font-smoothing:antialiased;color:var(--ink);letter-spacing:-.005em}
[data-testid="stHeader"]{background:transparent;height:0}
.block-container{max-width:600px!important;padding:0 1rem calc(var(--nav-h) + 3rem)!important}
:is(.stApp,[role=dialog]) h1,:is(.stApp,[role=dialog]) h2,:is(.stApp,[role=dialog]) h3{color:var(--ink);letter-spacing:-.02em}
:is(.stApp,[role=dialog]) h3{font-size:1.15rem!important;line-height:1.3!important;font-weight:700!important;padding:.1rem 0 .2rem!important}
:is(.stApp,[role=dialog]) [data-testid="stCaptionContainer"],:is(.stApp,[role=dialog]) [data-testid="stCaptionContainer"] p{color:var(--mu)!important}
:is(.stApp,[role=dialog]) a{color:var(--p)}
:is(.stApp,[role=dialog]) [data-testid="stVerticalBlock"]{gap:.75rem}
/* espaçamento único: o Streamlit puxa cada bloco de texto 1rem para cima (contando com a margem do último
   parágrafo); aqui o espaço entre dois elementos vem só do "gap" acima, sem nada encavalar */
:is(.stApp,[role=dialog]) :is([data-testid="stMarkdownContainer"],[data-testid="stCaptionContainer"]){margin-bottom:0!important}
:is(.stApp,[role=dialog]) :is([data-testid="stMarkdownContainer"],[data-testid="stCaptionContainer"])>:last-child{margin-bottom:0!important}

/* ---------- botões ---------- */
.stButton button,.stLinkButton a,.stDownloadButton button,.stFormSubmitButton button,.stPopover button{
  min-height:3.1rem;border-radius:14px;font-weight:600;transition:background .15s,box-shadow .15s,transform .05s}
.stButton button:active,.stDownloadButton button:active,.stLinkButton a:active{transform:scale(.985)}
.stButton button p,.stLinkButton a p,.stDownloadButton button p,.stFormSubmitButton button p,.stPopover button p{font-size:1rem;font-weight:600}
.stButton button[kind=primary],.stDownloadButton button[kind=primary],.stFormSubmitButton button[kind=primary],.stLinkButton a[kind=primary]{
  background:var(--p)!important;border-color:var(--p)!important;color:#fff!important;box-shadow:0 2px 8px rgba(17,94,105,.22)}
.stButton button[kind=secondary],.stLinkButton a[kind=secondary],.stFormSubmitButton button[kind=secondary],.stDownloadButton button[kind=secondary],.stPopover button{
  background:var(--card);border:var(--bw) solid var(--line);color:var(--p);box-shadow:0 1px 2px rgba(23,43,50,.04)}
.stButton button[kind=secondary]:hover,.stPopover button:hover{border-color:var(--p);background:var(--ps)}
.stButton button[kind=tertiary]{color:var(--p);min-height:2.75rem}
.stButton button[kind=tertiary] p{font-weight:600}
:is(.stApp,[role=dialog]) [class*="st-key-perigo"] button[kind]{border-color:var(--bad)!important;color:var(--bad)!important}
:is(.stApp,[role=dialog]) button .stMarkdownEllipsis p,:is(.stApp,[role=dialog]) a .stMarkdownEllipsis p{white-space:normal!important;overflow:visible!important;text-overflow:clip!important;line-height:1.2}
.stButton button:focus-visible,.stLinkButton a:focus-visible,.stDownloadButton button:focus-visible{outline:3px solid var(--amber);outline-offset:2px}

/* seletores, interruptores e campos */
:is(.stApp,[role=dialog]) [data-testid="stButtonGroup"] button{min-height:2.9rem}
:is(.stApp,[role=dialog]) [data-testid="stButtonGroup"] button p{font-size:.95rem!important;font-weight:600}
:is(.stApp,[role=dialog]) [data-testid="stButtonGroup"] button[aria-checked="true"],:is(.stApp,[role=dialog]) [data-testid="stButtonGroup"] button[kind$="Active"]{background:var(--p)!important;border-color:var(--p)!important;color:#fff!important}
:is(.stApp,[role=dialog]) .stCheckbox label p,:is(.stApp,[role=dialog]) [data-testid="stWidgetLabel"] p{font-size:.98rem!important;font-weight:600!important;color:var(--ink)}
:is(.stApp,[role=dialog]) .stCheckbox label > div:first-of-type{transform:scale(1.35);transform-origin:left center;margin-right:1rem}
.stTextInput input,.stNumberInput input,.stTimeInput input,.stDateInput input,.stTextArea textarea,.stSelectbox div[data-baseweb=select]>div,.stMultiSelect div[data-baseweb=select]>div{
  min-height:3.1rem;font-size:1rem;border-radius:12px!important;background:var(--card)!important}
:is(.stApp,[role=dialog]) [data-baseweb=input],:is(.stApp,[role=dialog]) [data-baseweb=textarea],:is(.stApp,[role=dialog]) [data-baseweb=select]>div{border-radius:12px!important;border-color:var(--line)!important}
:is(.stApp,[role=dialog]) [data-baseweb=input]:focus-within,:is(.stApp,[role=dialog]) [data-baseweb=select]>div:focus-within{border-color:var(--p)!important;box-shadow:0 0 0 3px var(--ps)}
:is(.stApp,[role=dialog]) [data-testid="stExpander"] details{border:var(--bw) solid var(--line)!important;border-radius:14px!important;background:var(--card)}
:is(.stApp,[role=dialog]) [data-testid="stExpander"] summary p{font-weight:600}
:is(.stApp,[role=dialog]) [data-testid="stAlert"]>div{border-radius:14px}
[data-testid="stDialog"] [role=dialog]{border-radius:24px!important}
[data-testid="stDialog"] h2{font-size:1.3rem!important;font-weight:700!important}

/* ---------- cartões ---------- */
[class*="st-key-card"],[class*="st-key-dose_"],[class*="st-key-est_"],[class*="st-key-prox"]{
  background:var(--card);border:var(--bw) solid var(--line)!important;border-radius:var(--r)!important;box-shadow:var(--sh);padding:1.05rem 1.05rem 1.1rem 1.15rem!important;
  border-left:4px solid var(--p)!important}
[class*="st-key-dose_"],[class*="st-key-prox"]{gap:.7rem!important}
/* faixa à esquerda = estado do cartão: petróleo (normal/informação), verde (concluído), amarelo (atenção),
   vermelho (prioritário), cinza (não administrada) */
[class*="st-key-dose_tomada"],[class*="st-key-prox_tomada"],[class*="st-key-est_ok"],[class*="st-key-card_proxima_ok"],
[class*="st-key-card_concluidos"],[class*="st-key-card_central_ok"]{border-left-color:var(--ok)!important}
[class*="st-key-dose_agora"],[class*="st-key-prox_agora"],[class*="st-key-est_atencao"],[class*="st-key-card_avisos_wa"],[class*="st-key-card_central_wa"]{border-left-color:var(--amber)!important}
[class*="st-key-dose_atrasada"],[class*="st-key-prox_atrasada"],[class*="st-key-est_critico"],[class*="st-key-card_avisos_bad"],[class*="st-key-card_central_bad"]{border-left-color:var(--bad)!important}
[class*="st-key-dose_recusada"]{border-left-color:color-mix(in srgb,var(--mu) 45%%,var(--line))!important}
[class*="st-key-dose_tomada"]{background:color-mix(in srgb,var(--card) 70%%,var(--oks))}
[class*="st-key-dose_recusada"]{background:color-mix(in srgb,var(--card) 80%%,var(--line))}
.stApp .st-key-est_add{background:none;border:none!important;box-shadow:none;padding:0!important}

/* no celular, colunas continuam lado a lado */
:is(.stApp,[role=dialog]) [data-testid="stHorizontalBlock"]{flex-wrap:nowrap!important}
:is(.stApp,[role=dialog]) [data-testid="stColumn"]{min-width:0!important}
[class*="st-key-acoes_"]{flex-wrap:nowrap!important;gap:.5rem!important}
[class*="st-key-acoes_"]>div{flex:1 1 0;min-width:0}
[class*="st-key-acoes_"] button{padding-left:.7rem!important;padding-right:.7rem!important}
:is(.stApp,[role=dialog]) [class*="st-key-acoes_"] button .stMarkdownEllipsis p{white-space:nowrap!important}

/* ---------- cabeçalho da tela Início ---------- */
.st-key-topo{flex-wrap:nowrap!important;align-items:center!important;gap:.6rem!important}
.st-key-topo>div:first-child{flex:1 1 auto;min-width:0}
.st-key-topo .stMarkdown{flex:1 1 auto;min-width:0}
.st-key-lembranca{display:none!important}
.dc-ola .data{font-size:.78rem;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:var(--mu);margin:0}
:is(.stApp,[role=dialog]) .dc-ola h1{font-size:1.6rem!important;font-weight:800!important;line-height:1.15!important;margin:.15rem 0 .1rem!important;padding:0!important}
.dc-ola .sub{color:var(--mu);margin:0 0 .5rem;font-size:.95rem}
.st-key-aa,.st-key-avatar{flex:0 0 auto!important;width:auto!important}
.st-key-aa button{min-height:2.9rem;min-width:2.9rem;border-radius:999px!important;padding:0!important;background:var(--card)!important;border:var(--bw) solid var(--line)!important;color:var(--ink)!important}
.st-key-avatar button{min-height:3.2rem;min-width:3.2rem;border-radius:999px!important;padding:0!important;
  background:var(--ps)!important;border:2px solid var(--card)!important;color:var(--p)!important;box-shadow:0 0 0 1px var(--line)}
.st-key-avatar button p{font-weight:800!important;font-size:1.05rem!important}

/* cartão de progresso */
.dc-hero{background:var(--grad);color:#fff;border-radius:22px;padding:1rem 1.1rem .9rem;box-shadow:0 10px 28px rgba(17,94,105,.25);position:relative;overflow:hidden}
.dc-hero:after{content:"";position:absolute;right:-60px;top:-60px;width:180px;height:180px;border-radius:50%%;background:rgba(255,255,255,.07)}
.dc-hero p{color:#fff!important;margin:0}
.dc-hero .rot{font-weight:600;opacity:.92}
:is(.stApp,[role=dialog]) .dc-hero .num{font-size:1.9rem!important;font-weight:800;letter-spacing:-.03em;line-height:1.1;margin:.3rem 0 .65rem!important}
.dc-hero .pct{background:rgba(255,255,255,.16);border-radius:999px;padding:.2rem .7rem;font-weight:700;font-size:.9rem;color:#fff}
.dc-hero .dc-bar{background:rgba(255,255,255,.22);height:10px}
.dc-hero .dc-bar>i{background:#8FE0BE!important}
.dc-hero .pe{display:flex;justify-content:space-between;gap:.5rem;margin-top:.5rem;font-size:.9rem;opacity:.92}
.dc-hero .msg{margin-top:.55rem!important;padding-top:.5rem;border-top:1px solid rgba(255,255,255,.18);font-size:.95rem}

/* títulos de seção */
.dc-secao{display:flex;align-items:baseline;justify-content:space-between;gap:.6rem;margin:1rem 0 0;padding-bottom:.25rem;line-height:1.3}
:is(.stApp,[role=dialog]) .dc-secao h2{font-size:1.2rem!important;font-weight:700!important;line-height:1.3!important;margin:0!important;padding:0!important}
.dc-secao>span{color:var(--mu);font-size:.88rem;font-weight:500}

/* cartão de medicamento */
.dc-med{display:flex;gap:.8rem;align-items:flex-start}
.dc-ico{width:2.9rem;height:2.9rem;border-radius:14px;flex:none;display:flex;align-items:center;justify-content:center;background:var(--ps);color:var(--p)}
.dc-ico.ok{background:var(--oks);color:var(--ok)}.dc-ico.bad{background:var(--bads);color:var(--bad)}.dc-ico.wa{background:var(--was);color:var(--wa)}.dc-ico.mu{background:var(--bg);color:var(--mu)}
.dc-med .txt{flex:1 1 auto;min-width:0}
:is(.stApp,[role=dialog]) .dc-med .nome{font-size:1.08rem!important;font-weight:700;line-height:1.25;margin:0!important;color:var(--ink);overflow-wrap:anywhere}
:is(.stApp,[role=dialog]) .dc-med .det{color:var(--mu);font-size:.9rem;margin:.15rem 0 0!important;line-height:1.35}
:is(.stApp,[role=dialog]) .dc-med .st{margin:.45rem 0 0!important;line-height:1}
.dc-med .dc-chip{font-size:.8rem}
:is(.stApp,[role=dialog]) .dc [data-testid="stHeaderActionElements"]{display:none!important}
.dc-horas{display:flex;justify-content:space-between;gap:.6rem;flex-wrap:wrap;border-top:1px solid var(--line);margin-top:.7rem;padding-top:.6rem;font-size:.88rem;color:var(--mu)}
.dc-horas b{color:var(--ink);font-weight:600}
.dc-horas{margin-bottom:.5rem}
.dc-horas .reg{font-weight:600}
.dc-horas .reg.ok{color:var(--ok)}.dc-horas .reg.wa{color:var(--wa)}.dc-horas .reg.info{color:var(--p)}.dc-horas .reg.bad{color:var(--bad)}
.dc-nota{font-size:.86rem;color:var(--mu);margin:.5rem 0 0!important}

/* turnos da rotina */
.dc-turno{display:flex;align-items:center;gap:.55rem;margin:.4rem 0 .3rem;min-height:2rem}
.dc-turno .tico{flex:none;width:2rem;height:2rem;border-radius:10px;display:flex;align-items:center;justify-content:center;background:var(--ps);color:var(--p)}
:is(.stApp,[role=dialog]) .dc-turno h3{font-size:1rem!important;margin:0!important;padding:0!important;font-weight:700!important}
.dc-turno>span:last-child{margin-left:auto;font-size:.85rem;color:var(--mu);font-weight:600}

/* resumo diário */
.dc-resumo{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.6rem}
@media (min-width:560px){.dc-resumo{grid-template-columns:repeat(4,minmax(0,1fr))}}
.dc-tile{background:var(--card);border:var(--bw) solid var(--line);border-radius:16px;padding:.85rem .9rem;box-shadow:var(--sh)}
.dc-tile .t-ico{width:1.9rem;height:1.9rem;border-radius:10px;display:flex;align-items:center;justify-content:center}
.dc-tile.ok .t-ico{background:var(--oks);color:var(--ok)}.dc-tile.wa .t-ico{background:var(--was);color:var(--wa)}
.dc-tile.bad .t-ico{background:var(--bads);color:var(--bad)}.dc-tile.info .t-ico{background:var(--ps);color:var(--p)}
:is(.stApp,[role=dialog]) .dc-tile .v{font-size:1.65rem!important;font-weight:800;margin:.45rem 0 0!important;line-height:1.1;color:var(--ink)}
:is(.stApp,[role=dialog]) .dc-tile .l{font-size:.85rem!important;color:var(--mu);margin:.1rem 0 0!important;font-weight:500}
.dc-legenda-resumo{font-size:.8rem;color:var(--mu);margin:.5rem 0 0!important}

/* títulos das outras telas */
.dc-titulo{padding-bottom:.3rem}
:is(.stApp,[role=dialog]) .dc-titulo h1{font-size:1.6rem!important;font-weight:800!important;line-height:1.15;padding:0;margin:0;letter-spacing:-.025em}
:is(.stApp,[role=dialog]) .dc-titulo p{margin:.2rem 0 0;font-size:.95rem}

/* ---------- navegação inferior ---------- */
.st-key-nav{position:fixed;bottom:0;left:50%%;transform:translateX(-50%%);width:100%%;max-width:600px;z-index:99;
  background:color-mix(in srgb,var(--card) 92%%,transparent);backdrop-filter:saturate(180%%) blur(14px);-webkit-backdrop-filter:saturate(180%%) blur(14px);
  border-top:var(--bw) solid var(--line);padding:.4rem .4rem calc(.45rem + env(safe-area-inset-bottom));gap:.2rem!important;flex-wrap:nowrap!important}
@media (min-width:640px){.st-key-nav{bottom:.8rem;border-radius:22px;border:var(--bw) solid var(--line);box-shadow:0 10px 30px rgba(23,43,50,.12);width:calc(100%% - 1.6rem)}}
.st-key-nav [class*="st-key-nav_"]{flex:1 1 0;min-width:0}
.st-key-nav .stButton{width:100%%}
.st-key-nav button span[data-has-shortcut]{display:flex!important;flex-direction:column!important;align-items:center;gap:.15rem}
.st-key-nav .stMarkdownEllipsis p{white-space:nowrap}
:is(.stApp,[role=dialog]) .st-key-nav .stButton button{width:100%%;min-height:var(--nav-h);border:none!important;background:transparent!important;color:var(--mu)!important;
  flex-direction:column;gap:0;padding:.3rem .1rem;box-shadow:none!important;border-radius:16px!important}
.st-key-nav button p{font-size:12px!important;font-weight:600!important;white-space:nowrap!important;letter-spacing:-.1px}
.st-key-nav button div,.st-key-nav button span{white-space:nowrap!important;max-width:none!important}
:is(.stApp,[role=dialog]) .st-key-nav .stButton button[kind=primary]{color:var(--p)!important;background:transparent!important}
:is(.stApp,[role=dialog]) .st-key-nav button[kind=primary] p{font-weight:800!important}
.st-key-nav button[kind=primary] [data-testid="stIconMaterial"]{background:var(--ps);border-radius:999px;padding:.1rem .9rem}
.st-key-nav [data-testid="stIconMaterial"]{font-size:1.55rem}


/* ---------- calendário ---------- */
.st-key-cal_topo{flex-wrap:nowrap!important}
.st-key-cal_topo .stMarkdown{flex:1 1 auto;min-width:0}
:is(.stApp,[role=dialog]) .cal-mes{margin:0!important;text-align:center;font-weight:700;font-size:clamp(.95rem,4.3vw,1.15rem)!important;color:var(--ink);white-space:nowrap}
.st-key-cal_topo button{min-height:2.6rem;padding:.2rem .55rem!important}
.cal-cab{display:flex;margin:.2rem 0 0;padding-bottom:.45rem}.cal-cab span{flex:1 1 0;text-align:center;font-weight:600;color:var(--mu);font-size:.8rem}
[class*="st-key-cal_sem_"]{flex-wrap:nowrap!important;gap:3px!important}
.st-key-card_calendario{gap:.35rem!important}
[class*="st-key-cald_"]{flex:1 1 0!important;min-width:0!important;width:auto!important}
[class*="st-key-cald_"] .stButton,[class*="st-key-cald_"] button{width:100%%!important}
[class*="st-key-cald_"] button{min-height:3.3rem;padding:.15rem 0!important;border-radius:12px!important;border:1px solid transparent!important;
  background:transparent!important;color:var(--ink)!important;box-shadow:none!important}
[class*="st-key-cald_"] button p{margin:0!important;line-height:1.15!important;font-size:.98rem!important;font-weight:600}
[class*="st-key-cald_"] button p+p{font-size:.68rem!important;font-weight:400;letter-spacing:-1px;white-space:nowrap}
[class*="st-key-cald_"] [data-testid="stMarkdownContainer"]{display:flex;flex-direction:column;align-items:center}
[class*="st-key-cald_ok_"] button{background:var(--oks)!important}
[class*="st-key-cald_falta_"] button{background:var(--bads)!important}
[class*="st-key-cald_hoje_"] button{border:2px solid var(--p)!important}
[class*="st-key-cald_sel_"] button{background:var(--p)!important;color:#fff!important}
[class*="st-key-cald_"][class*="_f_"] button{opacity:.42}
.cal-amostra{display:inline-block;width:14px;height:14px;border-radius:4px;vertical-align:-2px}
.cal-amostra.ok{background:var(--oks)}.cal-amostra.falta{background:var(--bads)}
.cal-item{display:flex;gap:.6rem;align-items:flex-start;padding:.5rem 0;border-bottom:1px solid var(--line)}
:is(.stApp,[role=dialog]) .cal-hora{color:var(--p);min-width:3rem;font-weight:600}

/* mapa de rodízio das injeções */
.apl-mapa{width:100%%;border-collapse:separate;border-spacing:4px;margin:.4rem 0;font-size:.9rem}
.apl-mapa th{text-align:left;font-weight:600;color:var(--ink);padding:.2rem .3rem}
.apl-mapa td{background:var(--ps);border-radius:10px;padding:.45rem .5rem;text-align:center;color:var(--ink)}
.apl-mapa td:empty{background:transparent}
.apl-mapa td.perto{background:var(--was);color:var(--wa);font-weight:600}

/* alarme: o player fica escondido */
.st-key-alarme{position:absolute;width:1px;height:1px;overflow:hidden;opacity:0}

/* ---------- tela de entrada ---------- */
.dc-login{text-align:center;padding:2rem 0 1.2rem}
.dc-logo{width:4.6rem;height:4.6rem;margin:0 auto .9rem;border-radius:22px;background:var(--grad);color:#fff;display:flex;align-items:center;justify-content:center;box-shadow:0 10px 26px rgba(17,94,105,.28)}
:is(.stApp,[role=dialog]) .dc-login h1{font-size:2.1rem!important;font-weight:800!important;margin:0;padding:0;color:var(--p);letter-spacing:-.03em}
:is(.stApp,[role=dialog]) .dc-login p{color:var(--mu);font-size:1.05rem;margin:.25rem 0 0}
.st-key-card_conta .dc-mu{word-break:break-all}

/* ---------- componentes em HTML ---------- */
.dc-top{background:var(--grad);color:#fff;border-radius:22px;padding:1.3rem 1.2rem 1.2rem}
.dc-top p,.dc-top h1{color:#fff!important;margin:0}
:is(.stApp,[role=dialog]) .dc-top h1{font-size:1.6rem!important;line-height:1.15;padding:0;font-weight:800!important}
.dc-top .data{margin-top:.5rem;opacity:.9}
:is(.stApp,[role=dialog]) .dc-big{font-size:1.35rem!important;font-weight:700;line-height:1.2;margin:.3rem 0 .7rem!important}
.dc-bar{height:12px;border-radius:999px;background:var(--ps);overflow:hidden}
.dc-bar>i{display:block;height:100%%;border-radius:999px;background:var(--ok)}
.dc-bar.fina{height:8px}
.dc-mu{color:var(--mu)!important}
.dc-row{display:flex;justify-content:space-between;align-items:center;gap:.6rem;flex-wrap:wrap}
.dc-chip{display:inline-flex;align-items:center;gap:.3rem;font-weight:600;font-size:.85rem;border-radius:999px;padding:.22rem .7rem;background:var(--ps);color:var(--p);white-space:nowrap;line-height:1.3}
.dc-chip.ok{background:var(--oks);color:var(--ok)}.dc-chip.wa{background:var(--was);color:var(--wa)}.dc-chip.bad{background:var(--bads);color:var(--bad)}
.dc-chip.mu{background:var(--bg);color:var(--mu);box-shadow:inset 0 0 0 1px var(--line)}.dc-chip.info{background:var(--ps);color:var(--p)}
.dc-badge{display:inline-flex;align-items:center;gap:.5rem;border-radius:12px;padding:.5rem .75rem;font-weight:600}
.dc-badge.ok{background:var(--oks);color:var(--ok)}.dc-badge.atencao{background:var(--was);color:var(--wa)}.dc-badge.critico{background:var(--bads);color:var(--bad)}
:is(.stApp,[role=dialog]) .dc-hora{font-weight:700;font-size:1.05rem!important;color:var(--p)}
:is(.stApp,[role=dialog]) .dc-nome{font-size:1.15rem!important;font-weight:700;line-height:1.25;margin:.35rem 0 .1rem!important;color:var(--ink)}
.dc-aviso{border-radius:16px;padding:.85rem 1rem;display:flex;gap:.7rem;align-items:flex-start;font-weight:600;background:var(--bads);color:var(--bad)}
.dc-aviso.ok{background:var(--oks);color:var(--ok)}.dc-aviso.wa{background:var(--was);color:var(--wa)}
.dc-aviso p{color:inherit!important;margin:0}
.dc-aviso svg{flex:none}
/* alertas compactos, com 3 níveis: vermelho (prioritário), amarelo (atenção), azul (informação) */
.dc-alertas .cab{align-items:center;gap:.5rem;flex-wrap:wrap}
:is(.stApp,[role=dialog]) .dc-alertas h3{font-size:1.05rem!important;margin:0!important;padding:0!important}
.dc-alertas .cont{display:flex;gap:.3rem;flex-wrap:wrap;margin-left:auto}
.dc-alertas .cont .dc-chip{font-size:.72rem;padding:.12rem .5rem}
.dc-alerta{display:flex;gap:.55rem;align-items:flex-start;padding:.45rem .6rem .5rem;margin-top:.4rem;border-radius:12px;
  border-left:3px solid var(--amber);background:color-mix(in srgb,var(--was) 70%%,var(--card))}
.dc-alerta .ai{flex:none;display:flex;margin-top:.1rem;color:var(--wa)}
.dc-alerta.bad{border-left-color:var(--bad);background:color-mix(in srgb,var(--bads) 80%%,var(--card))}.dc-alerta.bad .ai{color:var(--bad)}
.dc-alerta.info{border-left-color:var(--p);background:color-mix(in srgb,var(--ps) 75%%,var(--card))}.dc-alerta.info .ai{color:var(--p)}
:is(.stApp,[role=dialog]) .dc-alerta p{margin:0!important;color:var(--ink)}
:is(.stApp,[role=dialog]) .dc-alerta .t{font-size:.92rem;font-weight:650;line-height:1.3}
:is(.stApp,[role=dialog]) .dc-alerta .d{font-size:.8rem;color:var(--mu)!important;line-height:1.3;margin-top:.08rem!important}
[class*="st-key-card_avisos"]{gap:.5rem!important;padding:.85rem .9rem .8rem!important}
[class*="st-key-card_avisos"] [data-testid="stExpander"] details{border-radius:12px!important}
[class*="st-key-card_avisos"] [data-testid="stExpander"] summary{padding:.35rem .7rem;min-height:0}
[class*="st-key-card_avisos"] [data-testid="stExpander"] summary p{font-size:.85rem!important}
[class*="st-key-card_avisos"] [data-testid="stExpander"] .dc-alerta:first-child{margin-top:0}
:is(.stApp,[role=dialog]) .dc-aviso-alerta{font-size:.74rem;color:var(--mu);margin:0!important;line-height:1.35}
/* faixa de estado no cartão "Próxima medicação" */
.dc-estado{display:flex;align-items:center;gap:.45rem;margin:-.15rem 0 .75rem;padding:.4rem .7rem;border-radius:10px;font-size:.88rem;
  background:var(--ps);color:var(--p)}
.dc-estado .pt{width:.55rem;height:.55rem;border-radius:50%%;background:currentColor;flex:none}
.dc-estado b{font-weight:700}.dc-estado .tx{margin-left:auto;font-weight:600;opacity:.9}
.dc-estado.ok{background:var(--oks);color:var(--ok)}.dc-estado.wa{background:var(--was);color:var(--wa)}
.dc-estado.bad{background:var(--bads);color:var(--bad)}
.dc-estado.wa .pt,.dc-estado.bad .pt{animation:dc-pulso 1.6s ease-in-out infinite}
@keyframes dc-pulso{50%%{opacity:.35}}
:is(.stApp,[role=dialog]) .dc-nota-ok{margin:0!important;font-size:.88rem;color:var(--ok);font-weight:600}
.dc-prem{display:inline-flex;align-items:center;gap:.35rem;background:var(--was);color:var(--wa);font-weight:600;border-radius:999px;padding:.3rem .75rem}
.dc-onb-ico{width:2.6rem;height:2.6rem;border-radius:14px;background:var(--ps);color:var(--p);display:flex;align-items:center;justify-content:center;flex:none}
.dc-avatar{width:3.6rem;height:3.6rem;border-radius:50%%;background:var(--ps);color:var(--p);display:flex;align-items:center;justify-content:center;font-weight:700;font-size:1.2rem;flex:none}
:is(.stApp,[role=dialog]) .dc-pct{font-size:2.4rem!important;font-weight:800;color:var(--ok);line-height:1.05;letter-spacing:-.03em}
.dc-legenda{display:flex;gap:1rem;flex-wrap:wrap;font-size:.88rem}
.dc-legenda span{display:flex;align-items:center;gap:.35rem}
.dc-legenda i{width:14px;height:14px;border-radius:3px;display:inline-block}
.dc-vazio{text-align:center;padding:.6rem 0}
.dc-vazio .dc-ico{margin:0 auto .5rem}

/* telas largas (tablet e computador): mais respiro */
@media (min-width:768px){:is(.stApp,[role=dialog]) .dc-ola h1{font-size:1.85rem!important}}
@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
/* ---------- moldura do app ---------- */
/* barra da marca no topo de todas as telas */
.stElementContainer:has(.dc-marca){position:sticky;top:0;z-index:60;margin-top:-.75rem}
.dc-marca{display:flex;align-items:center;gap:.65rem;margin:0 -1rem .6rem;padding:.8rem 1rem .75rem;box-shadow:0 6px 16px rgba(23,43,50,.05);
  border-top:4px solid transparent;border-bottom:var(--bw) solid var(--line);
  background:linear-gradient(var(--card),var(--card)) padding-box,var(--grad) border-box}
.dc-marca .lg{flex:none;width:2.25rem;height:2.25rem;border-radius:12px;background:var(--grad);color:#fff;
  display:flex;align-items:center;justify-content:center;box-shadow:0 4px 12px rgba(17,94,105,.25)}
.dc-marca .nm{font-size:1.15rem;font-weight:800;letter-spacing:-.025em;color:var(--ink);line-height:1}
.dc-marca .nm span{color:var(--ok)}
.dc-marca .tg{display:block;font-size:.72rem;font-weight:600;color:var(--mu);letter-spacing:.02em;margin-top:.2rem}
/* tablet e computador: o app vira uma janela fixa na tela; o conteúdo rola por dentro dela.
   A moldura é uma camada fixa: borda + sombra enorme que pinta o fundo de fora e esconde o que passa
   por trás. Ela não recebe toques (pointer-events:none). */
@media (min-width:640px){
  :root{--fw:min(600px,calc(100vw - 2rem));--fm:1rem}
  .stApp{background:var(--bg)}
  body::after{content:"";position:fixed;top:var(--fm);bottom:var(--fm);left:50%%;transform:translateX(-50%%);width:var(--fw);
    border:2px solid color-mix(in srgb,var(--p) 28%%,var(--line));border-radius:30px;pointer-events:none;z-index:80;
    box-shadow:0 0 0 100vmax color-mix(in srgb,var(--p) 11%%,var(--bg)),0 24px 60px rgba(17,94,105,.18)}
  .block-container{width:var(--fw);max-width:var(--fw)!important;margin:0 auto;background:var(--bg);
    padding:var(--fm) 1.25rem calc(var(--nav-h) + var(--fm) + 2rem)!important}
  .stElementContainer:has(.dc-marca){top:var(--fm)}
  .dc-marca{margin:0 -1.25rem .7rem;padding:.95rem 1.25rem .85rem;border-radius:28px 28px 0 0;box-shadow:none}
  .st-key-nav{bottom:var(--fm)!important;width:var(--fw)!important;max-width:none!important;border-radius:0 0 28px 28px!important;
    border:none!important;border-top:var(--bw) solid var(--line)!important;box-shadow:none!important;padding-bottom:.45rem!important;z-index:79}
}
"""


def aplicar_estilo(perfil: Perfil) -> None:
    cores = PALETAS.get(perfil.paleta, PALETAS["petroleo"])
    variaveis = ";".join(f"--{k}:{v}" for k, v in cores.items())
    css = _CSS % {"fonte_url": _FONTE, "vars": variaveis, "fs": TAMANHOS_FONTE.get(perfil.fonte, 17)}
    st.html(f"<style>{css}</style>")

