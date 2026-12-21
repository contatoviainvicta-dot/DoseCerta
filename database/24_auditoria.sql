-- DoseCerta · 24 · Central 3.0 — Fase 5: auditoria e estabilização
-- (limite de tentativas de login e telas de histórico de acessos)
-- Rode DEPOIS do arquivo 23. Pode rodar de novo sem perder dados. Só ACRESCENTA.

-- ---------------------------------------------------------------------------
-- 1. Limite de tentativas de login
--    Conta por e-mail (guardado só como resumo sha256, nunca o e-mail em si), exista a conta ou não:
--    assim a mensagem de bloqueio não revela se o e-mail tem cadastro.
-- ---------------------------------------------------------------------------
create table if not exists public.tentativas_login (
  chave          text primary key,             -- 'sha256$' || resumo do e-mail
  falhas         smallint not null default 0,
  bloqueado_ate  timestamptz,
  ultima_falha   timestamptz
);

-- situação atual: devolve até quando está bloqueado (null = pode tentar)
create or replace function public.login_situacao(p_chave text)
returns timestamptz language sql stable set search_path = public as $$
  select bloqueado_ate from tentativas_login where chave = p_chave and bloqueado_ate > now()
$$;

-- registra uma senha errada; na 5ª seguida (dentro de 15 minutos) bloqueia por 15 minutos
create or replace function public.login_falhou(p_chave text, p_usuario uuid, p_limite int default 5,
                                               p_minutos int default 15)
returns timestamptz language plpgsql set search_path = public as $$
declare v_falhas int; v_ate timestamptz;
begin
  insert into tentativas_login as t (chave, falhas, ultima_falha) values (p_chave, 1, now())
  on conflict (chave) do update
     set falhas = case when t.ultima_falha < now() - make_interval(mins => p_minutos) then 1 else t.falhas + 1 end,
         ultima_falha = now()
  returning falhas into v_falhas;
  if v_falhas >= p_limite then
    v_ate := now() + make_interval(mins => p_minutos);
    update tentativas_login set bloqueado_ate = v_ate, falhas = 0 where chave = p_chave;
    if p_usuario is not null then   -- aparece no histórico da própria conta (sem e-mail, sem senha)
      insert into auditoria_acessos (ator_id, paciente_id, acao, resultado)
      values (null, p_usuario, 'login_bloqueado', 'negado');
    end if;
  end if;
  return v_ate;
end;
$$;

create or replace function public.login_ok(p_chave text)
returns void language sql set search_path = public as $$
  delete from tentativas_login where chave = p_chave
$$;

-- ---------------------------------------------------------------------------
-- 2. Histórico de acessos da conta do paciente (o que OUTRAS pessoas fizeram ou tentaram)
--    Devolve só: quando, quem, o quê e o resultado. Os "detalhes" não saem daqui.
-- ---------------------------------------------------------------------------
create or replace function public.atividade_conta(p_paciente uuid, p_dias int default 30)
returns table (quando timestamptz, ator_id uuid, ator text, organizacao text, acao text, permissao text,
               resultado text)
language sql stable set search_path = public as $$
  select a.quando, a.ator_id,
         case when a.ator_id is null then null else org_nome_pessoa(a.ator_id) end,
         (select o.nome from organizacoes o where o.id = a.organizacao_id),
         a.acao, a.permissao, a.resultado
    from auditoria_acessos a
   where a.paciente_id = p_paciente
     and a.ator_id is distinct from p_paciente
     and a.quando > now() - make_interval(days => least(greatest(p_dias, 1), 365))
   order by a.quando desc
   limit 200
$$;

-- histórico da instituição, só para o administrador (ações administrativas e tentativas negadas)
create or replace function public.org_atividade(p_ator uuid, p_org uuid, p_dias int default 30)
returns table (quando timestamptz, ator text, paciente text, acao text, resultado text)
language plpgsql stable set search_path = public as $$
begin
  perform org_exigir_admin(p_ator, p_org);
  return query
  select a.quando,
         case when a.ator_id is null then null else org_nome_pessoa(a.ator_id) end,
         case when a.paciente_id is null then null else org_nome_pessoa(a.paciente_id) end,
         a.acao, a.resultado
    from auditoria_acessos a
   where a.organizacao_id = p_org
     and a.quando > now() - make_interval(days => least(greatest(p_dias, 1), 365))
   order by a.quando desc
   limit 200;
end;
$$;

-- ---------------------------------------------------------------------------
-- 3. Proteção igual às demais
-- ---------------------------------------------------------------------------
alter table public.tentativas_login enable row level security;
revoke all on public.tentativas_login from anon, authenticated;
grant select, insert, update, delete on public.tentativas_login to service_role;

do $$
declare f text;
begin
  foreach f in array array['login_situacao(text)', 'login_falhou(text,uuid,int,int)', 'login_ok(text)',
                           'atividade_conta(uuid,int)', 'org_atividade(uuid,uuid,int)'] loop
    execute format('revoke execute on function public.%s from public, anon, authenticated', f);
    execute format('grant execute on function public.%s to service_role', f);
  end loop;
end $$;
