# Estudo: migração futura para Supabase Auth com RLS por identidade

> **Só estudo.** Nada foi alterado no login. Este documento avalia se vale trocar e como fazer sem interromper o app.

## 1. Como funciona hoje

- **Login:** o login é do próprio DoseCerta (tabela `usuarios`, senha em scrypt, sessão de 30 dias na tabela `sessoes`).
- **Chave do banco:** o app fala com o banco usando a chave **service_role**, que passa por cima do RLS.
- **Onde fica a segurança:** em três camadas.
  1. O `RepoProtegido` no servidor do Streamlit: confere o vínculo no banco a cada operação e nega por padrão.
  2. As funções SQL das instituições: conferem administrador, atribuição e autorização do paciente.
  3. O RLS ligado e sem políticas: o público não acessa nada.

**Ponto fraco estrutural:** o banco confia em tudo o que o servidor do app pede. Se houver um erro de
programação no app (uma consulta sem o filtro do paciente), ou se a chave service_role vazar, o RLS não segura.
Hoje isso é compensado por testes (varredura de todas as operações, isolamento, auditoria), não pelo banco.

## 2. Como seria com Supabase Auth

- **Login:** passa a ser do Supabase Auth (`auth.users`). O app recebe um **token da pessoa** (JWT).
- **Chave do banco:** o app usa a chave **anon** + o token da pessoa em cada consulta. A service_role fica só para tarefas do servidor.
- **Regras no banco:** o RLS ganha **políticas por identidade**. O banco sabe quem está pedindo (`auth.uid()`)
  e só devolve as linhas que essa pessoa pode ver, mesmo que o app peça mais.

Exemplo de política (esboço):

```sql
create or replace function public.pode(p_paciente uuid, p_permissao text)
returns boolean language sql stable security definer set search_path = public as $$
  select auth.uid() = p_paciente
      or exists (select 1 from permissoes_paciente
                  where paciente_id = p_paciente and ator_id = auth.uid() and status = 'ativo'
                    and p_permissao = any(permissoes))
      or exists (select 1 from acesso_institucional(p_paciente, auth.uid()) x
                  where p_permissao = any(x.permissoes))
$$;

create policy med_ler on public.medicamentos for select to authenticated
  using (pode(usuario_id, 'visualizar_medicamentos'));
create policy med_alterar on public.medicamentos for update to authenticated
  using (pode(usuario_id, 'gerenciar_medicamentos'));
```

As regras que hoje estão em `services/autorizador.py` (`REGRAS`) virariam políticas assim, tabela por tabela.

## 3. Vantagens e custos

| | Hoje (login próprio + service_role) | Supabase Auth + RLS por identidade |
|---|---|---|
| **Erro no código do app vaza dados?** | Pode vazar; dependemos dos testes | O banco barra |
| **Chave do servidor vazada** | Acesso total | A chave anon sozinha não lê nada |
| **App de celular/outro cliente no futuro** | Precisaria de uma API própria | Pode falar direto com o Supabase |
| **Recuperar senha por e-mail** | Hoje por Telegram ou código manual | Pronto (e-mail do Supabase) |
| **Complexidade das regras** | Python, fácil de testar | SQL de políticas, mais difícil de testar e depurar |
| **Desempenho** | Uma checagem por operação | Checagem por linha (precisa de índices certos) |
| **Trabalho de migração** | — | Alto (veja abaixo) |

## 4. Obstáculos concretos

1. **Senhas:** o Supabase Auth guarda senhas em bcrypt, e as nossas estão em scrypt. **Não dá para converter.**
   Há duas saídas, e a recomendada é a **(b)**:
   - (a) pedir a todos que criem senha nova;
   - (b) **migração preguiçosa**: no próximo login com sucesso pelo sistema atual, o servidor cria a conta no
     Supabase Auth com a mesma senha digitada e o mesmo id (`usuarios.id` = `auth.users.id`) e marca a conta como migrada.
2. **IDs:** todas as tabelas usam `usuarios.id`. Criar a conta no Auth **com o mesmo UUID** (pela API de
   administração) evita reescrever dados.
3. **Sessão no Streamlit:** o token do Supabase expira em cerca de 1 hora e precisa ser renovado com o *refresh token*.
   O "continuar conectado" de 30 dias passaria a guardar o refresh token, no servidor, como resumo.
4. **Um cliente por pessoa:** hoje existe um cliente Supabase único em cache. Seria preciso um cliente (ou um cabeçalho de
   autorização) por sessão, sem misturar pessoas que usam o app ao mesmo tempo.
5. **Telegram e tarefas agendadas** (pg_cron) já rodam dentro do banco e não mudam.
6. **Funções de instituição** já recebem `p_ator`. Na migração, passariam a usar `auth.uid()` e ignorar o parâmetro,
   o que fica mais seguro.

## 5. Caminho sugerido (quando for a hora)

| Etapa | O que fazer | Risco para quem usa |
|---|---|---|
| 1 | Escrever as políticas RLS e a função `pode()`, **sem ligar o uso** pelo app. Testar com `set local role authenticated` e `request.jwt.claims` em banco de teste. | Nenhum |
| 2 | Migração preguiçosa das contas (item 4.1-b), mantendo o login atual. | Nenhum |
| 3 | Atrás de uma configuração (`auth_modo = supabase`), o app passa a usar a chave anon + o token da pessoa nas telas do paciente. O `RepoProtegido` continua como segunda camada. | Baixo, e dá para voltar desligando a configuração |
| 4 | Depois de semanas sem erros, retirar a service_role do app (só tarefas do servidor a usam). | Baixo |
| 5 | Contas que nunca entraram: pedir senha nova pelo e-mail do Supabase. | Pequeno |

**Esforço estimado:** de 3 a 5 fases do tamanho das fases 1 a 4.

## 6. Recomendação

**Não migrar agora.** A proteção atual (autorizador no servidor + funções no banco + RLS fechado + testes de
varredura) cobre os 15 cenários obrigatórios. Hoje o app tem um único cliente: o servidor Streamlit.

Vale começar pela **etapa 1** quando acontecer qualquer um destes:

- houver mais de uma instituição usando em produção;
- existir a necessidade de um app de celular ou de outro sistema acessando o banco diretamente;
- for exigida uma certificação ou auditoria externa de segurança.
