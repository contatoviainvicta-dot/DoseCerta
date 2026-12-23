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
  ('tentativas_login','24'), ('onboarding','31'), ('administradores_plataforma','32'),
  ('permissoes_plataforma','32'), ('instituicoes_revisadas','32')),
funcoes(assinatura, arquivo) as (values
  ('public.aceitar_convite(text,uuid)','22'), ('public.permissoes_padrao(text)','23'),
  ('public.historico_acessos(uuid)','22'), ('public.org_criar(uuid,text,text)','23'),
  ('public.acesso_institucional(uuid,uuid)','23'), ('public.pacientes_institucionais(uuid)','23'),
  ('public.atendentes_institucionais(uuid)','23'), ('public.login_falhou(text,uuid,integer,integer)','24'),
  ('public.atividade_conta(uuid,integer)','24'), ('public.org_atividade(uuid,uuid,integer)','24'),
  ('public.revisao_vinculos(uuid)','27'), ('public.confirmar_vinculo(uuid,uuid)','27'),
  ('public.central_lote(uuid,uuid[],date,date,timestamptz,timestamptz)','29'),
  ('public.org_historico_atribuicoes(uuid,uuid,integer)','30'), ('public.pode_criar_instituicao(uuid)','32'),
  ('public.plataforma_eh_admin(uuid)','32'), ('public.plataforma_conceder(uuid,text)','32'),
  ('public.plataforma_revogar(uuid,uuid)','32'), ('public.plataforma_instituicoes(uuid)','32'),
  ('public.plataforma_ativar_instituicao(uuid,uuid,boolean)','32')),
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
  -- 4. funções novas existem e nem o público (anon) nem usuários logados pelo Supabase (authenticated) executam
  select 4, 'Função ' || split_part(f.assinatura, '(', 1),
         case when to_regprocedure(f.assinatura) is null then 'ATENÇÃO'
              when has_function_privilege('anon', to_regprocedure(f.assinatura), 'execute')
                or has_function_privilege('authenticated', to_regprocedure(f.assinatura), 'execute') then 'ATENÇÃO'
              else 'OK' end,
         case when to_regprocedure(f.assinatura) is null then 'Não existe: rode o arquivo database/' || f.arquivo || '_*.sql'
              when has_function_privilege('anon', to_regprocedure(f.assinatura), 'execute')
                or has_function_privilege('authenticated', to_regprocedure(f.assinatura), 'execute')
                then 'Pode ser executada de fora do app: rode de novo o arquivo database/' || f.arquivo || '_*.sql'
              else 'existe, só o app executa' end
    from funcoes f
  union all
  -- 4b. TODAS as funções do app (não só as da lista): nenhuma pode ser executada por anon ou authenticated.
  --     Funções de extensões do Postgres (ex.: criptografia) ficam de fora: não leem dados do app.
  select 4, 'Todas as funções do app',
         case when count(*) = 0 then 'OK' else 'ATENÇÃO' end,
         case when count(*) = 0 then 'nenhuma função do app pode ser executada por anon ou authenticated'
              else 'Executáveis de fora do app: ' || string_agg(p.proname, ', ' order by p.proname)
                   || '. Rode: revoke execute on function public.<nome>(...) from public, anon, authenticated;' end
    from pg_proc p
   where p.pronamespace = 'public'::regnamespace
     and not exists (select 1 from pg_depend d where d.classid = 'pg_proc'::regclass and d.objid = p.oid
                       and d.deptype = 'e')
     and (has_function_privilege('anon', p.oid, 'execute') or has_function_privilege('authenticated', p.oid, 'execute'))
  union all
  -- 5. a auditoria só aceita inclusão
  select 5, 'Auditoria só aceita inclusão',
         case when count(*) = 2 then 'OK' else 'ATENÇÃO' end,
         case when count(*) = 2 then 'travas contra alterar e apagar ligadas'
              else 'Travas faltando: rode de novo o arquivo database/21_central.sql' end
    from pg_trigger where tgrelid = to_regclass('public.auditoria_acessos')
     and tgname in ('auditoria_sem_alterar', 'auditoria_sem_truncar')
  union all
  -- 5b. teto por papel (arquivo 26): trava ligada e vínculos antigos fora do teto (o app já limita, mas revise)
  select 5, 'Teto de permissões por papel',
         case when not exists (select 1 from pg_constraint where conname = 'permissoes_teto_papel') then 'ATENÇÃO'
              when exists (select 1 from permissoes_paciente where status = 'ativo' and not (
                     not ('gerenciar_cuidadores' = any (permissoes))
                     and (papel = 'familiar' or not ('gerenciar_medicamentos' = any (permissoes))))) then 'ATENÇÃO'
              else 'OK' end,
         case when not exists (select 1 from pg_constraint where conname = 'permissoes_teto_papel')
                then 'Trava não instalada: rode o arquivo database/26_teto_papeis.sql'
              else 'vínculos ativos fora do teto: ' || (select count(*) from permissoes_paciente where status = 'ativo'
                     and not (not ('gerenciar_cuidadores' = any (permissoes))
                              and (papel = 'familiar' or not ('gerenciar_medicamentos' = any (permissoes)))))
                   || ' (o app já não deixa usar o excedente; o paciente pode ajustar em Rede › Permissões)' end
  union all
  -- 5c. vínculos antigos que o paciente ainda não revisou (arquivo 27)
  select 5, 'Vínculos antigos a revisar',
         case when to_regprocedure('public.vinculo_precisa_revisao(public.permissoes_paciente)') is null then 'ATENÇÃO'
              when exists (select 1 from permissoes_paciente p where vinculo_precisa_revisao(p)) then 'ATENÇÃO'
              else 'OK' end,
         case when to_regprocedure('public.vinculo_precisa_revisao(public.permissoes_paciente)') is null
                then 'Revisão não instalada: rode o arquivo database/27_revisao_permissoes.sql'
              else (select count(*) from permissoes_paciente p where vinculo_precisa_revisao(p))
                   || ' vínculo(s) com permissões que o paciente nunca escolheu, de '
                   || (select count(distinct paciente_id) from permissoes_paciente p where vinculo_precisa_revisao(p))
                   || ' paciente(s). Cada paciente vê o pedido de revisão em Rede › Conta compartilhada.' end
  union all
  -- 5d. trava contra atribuição duplicada (arquivo 30)
  select 5, 'Trava contra atribuição duplicada',
         case when to_regclass('public.atribuicoes_paciente_unica') is null then 'ATENÇÃO' else 'OK' end,
         case when to_regclass('public.atribuicoes_paciente_unica') is null
                then 'Não instalada: rode o arquivo database/30_org_historico.sql (se ele avisar que há atribuições '
                     || 'repetidas, retire a repetida no painel da instituição e rode de novo)'
              else 'o mesmo paciente não fica atribuído duas vezes à mesma equipe ou pessoa' end
  union all
  -- 5e. só quem a plataforma autorizou cria instituição (arquivo 32)
  select 5, 'Criação de instituição protegida',
         case when to_regprocedure('public.pode_criar_instituicao(uuid)') is not null
               and (select prosrc from pg_proc where oid = to_regprocedure('public.org_criar(uuid,text,text)'))
                   like '%pode_criar_instituicao%' then 'OK' else 'ATENÇÃO' end,
         case when to_regprocedure('public.pode_criar_instituicao(uuid)') is not null
               and (select prosrc from pg_proc where oid = to_regprocedure('public.org_criar(uuid,text,text)'))
                   like '%pode_criar_instituicao%'
                then 'só quem a administração da plataforma autorizou cria instituição'
              else 'Qualquer conta pode criar instituição: rode o arquivo database/32_plataforma.sql' end
  union all
  -- 5f. existe ao menos um administrador da plataforma (gravado só pelo SQL Editor)
  select 5, 'Administrador da plataforma',
         case when to_regclass('public.administradores_plataforma') is null then 'ATENÇÃO'
              when (xpath('/row/n/text()', query_to_xml(
                      'select count(*) as n from public.administradores_plataforma', false, true, '')))[1]::text::int > 0
                then 'OK' else 'ATENÇÃO' end,
         case when to_regclass('public.administradores_plataforma') is null
                then 'Rode o arquivo database/32_plataforma.sql'
              when (xpath('/row/n/text()', query_to_xml(
                      'select count(*) as n from public.administradores_plataforma', false, true, '')))[1]::text::int > 0
                then 'cadastrado(s): ' || (xpath('/row/n/text()', query_to_xml(
                      'select count(*) as n from public.administradores_plataforma', false, true, '')))[1]::text
              else 'Nenhum: cadastre você com o comando do topo do arquivo 32 (troque o e-mail)' end
  union all
  -- 5g. instituições criadas antes da autorização e ainda não conferidas pela plataforma
  select 5, 'Instituições criadas sem autorização',
         case when to_regclass('public.instituicoes_revisadas') is null then 'ATENÇÃO'
              when (xpath('/row/n/text()', query_to_xml($q$select count(*) as n from public.organizacoes o
                      where not exists (select 1 from public.administradores_plataforma a where a.usuario_id = o.criado_por)
                        and not exists (select 1 from public.permissoes_plataforma p where p.usuario_id = o.criado_por
                                          and p.permissao = 'criar_instituicao' and p.concedida_em <= o.criado_em)
                        and not exists (select 1 from public.instituicoes_revisadas r where r.organizacao_id = o.id)$q$,
                      false, true, '')))[1]::text::int = 0 then 'OK' else 'ATENÇÃO' end,
         case when to_regclass('public.instituicoes_revisadas') is null then 'Rode o arquivo database/32_plataforma.sql'
              else (xpath('/row/n/text()', query_to_xml($q$select count(*) as n from public.organizacoes o
                      where not exists (select 1 from public.administradores_plataforma a where a.usuario_id = o.criado_por)
                        and not exists (select 1 from public.permissoes_plataforma p where p.usuario_id = o.criado_por
                                          and p.permissao = 'criar_instituicao' and p.concedida_em <= o.criado_em)
                        and not exists (select 1 from public.instituicoes_revisadas r where r.organizacao_id = o.id)$q$,
                      false, true, '')))[1]::text
                   || ' para conferir. Confira em Rede › Administração do Dose Certa: marque como conferida '
                   || 'ou desative (nada é apagado).' end
  union all
  -- 5h. "sair da instituição" só para quem faz parte (arquivo 33)
  select 5, 'Saída de instituição conferida',
         case when (select prosrc from pg_proc where oid = to_regprocedure('public.org_remover_membro(uuid,uuid,uuid)'))
                   like '%não faz parte desta instituição%' then 'OK' else 'ATENÇÃO' end,
         case when (select prosrc from pg_proc where oid = to_regprocedure('public.org_remover_membro(uuid,uuid,uuid)'))
                   like '%não faz parte desta instituição%'
                then 'só quem é membro sai; ninguém grava saída falsa na atividade da instituição'
              else 'Rode o arquivo database/33_sair_instituicao.sql' end  union all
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
