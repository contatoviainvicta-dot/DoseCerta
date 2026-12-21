-- DoseCerta · 25 · Verificação (SÓ LEITURA: não cria, não altera e não apaga nada)
-- Rode quando quiser conferir se o banco está completo e protegido. Pode rodar quantas vezes quiser.
-- Resultado: uma tabela com "OK" ou "ATENÇÃO" em cada item. Se aparecer ATENÇÃO, o detalhe diz o que fazer.

with
tabelas(nome, arquivo) as (values
  ('usuarios','04'), ('perfis','04'), ('medicamentos','01'), ('doses_tomadas','01'), ('sinais_vitais','01'),
  ('configuracoes','05'), ('sessoes','08'), ('convites','10'), ('acessos','10'), ('consultas','11'), ('agua','12'),
  ('doses_recusadas','14'), ('alteracoes_tratamento','15'), ('sintomas','17'), ('aplicacoes','19'),
  ('seguranca_conferencias','20'), ('permissoes_paciente','21'), ('auditoria_acessos','21'),
  ('organizacoes','23'), ('organizacao_membros','23'), ('equipes','23'), ('equipe_membros','23'),
  ('autorizacoes_institucionais','23'), ('atribuicoes_paciente','23'), ('convites_organizacao','23'),
  ('tentativas_login','24')),
funcoes(assinatura, arquivo) as (values
  ('public.aceitar_convite(text,uuid)','22'), ('public.permissoes_padrao(text)','23'),
  ('public.historico_acessos(uuid)','22'), ('public.org_criar(uuid,text,text)','23'),
  ('public.acesso_institucional(uuid,uuid)','23'), ('public.pacientes_institucionais(uuid)','23'),
  ('public.atendentes_institucionais(uuid)','23'), ('public.login_falhou(text,uuid,integer,integer)','24'),
  ('public.atividade_conta(uuid,integer)','24'), ('public.org_atividade(uuid,uuid,integer)','24')),
checagens(ordem, item, situacao, detalhe) as (
  -- 1. cada tabela existe e tem RLS ligado
  select 1, 'Tabela ' || t.nome,
         case when c.oid is null then 'ATENÇÃO' when not c.relrowsecurity then 'ATENÇÃO' else 'OK' end,
         case when c.oid is null then 'Não existe: rode o arquivo database/' || t.arquivo || '_*.sql'
              when not c.relrowsecurity then 'RLS desligado: rode de novo o arquivo database/' || t.arquivo || '_*.sql'
              else 'existe, RLS ligado' end
    from tabelas t left join pg_class c on c.oid = to_regclass('public.' || t.nome)
  union all
  -- 2. o público (chave anon / usuários do Supabase Auth) não lê nem grava nenhuma tabela
  select 2, 'Acesso público às tabelas',
         case when count(*) = 0 then 'OK' else 'ATENÇÃO' end,
         case when count(*) = 0 then 'anon e authenticated sem acesso'
              else 'Liberadas para anon/authenticated: ' || string_agg(distinct c.relname, ', ') end
    from pg_class c
   where c.relnamespace = 'public'::regnamespace and c.relkind in ('r', 'v', 'm', 'p')
     and (has_table_privilege('anon', c.oid, 'select,insert,update,delete')
          or has_table_privilege('authenticated', c.oid, 'select,insert,update,delete'))
  union all
  select 3, 'Políticas de RLS abertas',
         case when count(*) = 0 then 'OK' else 'ATENÇÃO' end,
         case when count(*) = 0 then 'nenhuma política: só o servidor do app (service_role) acessa'
              else 'Revise: ' || string_agg(tablename || '.' || policyname, ', ') end
    from pg_policies where schemaname = 'public'
  union all
  -- 4. funções novas existem e o público não pode executá-las
  select 4, 'Função ' || split_part(f.assinatura, '(', 1),
         case when to_regprocedure(f.assinatura) is null then 'ATENÇÃO'
              when has_function_privilege('anon', to_regprocedure(f.assinatura), 'execute') then 'ATENÇÃO'
              else 'OK' end,
         case when to_regprocedure(f.assinatura) is null then 'Não existe: rode o arquivo database/' || f.arquivo || '_*.sql'
              when has_function_privilege('anon', to_regprocedure(f.assinatura), 'execute')
                then 'O público consegue executar: rode de novo o arquivo database/' || f.arquivo || '_*.sql'
              else 'existe, só o app executa' end
    from funcoes f
  union all
  -- 5. a auditoria só aceita inclusão
  select 5, 'Auditoria só aceita inclusão',
         case when count(*) = 2 then 'OK' else 'ATENÇÃO' end,
         case when count(*) = 2 then 'travas contra alterar e apagar ligadas'
              else 'Travas faltando: rode de novo o arquivo database/21_central.sql' end
    from pg_trigger where tgrelid = to_regclass('public.auditoria_acessos')
     and tgname in ('auditoria_sem_alterar', 'auditoria_sem_truncar')
  union all
  -- 6. modo da autorização e se já dá para bloquear
  select 6, 'Modo da autorização',
         case when coalesce((select valor from configuracoes where chave = 'autorizacao_modo'), 'observar') = 'bloquear'
              then 'OK' else 'ATENÇÃO' end,
         'modo atual: ' || coalesce((select valor from configuracoes where chave = 'autorizacao_modo'), 'observar')
         || ' · tentativas sem permissão nos últimos 7 dias: '
         || (select count(*) from auditoria_acessos where resultado = 'observado' and quando > now() - interval '7 days')
         || case when coalesce((select valor from configuracoes where chave = 'autorizacao_modo'), 'observar') <> 'bloquear'
                 then ' (veja docs/PRODUCAO.md, passo "Ligar o bloqueio")' else '' end
)
select item, situacao, detalhe from checagens order by (situacao = 'OK'), ordem, item;
