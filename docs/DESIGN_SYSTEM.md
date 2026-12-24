# Design System Dose Certa — Premium Healthcare (Teal)

Camada visual do app. Não muda regra, banco, permissão nem autenticação.

## Onde fica cada coisa

| Arquivo | Para que serve |
|---|---|
| `assets/css/tokens.css` | **Único lugar com valores**: cores, fonte, tamanhos, espaços, raios, sombras. |
| `assets/css/tokens-contraste.css` | Paleta "Alto contraste" (Rede › Aparência). Troca só os valores. |
| `assets/css/base.css` | Fonte, fundo, textos, botões, campos e quadros nativos do Streamlit. |
| `assets/css/components.css` | Componentes já existentes (cartão de remédio, avisos, barras, resumo). |
| `assets/css/ds.css` | Componentes novos do Design System (abaixo). |
| `assets/css/layout.css` | Barra da marca, navegação e moldura do app. |
| `assets/css/screens.css` | Detalhes de telas (agenda, mapa de aplicações, alarme, entrada). |
| `assets/css/responsive.css` | Ajustes por tamanho de tela e "reduzir movimento". |
| `ui/estilo.py` | Junta os arquivos na ordem acima e aplica o tamanho de letra do perfil. |
| `ui/tokens.py` | Lê `tokens.css` para o Python (gráficos). |
| `ui/graficos.py` | Tema Altair com as cores dos tokens. |
| `ui/componentes.py` | Componentes reutilizáveis em Python. |
| `tools/catalogo_design.py` | Catálogo visual (`streamlit run tools/catalogo_design.py`). Não faz parte do app. |

As telas só usam `var(--dc-...)`. Os nomes antigos (`--p`, `--ok`, `--bad`, ...) continuam valendo como
apelidos dos tokens enquanto as telas são reformuladas, uma etapa por vez.

## Cores

| Grupo | Token | Valor | Uso |
|---|---|---|---|
| Marca | `--dc-deep` | #075B60 | Menu lateral, topo |
| | `--dc-teal` | #0D8588 | Ícones, preenchimentos |
| | `--dc-teal-ink` | #0B7377 | Texto e botões principais |
| | `--dc-aqua` | #19AAA3 | Detalhes, barras de progresso, gráficos |
| Superfícies | `--dc-bg` / `--dc-surface` / `--dc-soft` | #F4F8FA / #FFFFFF / #E5F1F1 | Fundo / cartões / destaque suave |
| Texto | `--dc-ink` / `--dc-muted` | #172B30 / #5B6E74 | Principal / secundário |
| Sucesso | `--dc-success` · `-soft` · `-ink` | #168653 · #E3F3EB · #127046 | |
| Atenção | `--dc-warning` · `-soft` · `-ink` | #D88A19 · #FCF1DE · #8A5A00 | |
| Erro | `--dc-danger` · `-soft` · `-ink` | #D94747 · #FBE7E7 · #B93A3A | |
| Informação | `--dc-info` · `-soft` · `-ink` | #3478C8 · #E4EEF9 · #2C67AE | |

**Regra de contraste.** Algumas cores pedidas não chegam a 4,5:1 como texto (Aqua 2,9; Atenção 2,8;
Teal 4,4; Erro 4,3; secundário #64777D 4,4 sobre o fundo). Por isso cada cor tem duas formas:
a **pura** (ícone, borda, barra, preenchimento) e a **`-ink`** (texto e botão com texto branco).
Os testes em `tests/test_design_system.py` calculam o contraste de todos os pares usados, nas duas paletas.

## Tipografia (Inter)

| Uso | Token | Tamanho (padrão / extra grande) | Peso |
|---|---|---|---|
| Título da tela | `--dc-fs-display` | ~30 / ~37 px | 700 |
| Título de seção | `--dc-fs-h2` | ~22 / ~27 px | 600 |
| Título de cartão | `--dc-fs-h3` | ~17,5 / ~21,5 px | 600 |
| Texto | `--dc-fs-body` | ~16 / ~20 px | 400 |
| Auxiliar | `--dc-fs-small` | ~13 / ~16 px | 500 |

Tudo em `rem`: a opção "Extra grande" aumenta o app inteiro na mesma proporção.

## Forma

Cartões 14 px de raio, botões e campos 10 px, selos arredondados. Sombras suaves (`--dc-shadow-1`, `--dc-shadow-2`).
Foco do teclado visível (`--dc-focus`). Sem animações chamativas; "reduzir movimento" do sistema é respeitado.

## Componentes (`ui/componentes.py`)

| Função | Mostra | Devolve |
|---|---|---|
| `page_header(titulo, subtitulo, sobretitulo)` | Título da tela | desenha |
| `section_header(titulo, auxiliar, icone)` | Título de seção | desenha |
| `metric_card(rotulo, valor, icone, tom, dica, progresso)` + `metric_grid([...])` | Indicadores | HTML / desenha |
| `dose_card(horario, nome, detalhe, estado, tom)` | Linha de dose com selo | HTML |
| `medication_card(nome, detalhe, icone, tom, selos)` | Cabeçalho de remédio | HTML |
| `patient_card(nome, detalhe, selos)` | Pessoa com iniciais | HTML |
| `alert_card(titulo, texto, tom, icone)` | Aviso | desenha |
| `status_badge(texto, tom, icone)` | Selo de estado | HTML |
| `empty_state(titulo, texto, icone)` | Lista vazia | desenha |
| `confirmation_dialog(rotulo, mensagem, ao_confirmar, ...)` | Pede segundo toque | desenha |
| `opcao(icone, titulo, texto, selos)` | Cabeçalho de cartão de escolha | HTML |
| `etapa_header(n, total, nome, titulo, texto)` | Topo de etapa guiada com progresso | desenha |
| `painel_marca(titulo, texto, itens, rodape)` | Painel Deep Teal da entrada | desenha |
| `cartao(chave, tom)` | Cartão com botões dentro (`with cartao(...)`) | contêiner |
| `grade(chave)` | Colunas que empilham no celular | contêiner |

Tons: `ok`, `wa` (atenção), `bad` (erro), `info`, `mu` (neutro), `brand`. Todo estado leva **ícone e texto**:
a cor nunca é a única informação. Todo texto passa por escape de HTML.

Os componentes **só mostram** dados já prontos: não buscam, não calculam e não decidem nada.
"Registrada" quer dizer que alguém registrou no app, não que o remédio foi ingerido.

## Ícones

Desenho Lucide (traço 2, pontas arredondadas) em SVG embutido (`ICONES`), sem pacote novo.
Botões do Streamlit só aceitam ícones Material: usamos o par mais próximo (ex.: `:material/check:`).

## Gráficos

Altair (já instalado). `ui.graficos.ativar()` registra o tema; desenhe com `theme=None`.
Séries em ordem fixa (`SERIES` em `ui/tokens.py`): a cor segue a série, nunca a posição.
Cores das séries: `--dc-chart-1` (azul), `--dc-chart-2` (laranja), `--dc-chart-3` (verde-água) e `--dc-chart-grid`
para a grade. No Alto contraste viram tons mais escuros (`tokens-contraste.css`). As duas paletas passaram no
validador de cores para daltonismo (todos os pares). São cores de série, não de estado: não use vermelho/âmbar
para séries. No máximo três séries por gráfico; o nome de cada série aparece na legenda e na tabela "Ver os números".
O PDF lê as mesmas cores com `ui.tokens.rgb()`.

## Layout e navegação

A navegação é **um contêiner só** (`st.container(key="nav")`, montado em `app._navegacao`), reposicionado
pelo CSS de `assets/css/layout.css`. Não usamos o `st.sidebar` do Streamlit: ele tem botão próprio de abrir
e fechar, que confunde no celular.

| Tela | Largura | Navegação | Conteúdo |
|---|---|---|---|
| Celular | até 767 px | barra fixa embaixo, ícone sobre o nome | uma coluna, sem rolagem para o lado |
| Tablet | 768 a 1099 px | faixa lateral estreita (96 px) em Deep Teal | centralizado ao lado da faixa |
| Computador | 1100 px ou mais | menu lateral (248 px) em Deep Teal, com logotipo e "de quem são os dados" | centralizado ao lado do menu |

- **Largura do conteúdo:** 760 px (`--dc-content-read`) para telas de leitura. Telas com colunas chamam
  `largura_ampla()` e passam a usar até 1120 px (`--dc-content-max`).
- **Itens:** Início · Agenda · Remédios · Dados · Rede. "Remédios" abre a tela de remédios e estoque
  (a chave interna continua `estoque`, então links antigos funcionam). Quem só acompanha vê Início e Rede.
- **Selo numérico:** `nav_selo` mostra quantos remédios precisam de reposição sobre o ícone, e repete o texto
  para leitores de tela.
- **Sem menu:** entrada, configuração inicial e avisos de erro mostram a barra do logotipo no alto.

## Telas reformuladas

| Etapa | Telas | O que mudou (só visual) |
|---|---|---|
| 3 | Entrada (login, criar conta, nova senha) | Painel Deep Teal com o que o app faz + cartão de entrada; no celular, painel compacto em cima |
| 3 | Configuração inicial (todas as etapas) | `etapa_header`, cartões de escolha com `opcao`, pessoas com `patient_card`, selos de permissão |

| 4 | Início (painel do paciente) | Indicadores (doses registradas, próxima dose, atrasadas, para repor) no lugar do bloco de progresso; no computador, duas colunas: [próxima medicação · alertas] e [rotina · resumo, água, sintoma] |

| 5 | Rotina: doses do Início e Agenda | Vocabulário único do estado da dose; Agenda com mês e dia lado a lado no computador; doses do dia com `dose_card`; ícones no lugar de emojis no detalhe do dia; legenda "O que quer dizer cada estado" |
| 6 | Remédios e estoque | Indicadores (cadastrados, para repor, acaba primeiro); lista de remédios com `medication_card` e barra de estoque à esquerda, segurança/compras/concluídos à direita no computador; selos que quebram linha; `icone_remedio` compartilhado com o Início |
| 7 | Central de cuidados e multipaciente | Pendências com `metric_card`; busca e ordem lado a lado; pessoas em `patient_card`, duas por linha no computador; estado da próxima dose e alertas com `status_badge`; faixa "Você está acompanhando" com as iniciais da pessoa; `metric_card` passa a mostrar o valor 0 |
| 8 | Instituição (painel do administrador e cartão na Rede) | Aviso fixo "sem acesso a dados de saúde"; pendências com `metric_card` e o resumo no título; pacientes e profissionais com `patient_card` e `status_badge`; equipes com selos; código gerado em destaque; no computador, pacientes à esquerda e equipes/profissionais à direita. Permissões e consultas ao banco inalteradas |
| 9 | Dados e relatórios (tela e PDF) | Gráficos com o tema do app e cores dos tokens (Alto contraste incluído); indicadores com `metric_card`; títulos com `secao`; selos `status_badge`; no computador, adesão/sintomas/injeções à esquerda e medidas/quem registrou/PDF à direita. Vocabulário único: "marcada como não tomada" no lugar de "recusada", "registrada" no lugar de "tomada" (registrar não confirma que foi tomada). Cálculos inalterados |

Regras, etapas, textos de aviso e botões continuam os mesmos. Os indicadores usam as mesmas funções de antes
(`resumo`, `atrasadas`, `precisam_reposicao`), e a dose em destaque usa uma função só (`hoje._proxima_aberta`)
no cartão e no indicador.

**Indicadores estreitos:** o `metric_card` decide pela própria largura (container query). Estreito (celular,
tablet), o ícone fica em cima do número; largo (computador), ao lado.

**Legendas (`st.caption`):** o Streamlit as deixa 40% transparentes (contraste ~2,3:1). O tema deixa opacas
em todo o app, no tom secundário (5:1).

## Estado da dose (`ui/estados.py`)

Uma palavra para cada situação, igual em todas as telas. O app só sabe o que alguém **registrou**: nenhuma tela
diz que a dose foi ou não "administrada".

| Palavra | Quer dizer | Tom |
|---|---|---|
| Programada | Ainda não chegou a hora | neutro |
| Hora de registrar | Está no horário da dose | atenção |
| Atrasada | Hoje: passou do horário e ninguém registrou | erro |
| Sem registro | Dia que já passou e ninguém registrou | erro |
| Registrada | Alguém marcou no app (não confirma que o remédio foi tomado) | sucesso |
| Marcada como não tomada | Alguém avisou que a dose não será tomada, com o motivo | neutro |

## Faixa colorida dos cartões

Só cartões com estado têm faixa à esquerda (verde, amarelo, vermelho ou cinza). A próxima dose ainda por vir
tem faixa Teal (destaque). Os demais cartões têm só a borda fina.
