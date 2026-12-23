# DoseCerta

Gestão de medicamentos para pacientes crônicos e cuidadores.
**Streamlit** (app) + **Supabase** (banco) + **GitHub** (código).

- **Instalar numa conta nova ou atualizar:** `docs/PRODUCAO.md` (passo a passo, segredos, ligar o bloqueio, volta atrás).
- **O que cada arquivo SQL faz:** `docs/BANCO.md`.
- **Configuração inicial guiada (onboarding):** `docs/ONBOARDING.md`.
- **Permissões e acesso institucional:** `docs/PERMISSOES.md`.

## Estrutura

```
dosecerta/
├── app.py                      # ponto de entrada: login, navegação inferior, roteamento
├── requirements.txt            # dependências Python
├── .gitignore                  # impede enviar segredos ao GitHub
├── .streamlit/
│   ├── config.toml             # tema do Streamlit
│   └── secrets.toml.example    # modelo dos segredos (o real NÃO vai para o GitHub)
├── database/                   # rodar no Supabase, nesta ordem
│   ├── 01_schema.sql           # tabelas
│   ├── 02_funcoes.sql          # marcar/desmarcar dose e repor estoque (atômico)
│   ├── 03_seguranca.sql        # RLS: só o app acessa os dados
│   ├── 04_contas.sql           # contas com e-mail e senha; cada conta vê só os seus dados
│   ├── 05_telegram.sql         # lembretes pelo Telegram (roda dentro do Supabase a cada 30 s)
│   ├── 06_prazo.sql            # remédio com prazo ("tomar até"), ex.: antibiótico por 7 dias
│   ├── 07_senha.sql            # trocar senha e "Esqueci minha senha" (código de 6 números)
│   ├── 08_sessoes.sql          # "continuar conectado" por 30 dias em cada aparelho
│   ├── 09_comandos.sql         # comandos do robô: /hoje, /compras e /ajuda
│   ├── 10_compartilhar.sql     # conta compartilhada: o cuidador entra com o próprio e-mail
│   ├── 11_consultas.sql        # consultas e exames com aviso no Telegram (véspera e no dia)
│   ├── 12_agua.sql             # água: contador de copos e lembrete pelo Telegram (/agua)
│   ├── 13_rastreio.sql         # quem registrou cada dose e medida (paciente, cuidador, Telegram)
│   ├── 14_recusas_sinais.sql   # recusas de dose (com motivo), frequência cardíaca e peso
│   ├── 15_alteracoes.sql       # histórico de alterações no tratamento
│   ├── 16_alertas.sql          # resumo diário de alertas para cuidadores no Telegram
│   ├── 17_sintomas.sql         # diário de sintomas e efeitos adversos
│   ├── 18_calendario.sql       # frequências (alternados, semanal, mensal, ciclos…) e vacinas
│   ├── 19_injecoes.sql         # injeções: locais de aplicação, lado e rodízio
│   ├── 20_seguranca_medicamentos.sql # alergias, princípio ativo, bulas guardadas e sinais conferidos
│   ├── 21_central.sql          # Central 3.0: permissões por paciente e auditoria de acessos
│   ├── 22_central_familiar.sql # convites com papel, cancelar convite, histórico de acessos
│   ├── 23_organizacoes.sql     # instituições, membros, equipes, atribuição e autorização do paciente
│   ├── 24_auditoria.sql        # limite de tentativas de login; auditoria só de inclusão
│   ├── 25_verificacao.sql      # SÓ LEITURA: confere se o banco está completo e protegido (rode por último)
│   ├── 26_teto_papeis.sql      # cuidador/supervisor/profissional nunca alteram a receita
│   ├── 27_revisao_permissoes.sql # o paciente revisa os vínculos antigos
│   ├── 28_fechar_acesso_publico.sql # chaves públicas sem permissão em tabelas (2ª tranca além do RLS)
│   ├── 29_central_lote.sql     # Central de cuidados lendo todos os pacientes numa consulta
│   ├── 30_org_historico.sql    # histórico de atribuições e trava contra atribuição duplicada
│   ├── 31_onboarding.sql       # progresso da configuração inicial guiada (sem dados de saúde)
│   ├── 32_plataforma.sql       # só quem a plataforma autorizou cria instituição
│   ├── 32_desfazer.sql         # volta o 32 (só se precisar desfazer)
│   ├── 33_sair_instituicao.sql # "sair da instituição" só para quem é membro
│   └── 33_desfazer.sql         # volta o 33 (só se precisar desfazer)
├── docs/
│   ├── PRODUCAO.md             # instalar, atualizar, segredos, bloqueio, rollback, manutenção
│   ├── BANCO.md                # o que cada arquivo SQL faz e a ordem de rodar de novo
│   └── ESTUDO_SUPABASE_AUTH.md # estudo (não aplicado) de migração para o login do Supabase
├── core/                       # base do sistema
│   ├── config.py               # constantes, paletas, metas, regras de alerta
│   ├── farmacos.py             # nomes das substâncias (português → inglês das bulas) e grupos de alergia
│   ├── tempo.py                # datas e horas no fuso do paciente
│   └── modelos.py              # Perfil, Medicamento, Dose, SinalVital
├── data/                       # acesso a dados (camada de repositório)
│   ├── base.py                 # contrato (interface) dos repositórios
│   ├── supabase_repo.py        # implementação Supabase
│   ├── memoria_repo.py         # implementação em memória (modo demonstração)
│   ├── lote_repo.py            # leitura em lote da Central (sempre por dentro do autorizador)
│   └── fabrica.py              # escolhe Supabase ou memória
├── services/                   # regras de negócio (sem Streamlit)
│   ├── agenda.py               # doses do dia, turnos, status, atrasos
│   ├── estoque.py              # dias restantes e nível de alerta
│   ├── adesao.py               # adesão do período (dose a dose, com quem registrou)
│   ├── indicadores.py          # Inteligência de Adesão e painel (remédios, horários, faltas, quem registrou)
│   ├── calendario.py           # o que acontece em cada dia (doses, consultas, reposição, medições)
│   ├── injecoes.py             # aplicações de injetáveis: locais, lado e aviso de rodízio
│   ├── seguranca.py            # verificador: duplicidade, princípio ativo repetido, alergias, interações em bula
│   ├── bulas.py                # consulta às bulas oficiais da FDA (openFDA), com cópia guardada por 60 dias
│   ├── sintomas.py             # diário de sintomas, lado a lado com remédios e doses (sem relação de causa)
│   ├── alertas_inteligentes.py # alertas informativos da tela Hoje (pendentes, atrasos recorrentes, estoque, pressão)
│   ├── historico.py            # histórico de alterações no tratamento (o que mudou, motivo, quem)
│   ├── alertas.py              # links de WhatsApp e som do alarme
│   ├── autenticacao.py         # criar conta, entrar, senha com hash (scrypt)
│   ├── telegram_envio.py       # envia mensagem pelo robô direto do app (código de recuperação)
│   ├── leitor_receita.py       # lê a foto da receita com o Claude (API da Anthropic)
│   ├── relatorio_pdf.py        # Relatório clínico em PDF (6 seções, sem interpretação médica)
│   ├── sinais.py               # resumo de pressão e glicemia
│   ├── compras.py              # lista de compras (quantas caixas para 15/30/60 dias)
│   ├── tratamentos.py          # tratamentos concluídos e "Repetir"
│   ├── compartilhar.py         # convites, papéis, permissões, revisão dos vínculos antigos, e-mails mascarados
│   ├── contexto.py             # quem está agindo, sobre qual paciente e com que permissões (montado no servidor)
│   ├── autorizador.py          # RepoProtegido: confere cada operação; teto por papel; perfil mínimo
│   ├── painel.py               # resumo de cada paciente (tela Início e Central, em lote)
│   ├── registros.py            # quem registrou o quê; aviso de registro simultâneo
│   ├── organizacoes.py         # instituições: membros, equipes, atribuição, indicadores e histórico
│   ├── auditoria.py            # histórico de acessos (conta do paciente e instituição)
│   └── exemplo.py              # dados de exemplo
├── ui/                         # peças visuais
│   ├── estilo.py               # CSS (fonte grande, alto contraste)
│   ├── componentes.py          # selos, barras, avisos em HTML
│   ├── dialogos.py             # janelas: cadastrar remédio, cuidador
│   ├── sessao.py               # quem está logado; sair; "continuar conectado" (guardado no navegador)
│   └── vigia.py                # lembretes a cada minuto
└── views/                      # as telas
    ├── login.py                # entrar / criar conta
    ├── telegram.py             # cartão "Lembretes no Telegram" (tela Rede)
    ├── compartilhar.py         # cartão "Conta compartilhada" (tela Rede)
    ├── agua.py                 # cartão "Água hoje" (contador de copos e meta)
    ├── consultas.py            # consultas, exames e vacinas (Relatórios) e aviso na tela Hoje
    ├── hoje.py
    ├── calendario.py           # tela Agenda: calendário do tratamento
    ├── estoque.py
    ├── relatorios.py
    ├── rede.py
    ├── central.py              # Central de cuidados: pendências, busca, filtros, ordem e páginas
    ├── organizacao.py          # cartão Instituições e painel do administrador
    ├── registros.py            # linha do tempo "Quem registrou"
    └── auditoria.py            # lista de acessos (paciente e instituição)
tests/                          # testes automáticos (python -m pytest tests -q); veja docs/PRODUCAO.md
```

Regra das camadas: `views` → `services` → `core`; só `data` conversa com o banco.

## 1. Supabase (banco)

1. Crie um projeto em supabase.com.
2. **SQL Editor › New query**: cole e rode, um por um e em ordem, os arquivos da pasta `database` de `01` a `24` e de `26` a `30`.
   Por último, rode `25_verificacao.sql`: tudo deve aparecer **OK**, menos "Modo da autorização" (veja `docs/PRODUCAO.md`, seção D).
   Se rodar de novo um arquivo antigo, veja em `docs/BANCO.md` quais rodar depois dele.
3. **Project Settings › API**: copie a **Project URL** e a chave **service_role** (ou a *secret key* `sb_secret_...`).
   Essa chave dá acesso total: ela fica só nos Secrets do Streamlit, nunca no GitHub.

### Lembretes pelo Telegram (opcional, gratuito)

1. No Telegram, abra o **@BotFather**, envie `/newbot`, escolha um nome e um usuário terminado em `bot`.
   Ele responde com um **token** (algo como `123456:ABC...`).
2. No **SQL Editor** do Supabase, rode (com os seus dados):

```sql
insert into public.configuracoes (chave, valor) values
  ('telegram_token', 'COLE-AQUI-O-TOKEN'),
  ('telegram_bot',   'UsuarioDoSeuRoboBot')
on conflict (chave) do update set valor = excluded.valor;
```

3. No app, tela **Rede › Lembretes no Telegram › Conectar meu Telegram**.

O Supabase roda `telegram_tick()` a cada 30 segundos (pg_cron) e fala com o Telegram (pg_net): envia o lembrete
na hora, repete após 30 min, avisa o cuidador após 1 hora e avisa remédio acabando (a partir das 9h).
O botão "Tomei" marca a dose em até 1 minuto. Para conferir se o relógio está rodando:
`select * from cron.job_run_details order by start_time desc limit 5;`

## 2. GitHub (código)

Crie um repositório (pode ser privado) e envie todos os arquivos desta pasta mantendo as pastas.
Pelo site: **Add file › Upload files** e arraste o conteúdo da pasta.
**Não envie** um arquivo `.streamlit/secrets.toml`.

## 3. Streamlit Community Cloud (execução)

1. share.streamlit.io › **Create app** › escolha o repositório, branch `main`, arquivo `app.py`.
2. **Advanced settings**: escolha **Python 3.12** (o 3.14 não funciona com a biblioteca do Supabase) e, em **Secrets**, cole (com seus valores):

```toml
SUPABASE_URL = "https://SEU-PROJETO.supabase.co"
SUPABASE_KEY = "sua-chave-service-role"
FUSO_HORARIO = "America/Sao_Paulo"
ANTHROPIC_API_KEY = "sk-ant-..."   # opcional: leitura de receita por foto
```

3. **Deploy**. No celular, abra o endereço e use "Adicionar à tela inicial".

## Rodar no computador

```bash
pip install -r requirements.txt
streamlit run app.py
```

Sem `secrets.toml` o app abre em **modo demonstração** (dados só na memória).
Para usar o Supabase local, copie `.streamlit/secrets.toml.example` para `.streamlit/secrets.toml` e preencha.

## Central Multipaciente (familiares, cuidadores e instituições)

- **Conta compartilhada:** o paciente convida alguém por código e escolhe o papel. O paciente pode ajustar as permissões de cada pessoa. Quem entrou antes da escolha de permissões aparece para o paciente revisar.
  - **Familiar:** quase tudo, menos gerenciar cuidadores.
  - **Cuidador(a):** vê e registra, mas não altera a receita.
  - **Supervisor(a):** como o cuidador, e também altera consultas e repõe o estoque.
  - **Profissional de saúde:** vê e registra sinais e sintomas, mas não registra doses.
- **Central de cuidados:** todas as pessoas acompanhadas numa tela, com pendências, busca, filtros, ordem por prioridade, páginas e a última atualização. Cada pessoa aparece só com o que a sua permissão deixa ver.
- **Instituições:** o administrador organiza membros, equipes e pacientes, mas não vê dados de saúde. O profissional vê só os pacientes atribuídos a ele que autorizaram a instituição.
- **Segurança:** toda operação é conferida no servidor. Se não der para conferir (internet ou banco fora), o app nega em vez de liberar. Detalhes em `docs/PRODUCAO.md`, seção F.

## Limites

- Cada conta (e-mail e senha) tem seus próprios remédios e dados. Os dados criados antes do login ficam com a primeira conta.
- "Esqueci minha senha": o código de 6 números chega pelo Telegram conectado à conta (vale 15 minutos, 5 tentativas).
  Sem Telegram, o responsável gera um código no SQL Editor: `select public.liberar_nova_senha('email@da.pessoa');` (vale 24 horas).
- Verificador de segurança: só sinaliza pontos para o médico ou farmacêutico conferir; não decide que uma combinação é proibida.
  As interações vêm das bulas oficiais da FDA (openFDA, EUA, em inglês): remédios não vendidos nos EUA (ex.: dipirona) ficam sem essa conferência,
  e a ausência de sinal não garante ausência de interação. Só o nome da substância é enviado à openFDA.
- Leitura de receita: a IA preenche o formulário e a pessoa confere antes de salvar. Cada leitura é cobrada na conta da Anthropic; a foto não fica guardada no app.
- No plano gratuito, o Supabase pode pausar um projeto que fica muitos dias sem uso; aí os lembretes do Telegram param até ele ser reativado no painel.
- Ao atualizar a página (F5) ou fechar o navegador, é preciso entrar de novo, a não ser que a opção "Continuar conectado" tenha sido marcada no login (vale 30 dias naquele aparelho).
- Lembretes e alarme tocam com o app aberto; o Streamlit não envia notificação com o app fechado.
- O aviso ao cuidador abre o WhatsApp com a mensagem pronta; o envio é manual.
