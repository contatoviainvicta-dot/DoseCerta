# DoseCerta 3.0 — Produção

Como instalar, atualizar e manter o DoseCerta no ar com segurança.
Nada aqui troca o login, o Streamlit, o Python ou o Supabase.

- O que cada arquivo SQL faz: veja **`docs/BANCO.md`**.
- Estudo para, no futuro, usar o login do Supabase: veja `docs/ESTUDO_SUPABASE_AUTH.md` (ainda não aplicado).

---

## A. Instalação numa conta nova

Para quem vai colocar o DoseCerta no ar pela primeira vez.

1. **Supabase:** crie um projeto em supabase.com.
2. **Supabase › SQL Editor:** rode os arquivos da pasta `database` **um por um, em ordem**:
   - de `01_schema.sql` até `24_auditoria.sql`;
   - depois de `26_teto_papeis.sql` até `33_sair_instituicao.sql` (os `*_desfazer.sql` **não**: só para voltar atrás).
   - O `25` fica para o passo 6.
3. **Supabase › Project Settings › API:** copie a **Project URL** e a chave **service_role**.
4. **GitHub:** envie todos os arquivos do projeto, mantendo as pastas. **Nunca** envie `.streamlit/secrets.toml`.
5. **Streamlit Community Cloud › Create app:**
   - escolha o repositório, o arquivo `app.py` e o **Python 3.12**;
   - em **Secrets**, cole o `SUPABASE_URL` e o `SUPABASE_KEY` (veja a seção C);
   - clique em **Deploy**.
6. **Supabase › SQL Editor:** cadastre você como administrador da plataforma (troque o e-mail pelo da sua conta, criada no app):

   ```sql
   insert into public.administradores_plataforma (usuario_id)
   select id from public.usuarios where lower(email) = lower('seu-email@exemplo.com')
   on conflict do nothing;
   ```

   **Supabase:** rode `database/25_verificacao.sql`. Tudo deve aparecer **OK**, menos "Modo da autorização" (veja a seção D).
7. **Ligue o bloqueio logo de início:** numa conta nova não há vínculos antigos.

   ```sql
   update public.configuracoes set valor = 'bloquear' where chave = 'autorizacao_modo';
   ```

8. **Telegram (opcional):** siga o README, seção "Lembretes pelo Telegram".

---

## B. Atualização de quem já usa o app

Para quem já tem o DoseCerta no ar e recebe um pacote novo.

1. **Faça uma cópia de segurança.** Supabase › Database › Backups. No plano gratuito, use Table Editor › Export.
2. **Supabase › SQL Editor:** rode os arquivos SQL **novos** do pacote, em ordem de número.
   - Rode o SQL **antes** de enviar o código: o código novo conta com as funções novas.
   - Se não lembrar quais já rodou, rode todos de 01 a 33 (menos os `*_desfazer.sql`). É seguro.
3. **GitHub:** envie os arquivos do pacote, **cada um na sua pasta**.
   - **Cuidado com nomes iguais em pastas diferentes:** `compartilhar.py`, `registros.py` e `auditoria.py` existem na `services` e na `views`.
   - **Cuidado com nomes parecidos:** `organizacoes.py` fica na `services`, e `organizacao.py` na `views`.
4. **Streamlit Cloud:** Manage app › ⋮ › **Reboot app**. Sem isso, o servidor continua com o código antigo na memória.
5. **Supabase:** rode `database/25_verificacao.sql` e confira as linhas com ATENÇÃO. O detalhe diz o que fazer.

### Arquivos novos desta versão (auditoria da Central)

| Arquivo | Precisa de Reboot depois do código? | O que muda para quem usa |
|---|---|---|
| 26 | Sim (código da etapa 1) | Cuidador, supervisor e profissional não alteram mais a receita |
| 27 | Sim (etapa 2) | O paciente vê "Revise o que esta pessoa pode fazer" em Rede |
| 28 | Não (só banco) | Nada visível: fecha uma porta que o RLS já trancava |
| 29 | Sim (etapa 3) | Central de cuidados mais rápida, com busca, filtros e páginas |
| 30 | Sim (etapa 4) | Painel da instituição com pendências e histórico |
| 31 | Sim (onboarding) | Conta nova passa pela configuração inicial guiada. Quem já usa o app não vê nada diferente, só o cartão "Configuração inicial" em Rede |
| 32 | Sim (permissões) | Só quem a administração da plataforma autorizou cria instituição. Paciente, familiar e cuidador sem instituição deixam de ver o cartão "Instituições". **Depois de rodar, cadastre você como administrador da plataforma** (seção I) |
| 33 | Não (só banco) | Nada visível. "Sair da instituição" passa a recusar quem não é membro (correção da Fase 3) |

---

## C. Segredos (nunca no GitHub)

| Segredo | Onde fica | Observação |
|---|---|---|
| `SUPABASE_URL`, `SUPABASE_KEY` (service_role) | Streamlit Cloud › Settings › **Secrets** | A service_role passa por cima do RLS. Só o servidor do app pode tê-la. |
| `ANTHROPIC_API_KEY` (opcional) | Streamlit Secrets | Para ler receita por foto |
| Token do robô do Telegram | Tabela `configuracoes` no Supabase | Não aparece no código |
| `.streamlit/secrets.toml` | Só no computador de quem desenvolve | Nunca enviar ao GitHub |

O teste `test_nenhum_segredo_no_repositorio` procura chaves do Supabase e tokens do Telegram em todos os arquivos.

---

## D. Ligar o bloqueio (modo "bloquear")

O app tem dois modos para quem acompanha um paciente:

- **observar:** quando falta permissão, a ação passa, mas fica registrada como "observado". Serve para não pegar de surpresa os familiares que já existiam antes das permissões.
- **bloquear:** quando falta permissão, a ação é negada.

**O que já bloqueia sempre, mesmo em "observar":**
- permissões escolhidas ou revisadas pelo paciente;
- acessos por instituição;
- alterar a receita por cuidador ou profissional;
- falta de vínculo;
- qualquer falha ao conferir o acesso (sem internet, banco fora): **na dúvida, nega**.

### Passo a passo

1. Rode `25_verificacao.sql` e olhe duas linhas:
   - **Vínculos antigos a revisar:** quantos familiares antigos o paciente ainda não confirmou. Cada paciente vê o pedido de revisão em **Rede › Conta compartilhada**.
   - **Modo da autorização:** quantas tentativas sem permissão houve nos últimos 7 dias.
2. Quando os vínculos a revisar estiverem em **0** (ou perto disso) e as tentativas forem **0** (ou testes seus), ligue o bloqueio:

   ```sql
   update public.configuracoes set valor = 'bloquear' where chave = 'autorizacao_modo';
   ```

3. **Para voltar atrás**, se algum familiar perder um acesso que deveria ter, rode o comando abaixo. Vale na próxima tela aberta e não precisa de Reboot.

   ```sql
   update public.configuracoes set valor = 'observar' where chave = 'autorizacao_modo';
   ```

---

## E. Volta para a versão anterior (rollback)

- **Código:** cada etapa tem uma marca no Git:
  - `v2-estavel`;
  - `fase-1` … `fase-5`;
  - `auditoria-etapa-1` … `auditoria-etapa-5`;
  - `onboarding-fase-2` … `onboarding-fase-5`;
  - `permissoes-fase-2` ….

  Para voltar, envie de novo ao GitHub os arquivos do pacote anterior e faça Reboot.
- **Arquivo 33:** para voltar, rode `database/33_desfazer.sql`. Não precisa mexer no código.
- **Arquivo 32:** para voltar à criação livre de instituições, rode `database/32_desfazer.sql` **e** envie o código anterior. Não apaga nada.
- **Banco:** os arquivos SQL só acrescentam. O código antigo ignora o que não usa, então não é preciso apagar nada para voltar.
- **Não apague tabelas:** a auditoria e o histórico se perderiam.

---

## F. Proteções que existem hoje

| Camada | O que faz |
|---|---|
| Login próprio (scrypt) | Senha e sessão guardadas só como resumo (hash) |
| Limite de tentativas | 5 senhas erradas seguidas bloqueiam o e-mail por 15 minutos |
| Contexto no servidor | Quem está usando e qual paciente vêm da sessão do servidor e de uma consulta ao banco, nunca de um id da tela |
| Falha fecha | Se não der para conferir o acesso, nada é mostrado: aparece "Não consegui conferir seu acesso" e o botão "Tentar de novo" |
| Autorizador (`RepoProtegido`) | Toda leitura e gravação é conferida. O padrão é negar. Gravações conferem o vínculo de novo, e as negativas ficam registradas |
| Teto por papel | Cuidador, supervisor e profissional nunca alteram receita. Ninguém além do paciente gerencia cuidadores. Vale no app e no banco (arquivo 26) |
| Perfil mínimo | Quem acompanha recebe só os campos que pode ver. Códigos do Telegram nunca saem da conta do paciente |
| Identidade | Todo registro guarda quem fez. Registro sem autor é recusado, nunca sai em nome do paciente |
| E-mails mascarados | Quem acompanha vê os outros como `ca•••@gmail.com` |
| Instituições | O administrador não vê dados de saúde. O profissional só vê pacientes atribuídos que autorizaram |
| Criação de instituição | Só quem a administração da plataforma autorizou. Conferido na tela, no serviço e no banco (arquivo 32). A escolha "Profissional" no cadastro não dá permissão nenhuma |
| Administração da plataforma | Gravada só pelo SQL Editor (o app nem consegue gravar). Não entra nos painéis e não vê pacientes |
| Banco | RLS ligado sem políticas. As chaves públicas não têm permissão em tabela nem em função (arquivo 28) |
| Auditoria só de inclusão | `auditoria_acessos` não aceita alterar nem apagar. Não guarda valores de saúde |

---

## G. Manutenção

- **Uma vez por mês:** rode `25_verificacao.sql`.
- **Quando alguém relatar acesso estranho:**
  - a própria pessoa vê em Rede › Sua conta › *Atividade de outras pessoas na sua conta*;
  - o administrador vê em Painel da instituição › *Atividade da instituição* e *Histórico de atribuições*.
- **Crescimento da auditoria:** cada linha é pequena, sem dados de saúde. Com milhares de usuários, avalie guardar as linhas com mais de 2 anos numa tabela de arquivo, em vez de apagar.
- **LGPD:**
  - os relatórios são "documento de dados registrados", sem interpretação médica;
  - a auditoria guarda quem, quando e o quê, nunca o valor medido;
  - a openFDA recebe só o nome da substância.

---

## H. Testes

- **No computador de desenvolvimento:** `python -m pytest tests -q` roda os testes no modo memória.
- **Com um banco de teste (homologação):** defina `DOSECERTA_TESTE_POSTGREST` com o endereço de um PostgREST ligado a um banco de teste e rode de novo. Isso inclui os testes de instituição, de banco fora do ar e de atribuição simultânea.
- **Nunca aponte os testes para o banco de produção:** eles criam contas de teste.

| Arquivo de teste | O que cobre |
|---|---|
| `test_isolamento.py`, `test_permissoes.py`, `test_central.py` | Ninguém vê paciente sem vínculo; permissões por papel; convites |
| `test_registros.py`, `test_seguranca.py` | Quem registrou; registro simultâneo; limite de login; segredos fora do repositório |
| `test_organizacoes.py`, `test_org_painel.py` | Instituições, isolamento entre elas, administrador sem dados de saúde, histórico, atribuições simultâneas |
| `test_auditoria_seguranca.py` | Falha na consulta de permissões, banco fora do ar, perfil mínimo, identidade do cuidador, teto por papel |
| `test_revisao_permissoes.py` | Permissões padrão, revisão dos vínculos antigos, e-mails mascarados |
| `test_central_lote.py` | Central em lote igual ao jeito antigo, com o número de consultas fixo |
| `test_autorizacao.py` | Cenários A a F (paciente, familiar, cuidador, profissional, administrador da instituição, administrador da plataforma) e tentativas de violação: funções chamadas direto, ids trocados ou inventados, chaves públicas lendo tabelas e executando funções, mudar o próprio papel (precisa também de `DOSECERTA_TESTE_PG`) |
| `test_plataforma.py` | Criação de instituição recusada para paciente, familiar, cuidador e profissional (no serviço e direto no banco); funções da plataforma só para o administrador dela; desativar corta o acesso; instituições antigas (precisa também de `DOSECERTA_TESTE_PG`) |
| `test_onboarding.py` | Configuração inicial: os três caminhos, contas antigas, retomar, pular, falhas, convites, revogação (lista em `docs/ONBOARDING.md`) |

---

## I. Administração da plataforma (arquivo 32)

**Quem é:** a pessoa responsável pelo Dose Certa (você). É diferente do administrador de uma instituição.

**Como cadastrar** (só pelo Supabase › SQL Editor; o app não consegue fazer isso):

```sql
insert into public.administradores_plataforma (usuario_id)
select id from public.usuarios where lower(email) = lower('seu-email@exemplo.com')
on conflict do nothing;
```

Depois, no app: **Rede › Administração do Dose Certa › Abrir administração**.

**O que dá para fazer lá:**
- **Autorizar alguém a criar instituições:** digite o e-mail da conta da pessoa (ela precisa já ter conta).
- **Retirar a autorização:** a pessoa não cria instituições novas; as que já administra continuam.
- **Conferir instituições antigas:** as criadas antes do arquivo 32, por quem não tinha autorização, aparecem com a marca "Criada sem autorização". Se for legítima, toque em **Marcar como conferida**. Se for falsa, **Desativar**.
- **Desativar ou reativar uma instituição:** desativada, a equipe perde na hora o acesso aos pacientes, o painel e os códigos param. Nada é apagado.

**O que a administração da plataforma NÃO faz:** não entra no painel das instituições, não vê pacientes, não vê dados de saúde.

**Para tirar alguém da administração da plataforma** (SQL Editor):

```sql
delete from public.administradores_plataforma
 where usuario_id = (select id from public.usuarios where lower(email) = lower('email@exemplo.com'));
```
