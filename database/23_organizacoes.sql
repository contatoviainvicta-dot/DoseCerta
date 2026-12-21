-- DoseCerta · 23 · Central 3.0 — Fase 4: central institucional
-- (instituições, membros, equipes, pacientes atribuídos e autorização do paciente)
-- Rode DEPOIS do arquivo 22. Pode rodar de novo sem perder dados. Só ACRESCENTA.
--
-- Regra principal: o vínculo com uma instituição NÃO libera dados clínicos.
-- Um membro só vê um paciente quando (1) é membro ativo, (2) o paciente está atribuído
-- a ele ou a uma equipe dele e (3) o paciente autorizou a instituição.
-- Todas as checagens de "quem pode" ficam nas funções abaixo, no servidor.

-- ---------------------------------------------------------------------------
-- 1. Tabelas
-- ---------------------------------------------------------------------------
create table if not exists public.organizacoes (
  id          uuid primary key default gen_random_uuid(),
  nome        text not null check (length(trim(nome)) between 2 and 80),
  tipo        text not null default 'outro'
              check (tipo in ('clinica','casa_repouso','empresa_cuidadores','outro')),
  ativa       boolean not null default true,
  criado_por  uuid references public.usuarios (id) on delete set null,
  criado_em   timestamptz not null default now()
);

create table if not exists public.organizacao_membros (
  id              uuid primary key default gen_random_uuid(),
  organizacao_id  uuid not null references public.organizacoes (id) on delete cascade,
  usuario_id      uuid not null references public.usuarios (id) on delete cascade,
  papel           text not null check (papel in ('admin_institucional','supervisor','cuidador','profissional_saude')),
  status          text not null default 'ativo' check (status in ('ativo','removido')),
  entrou_em       timestamptz not null default now(),
  removido_em     timestamptz,
  removido_por    uuid references public.usuarios (id) on delete set null
);
create unique index if not exists org_membros_ativo
  on public.organizacao_membros (organizacao_id, usuario_id) where status = 'ativo';
create index if not exists org_membros_usuario_idx on public.organizacao_membros (usuario_id) where status = 'ativo';

create table if not exists public.equipes (
  id              uuid primary key default gen_random_uuid(),
  organizacao_id  uuid not null references public.organizacoes (id) on delete cascade,
  nome            text not null check (length(trim(nome)) between 1 and 60),
  ativa           boolean not null default true,
  criado_por      uuid references public.usuarios (id) on delete set null,
  criado_em       timestamptz not null default now()
);

create table if not exists public.equipe_membros (
  id           uuid primary key default gen_random_uuid(),
  equipe_id    uuid not null references public.equipes (id) on delete cascade,
  usuario_id   uuid not null references public.usuarios (id) on delete cascade,
  status       text not null default 'ativo' check (status in ('ativo','removido')),
  entrou_em    timestamptz not null default now(),
  removido_em  timestamptz
);
create unique index if not exists equipe_membros_ativo
  on public.equipe_membros (equipe_id, usuario_id) where status = 'ativo';

-- vínculo do paciente com a instituição + a autorização dele (uma linha só, com histórico de datas)
create table if not exists public.autorizacoes_institucionais (
  id              uuid primary key default gen_random_uuid(),
  organizacao_id  uuid not null references public.organizacoes (id) on delete cascade,
  paciente_id     uuid not null references public.usuarios (id) on delete cascade,
  status          text not null default 'pendente'
                  check (status in ('pendente','ativa','revogada','desvinculada')),
  permissoes      text[] not null default '{}'
                  check (permissoes <@ array[
                    'visualizar_medicamentos','registrar_doses','visualizar_historico_doses',
                    'registrar_sinais_vitais','registrar_sintomas','visualizar_relatorios','visualizar_consultas',
                    'gerenciar_consultas','visualizar_estoque','gerenciar_estoque']::text[]),
  vinculado_em    timestamptz not null default now(),
  autorizado_em   timestamptz,
  revogado_em     timestamptz,
  desvinculado_em timestamptz
);
create unique index if not exists autorizacoes_inst_vigente
  on public.autorizacoes_institucionais (organizacao_id, paciente_id) where status <> 'desvinculada';

create table if not exists public.atribuicoes_paciente (
  id              uuid primary key default gen_random_uuid(),
  organizacao_id  uuid not null references public.organizacoes (id) on delete cascade,
  paciente_id     uuid not null references public.usuarios (id) on delete cascade,
  equipe_id       uuid references public.equipes (id) on delete cascade,
  membro_id       uuid references public.usuarios (id) on delete cascade,
  status          text not null default 'ativa' check (status in ('ativa','removida')),
  criado_por      uuid references public.usuarios (id) on delete set null,
  criado_em       timestamptz not null default now(),
  removido_em     timestamptz,
  check ((equipe_id is null) <> (membro_id is null))
);
create index if not exists atribuicoes_paciente_idx on public.atribuicoes_paciente (paciente_id) where status = 'ativa';

create table if not exists public.convites_organizacao (
  codigo_hash     text primary key,
  organizacao_id  uuid not null references public.organizacoes (id) on delete cascade,
  papel           text not null
                  check (papel in ('admin_institucional','supervisor','cuidador','profissional_saude','paciente')),
  criado_por      uuid references public.usuarios (id) on delete set null,
  criado_em       timestamptz not null default now(),
  expira_em       timestamptz not null,
  usado_em        timestamptz,
  aceito_por      uuid references public.usuarios (id) on delete set null,
  cancelado_em    timestamptz
);

-- ---------------------------------------------------------------------------
-- 2. Permissões padrão de cada papel (mesmo nome do arquivo 21, agora com os papéis institucionais)
-- ---------------------------------------------------------------------------
create or replace function public.permissoes_padrao(p_papel text)
returns text[]
language sql immutable
set search_path = public
as $$
  select case p_papel
    when 'familiar' then array[
      'visualizar_medicamentos','gerenciar_medicamentos','registrar_doses','visualizar_historico_doses',
      'registrar_sinais_vitais','registrar_sintomas','visualizar_relatorios','visualizar_consultas',
      'gerenciar_consultas','visualizar_estoque','gerenciar_estoque','editar_perfil']
    when 'cuidador' then array[
      'visualizar_medicamentos','registrar_doses','visualizar_historico_doses','registrar_sinais_vitais',
      'registrar_sintomas','visualizar_relatorios','visualizar_consultas','visualizar_estoque']
    when 'supervisor' then array[
      'visualizar_medicamentos','registrar_doses','visualizar_historico_doses','registrar_sinais_vitais',
      'registrar_sintomas','visualizar_relatorios','visualizar_consultas','gerenciar_consultas',
      'visualizar_estoque','gerenciar_estoque']
    when 'profissional_saude' then array[
      'visualizar_medicamentos','visualizar_historico_doses','registrar_sinais_vitais','registrar_sintomas',
      'visualizar_relatorios','visualizar_consultas','visualizar_estoque']
    else array[]::text[]        -- admin_institucional: nenhum dado clínico
  end
$$;

-- ---------------------------------------------------------------------------
-- 3. Funções internas
-- ---------------------------------------------------------------------------
create or replace function public.org_auditar(p_ator uuid, p_org uuid, p_paciente uuid, p_acao text,
                                              p_detalhes jsonb default '{}'::jsonb)
returns void language sql set search_path = public as $$
  insert into auditoria_acessos (ator_id, organizacao_id, paciente_id, acao, resultado, detalhes)
  values (p_ator, p_org, p_paciente, p_acao, 'permitido', coalesce(p_detalhes, '{}'::jsonb));
$$;

create or replace function public.org_exigir_admin(p_ator uuid, p_org uuid)
returns void language plpgsql set search_path = public as $$
begin
  if not exists (select 1 from organizacao_membros m join organizacoes o on o.id = m.organizacao_id
                  where m.organizacao_id = p_org and m.usuario_id = p_ator and m.status = 'ativo'
                    and m.papel = 'admin_institucional' and o.ativa) then
    raise exception 'Só o administrador da instituição pode fazer isso.';
  end if;
end;
$$;

create or replace function public.org_nome_pessoa(p_usuario uuid)
returns text language sql stable set search_path = public as $$
  select coalesce(nullif(p.nome, ''), u.email) from usuarios u left join perfis p on p.usuario_id = u.id
   where u.id = p_usuario
$$;

-- ---------------------------------------------------------------------------
-- 4. Instituição, membros e convites
-- ---------------------------------------------------------------------------
create or replace function public.org_criar(p_ator uuid, p_nome text, p_tipo text)
returns uuid language plpgsql set search_path = public as $$
declare v_org uuid;
begin
  insert into organizacoes (nome, tipo, criado_por) values (trim(p_nome), p_tipo, p_ator) returning id into v_org;
  insert into organizacao_membros (organizacao_id, usuario_id, papel) values (v_org, p_ator, 'admin_institucional');
  perform org_auditar(p_ator, v_org, null, 'org_criada');
  return v_org;
end;
$$;

create or replace function public.org_convidar(p_ator uuid, p_org uuid, p_papel text, p_hash text, p_expira timestamptz)
returns void language plpgsql set search_path = public as $$
begin
  perform org_exigir_admin(p_ator, p_org);
  insert into convites_organizacao (codigo_hash, organizacao_id, papel, criado_por, expira_em)
  values (p_hash, p_org, p_papel, p_ator, p_expira);
  perform org_auditar(p_ator, p_org, null, 'org_convite_criado', jsonb_build_object('papel', p_papel));
end;
$$;

create or replace function public.org_cancelar_convite(p_ator uuid, p_hash text)
returns void language plpgsql set search_path = public as $$
declare v_org uuid;
begin
  select organizacao_id into v_org from convites_organizacao where codigo_hash = p_hash;
  if v_org is null then return; end if;
  perform org_exigir_admin(p_ator, v_org);
  update convites_organizacao set cancelado_em = now() where codigo_hash = p_hash and usado_em is null;
end;
$$;

create or replace function public.org_ver_convite(p_hash text)
returns jsonb language sql stable set search_path = public as $$
  select jsonb_build_object('organizacao_id', c.organizacao_id, 'nome', o.nome, 'papel', c.papel,
                            'valido', c.usado_em is null and c.cancelado_em is null and c.expira_em > now() and o.ativa)
    from convites_organizacao c join organizacoes o on o.id = c.organizacao_id
   where c.codigo_hash = p_hash
$$;

create or replace function public.org_aceitar_convite(p_hash text, p_usuario uuid)
returns jsonb language plpgsql set search_path = public as $$
declare v_org uuid; v_papel text;
begin
  update convites_organizacao c
     set usado_em = now(), aceito_por = p_usuario
   where c.codigo_hash = p_hash and c.usado_em is null and c.cancelado_em is null and c.expira_em > now()
     and exists (select 1 from organizacoes o where o.id = c.organizacao_id and o.ativa)
  returning c.organizacao_id, c.papel into v_org, v_papel;
  if v_org is null then
    raise exception 'Código errado, vencido ou já usado. Peça um código novo para a instituição.';
  end if;
  if v_papel = 'paciente' then
    if exists (select 1 from autorizacoes_institucionais
                where organizacao_id = v_org and paciente_id = p_usuario and status <> 'desvinculada') then
      raise exception 'Você já está vinculado a esta instituição.';
    end if;
    insert into autorizacoes_institucionais (organizacao_id, paciente_id) values (v_org, p_usuario);
    perform org_auditar(p_usuario, v_org, p_usuario, 'paciente_vinculado');
  else
    if exists (select 1 from organizacao_membros
                where organizacao_id = v_org and usuario_id = p_usuario and status = 'ativo') then
      raise exception 'Você já faz parte desta instituição.';
    end if;
    insert into organizacao_membros (organizacao_id, usuario_id, papel) values (v_org, p_usuario, v_papel);
    perform org_auditar(p_usuario, v_org, null, 'membro_entrou', jsonb_build_object('papel', v_papel));
  end if;
  return jsonb_build_object('organizacao_id', v_org, 'papel', v_papel,
                            'nome', (select nome from organizacoes where id = v_org));
end;
$$;

-- tira o membro da instituição: perde na hora as equipes e os pacientes de lá
create or replace function public.org_remover_membro(p_ator uuid, p_org uuid, p_membro uuid)
returns void language plpgsql set search_path = public as $$
begin
  if p_ator <> p_membro then
    perform org_exigir_admin(p_ator, p_org);
  end if;
  if exists (select 1 from organizacao_membros where organizacao_id = p_org and usuario_id = p_membro
              and status = 'ativo' and papel = 'admin_institucional')
     and (select count(*) from organizacao_membros where organizacao_id = p_org and status = 'ativo'
           and papel = 'admin_institucional') = 1 then
    raise exception 'A instituição precisa de pelo menos um administrador.';
  end if;
  update organizacao_membros set status = 'removido', removido_em = now(), removido_por = p_ator
   where organizacao_id = p_org and usuario_id = p_membro and status = 'ativo';
  update equipe_membros em set status = 'removido', removido_em = now()
    from equipes e
   where e.id = em.equipe_id and e.organizacao_id = p_org and em.usuario_id = p_membro and em.status = 'ativo';
  update atribuicoes_paciente set status = 'removida', removido_em = now()
   where organizacao_id = p_org and membro_id = p_membro and status = 'ativa';
  perform org_auditar(p_ator, p_org, null, 'membro_removido', jsonb_build_object('membro', p_membro));
end;
$$;

-- ---------------------------------------------------------------------------
-- 5. Equipes e atribuição de pacientes
-- ---------------------------------------------------------------------------
create or replace function public.org_criar_equipe(p_ator uuid, p_org uuid, p_nome text)
returns uuid language plpgsql set search_path = public as $$
declare v_equipe uuid;
begin
  perform org_exigir_admin(p_ator, p_org);
  insert into equipes (organizacao_id, nome, criado_por) values (p_org, trim(p_nome), p_ator) returning id into v_equipe;
  perform org_auditar(p_ator, p_org, null, 'equipe_criada');
  return v_equipe;
end;
$$;

create or replace function public.org_equipe_membro(p_ator uuid, p_equipe uuid, p_membro uuid, p_adicionar boolean)
returns void language plpgsql set search_path = public as $$
declare v_org uuid;
begin
  select organizacao_id into v_org from equipes where id = p_equipe and ativa;
  if v_org is null then raise exception 'Equipe não encontrada.'; end if;
  perform org_exigir_admin(p_ator, v_org);
  if p_adicionar then
    if not exists (select 1 from organizacao_membros where organizacao_id = v_org and usuario_id = p_membro
                    and status = 'ativo') then
      raise exception 'Essa pessoa não é membro da instituição.';
    end if;
    insert into equipe_membros (equipe_id, usuario_id)
    select p_equipe, p_membro
     where not exists (select 1 from equipe_membros where equipe_id = p_equipe and usuario_id = p_membro
                        and status = 'ativo');
  else
    update equipe_membros set status = 'removido', removido_em = now()
     where equipe_id = p_equipe and usuario_id = p_membro and status = 'ativo';
  end if;
  perform org_auditar(p_ator, v_org, null, case when p_adicionar then 'equipe_membro_incluido'
                                                else 'equipe_membro_retirado' end,
                      jsonb_build_object('membro', p_membro));
end;
$$;

create or replace function public.org_atribuir(p_ator uuid, p_org uuid, p_paciente uuid, p_equipe uuid, p_membro uuid)
returns void language plpgsql set search_path = public as $$
begin
  perform org_exigir_admin(p_ator, p_org);
  if not exists (select 1 from autorizacoes_institucionais where organizacao_id = p_org and paciente_id = p_paciente
                  and status <> 'desvinculada') then
    raise exception 'Este paciente não está vinculado à instituição.';
  end if;
  if (p_equipe is null) = (p_membro is null) then
    raise exception 'Escolha uma equipe ou um membro.';
  end if;
  if p_equipe is not null and not exists (select 1 from equipes where id = p_equipe and organizacao_id = p_org and ativa) then
    raise exception 'Equipe não encontrada.';
  end if;
  if p_membro is not null and not exists (select 1 from organizacao_membros where organizacao_id = p_org
                                           and usuario_id = p_membro and status = 'ativo') then
    raise exception 'Essa pessoa não é membro da instituição.';
  end if;
  insert into atribuicoes_paciente (organizacao_id, paciente_id, equipe_id, membro_id, criado_por)
  select p_org, p_paciente, p_equipe, p_membro, p_ator
   where not exists (select 1 from atribuicoes_paciente where organizacao_id = p_org and paciente_id = p_paciente
                      and status = 'ativa' and equipe_id is not distinct from p_equipe
                      and membro_id is not distinct from p_membro);
  perform org_auditar(p_ator, p_org, p_paciente, 'paciente_atribuido');
end;
$$;

create or replace function public.org_remover_atribuicao(p_ator uuid, p_atribuicao uuid)
returns void language plpgsql set search_path = public as $$
declare v_org uuid; v_pac uuid;
begin
  select organizacao_id, paciente_id into v_org, v_pac from atribuicoes_paciente where id = p_atribuicao;
  if v_org is null then return; end if;
  perform org_exigir_admin(p_ator, v_org);
  update atribuicoes_paciente set status = 'removida', removido_em = now() where id = p_atribuicao and status = 'ativa';
  perform org_auditar(p_ator, v_org, v_pac, 'atribuicao_removida');
end;
$$;

-- ---------------------------------------------------------------------------
-- 6. Painéis (só dados administrativos: nomes, papéis, equipes e situação da autorização)
-- ---------------------------------------------------------------------------
create or replace function public.org_painel(p_ator uuid, p_org uuid)
returns jsonb language plpgsql stable set search_path = public as $$
begin
  perform org_exigir_admin(p_ator, p_org);
  return jsonb_build_object(
    'organizacao', (select jsonb_build_object('id', id, 'nome', nome, 'tipo', tipo) from organizacoes where id = p_org),
    'membros', coalesce((select jsonb_agg(jsonb_build_object('usuario_id', m.usuario_id, 'nome', org_nome_pessoa(m.usuario_id),
                                   'papel', m.papel) order by org_nome_pessoa(m.usuario_id))
                           from organizacao_membros m where m.organizacao_id = p_org and m.status = 'ativo'), '[]'),
    'equipes', coalesce((select jsonb_agg(jsonb_build_object('id', e.id, 'nome', e.nome,
                                   'membros', coalesce((select jsonb_agg(em.usuario_id) from equipe_membros em
                                                         where em.equipe_id = e.id and em.status = 'ativo'), '[]'))
                                   order by e.nome)
                           from equipes e where e.organizacao_id = p_org and e.ativa), '[]'),
    'pacientes', coalesce((select jsonb_agg(jsonb_build_object('paciente_id', a.paciente_id,
                                   'nome', org_nome_pessoa(a.paciente_id), 'autorizacao', a.status,
                                   'atribuicoes', coalesce((select jsonb_agg(jsonb_build_object(
                                        'id', t.id, 'equipe_id', t.equipe_id,
                                        'equipe', (select nome from equipes where id = t.equipe_id),
                                        'membro_id', t.membro_id,
                                        'membro', case when t.membro_id is null then null
                                                       else org_nome_pessoa(t.membro_id) end))
                                      from atribuicoes_paciente t where t.organizacao_id = p_org
                                       and t.paciente_id = a.paciente_id and t.status = 'ativa'), '[]'))
                                   order by org_nome_pessoa(a.paciente_id))
                           from autorizacoes_institucionais a
                          where a.organizacao_id = p_org and a.status <> 'desvinculada'), '[]'),
    'convites', coalesce((select jsonb_agg(jsonb_build_object('codigo_hash', c.codigo_hash, 'papel', c.papel,
                                   'expira_em', c.expira_em) order by c.criado_em desc)
                           from convites_organizacao c where c.organizacao_id = p_org and c.usado_em is null
                            and c.cancelado_em is null and c.expira_em > now()), '[]'));
end;
$$;

-- instituições de que a pessoa faz parte (com o papel e as equipes dela)
create or replace function public.org_minhas(p_usuario uuid)
returns jsonb language sql stable set search_path = public as $$
  select coalesce(jsonb_agg(jsonb_build_object('organizacao_id', o.id, 'nome', o.nome, 'tipo', o.tipo,
                     'papel', m.papel,
                     'equipes', coalesce((select jsonb_agg(e.nome order by e.nome) from equipe_membros em
                                            join equipes e on e.id = em.equipe_id
                                           where em.usuario_id = p_usuario and em.status = 'ativo'
                                             and e.organizacao_id = o.id and e.ativa), '[]'))
                   order by o.nome), '[]')
    from organizacao_membros m join organizacoes o on o.id = m.organizacao_id
   where m.usuario_id = p_usuario and m.status = 'ativo' and o.ativa
$$;

-- ---------------------------------------------------------------------------
-- 7. Lado do paciente: ver, autorizar, revogar, desvincular
-- ---------------------------------------------------------------------------
create or replace function public.paciente_orgs(p_paciente uuid)
returns jsonb language sql stable set search_path = public as $$
  select coalesce(jsonb_agg(jsonb_build_object('organizacao_id', o.id, 'nome', o.nome, 'tipo', o.tipo,
                     'status', a.status, 'permissoes', a.permissoes,
                     'equipes', coalesce((select jsonb_agg(distinct e.nome) from atribuicoes_paciente t
                                            join equipes e on e.id = t.equipe_id
                                           where t.organizacao_id = o.id and t.paciente_id = p_paciente
                                             and t.status = 'ativa'), '[]'),
                     'pessoas', coalesce((select jsonb_agg(distinct org_nome_pessoa(t.membro_id))
                                            from atribuicoes_paciente t
                                           where t.organizacao_id = o.id and t.paciente_id = p_paciente
                                             and t.status = 'ativa' and t.membro_id is not null), '[]'))
                   order by o.nome), '[]')
    from autorizacoes_institucionais a join organizacoes o on o.id = a.organizacao_id
   where a.paciente_id = p_paciente and a.status <> 'desvinculada'
$$;

create or replace function public.paciente_autorizar(p_paciente uuid, p_org uuid, p_permissoes text[])
returns void language plpgsql set search_path = public as $$
begin
  update autorizacoes_institucionais
     set status = 'ativa', permissoes = coalesce(p_permissoes, '{}'), autorizado_em = now(), revogado_em = null
   where organizacao_id = p_org and paciente_id = p_paciente and status <> 'desvinculada';
  if not found then raise exception 'Você não está vinculado a esta instituição.'; end if;
  perform org_auditar(p_paciente, p_org, p_paciente, 'autorizacao_concedida',
                      jsonb_build_object('permissoes', to_jsonb(coalesce(p_permissoes, '{}'))));
end;
$$;

create or replace function public.paciente_revogar(p_paciente uuid, p_org uuid)
returns void language plpgsql set search_path = public as $$
begin
  update autorizacoes_institucionais set status = 'revogada', revogado_em = now()
   where organizacao_id = p_org and paciente_id = p_paciente and status = 'ativa';
  perform org_auditar(p_paciente, p_org, p_paciente, 'autorizacao_revogada');
end;
$$;

create or replace function public.paciente_desvincular(p_paciente uuid, p_org uuid)
returns void language plpgsql set search_path = public as $$
begin
  update autorizacoes_institucionais set status = 'desvinculada', desvinculado_em = now()
   where organizacao_id = p_org and paciente_id = p_paciente and status <> 'desvinculada';
  update atribuicoes_paciente set status = 'removida', removido_em = now()
   where organizacao_id = p_org and paciente_id = p_paciente and status = 'ativa';
  perform org_auditar(p_paciente, p_org, p_paciente, 'paciente_desvinculado');
end;
$$;

-- ---------------------------------------------------------------------------
-- 8. Acesso de um membro a um paciente (usado pelo autorizador do app)
-- ---------------------------------------------------------------------------
create or replace function public.acesso_institucional(p_paciente uuid, p_ator uuid)
returns table (organizacao_id uuid, papel text, permissoes text[])
language sql stable set search_path = public as $$
  select x.organizacao_id, x.papel, x.permissoes from (
  select a.organizacao_id, m.papel,
         array(select unnest(a.permissoes) intersect select unnest(permissoes_padrao(m.papel))) as permissoes
    from autorizacoes_institucionais a
    join organizacoes o on o.id = a.organizacao_id and o.ativa
    join organizacao_membros m on m.organizacao_id = a.organizacao_id and m.usuario_id = p_ator and m.status = 'ativo'
   where a.paciente_id = p_paciente and a.status = 'ativa'
     and exists (select 1 from atribuicoes_paciente t
                  where t.organizacao_id = a.organizacao_id and t.paciente_id = p_paciente and t.status = 'ativa'
                    and (t.membro_id = p_ator
                         or exists (select 1 from equipe_membros em join equipes e on e.id = em.equipe_id
                                     where em.equipe_id = t.equipe_id and e.ativa and em.usuario_id = p_ator
                                       and em.status = 'ativo')))
  ) x
   where cardinality(x.permissoes) > 0       -- administrador (sem permissão clínica) não ganha acesso nenhum
$$;

create or replace function public.pacientes_institucionais(p_ator uuid)
returns table (id uuid, email text, nome text, organizacao text)
language sql stable set search_path = public as $$
  select distinct on (u.id) u.id, u.email, coalesce(p.nome, ''), o.nome
    from autorizacoes_institucionais a
    join organizacoes o on o.id = a.organizacao_id and o.ativa
    join usuarios u on u.id = a.paciente_id
    left join perfis p on p.usuario_id = u.id
   where a.status = 'ativa' and a.paciente_id <> p_ator
     and exists (select 1 from acesso_institucional(a.paciente_id, p_ator) x where x.organizacao_id = a.organizacao_id)
   order by u.id
$$;

-- nomes de quem é (ou foi) membro das instituições ligadas ao paciente: só para mostrar
-- "quem registrou" no histórico (nenhum dado clínico)
create or replace function public.atendentes_institucionais(p_paciente uuid)
returns table (id uuid, nome text, organizacao text)
language sql stable set search_path = public as $$
  select distinct on (m.usuario_id) m.usuario_id, org_nome_pessoa(m.usuario_id), o.nome
    from autorizacoes_institucionais a
    join organizacoes o on o.id = a.organizacao_id
    join organizacao_membros m on m.organizacao_id = a.organizacao_id
   where a.paciente_id = p_paciente
   order by m.usuario_id, m.entrou_em desc
$$;

-- ---------------------------------------------------------------------------
-- 9. Proteção igual às demais tabelas e funções (só o servidor do app acessa)
-- ---------------------------------------------------------------------------
do $$
declare t text;
begin
  foreach t in array array['organizacoes','organizacao_membros','equipes','equipe_membros',
                           'autorizacoes_institucionais','atribuicoes_paciente','convites_organizacao'] loop
    execute format('alter table public.%I enable row level security', t);
    execute format('revoke all on public.%I from anon, authenticated', t);
    execute format('grant select, insert, update on public.%I to service_role', t);
  end loop;
end $$;

do $$
declare f text;
begin
  foreach f in array array[
    'permissoes_padrao(text)', 'org_auditar(uuid,uuid,uuid,text,jsonb)', 'org_exigir_admin(uuid,uuid)',
    'org_nome_pessoa(uuid)', 'org_criar(uuid,text,text)', 'org_convidar(uuid,uuid,text,text,timestamptz)',
    'org_cancelar_convite(uuid,text)', 'org_ver_convite(text)', 'org_aceitar_convite(text,uuid)',
    'org_remover_membro(uuid,uuid,uuid)', 'org_criar_equipe(uuid,uuid,text)',
    'org_equipe_membro(uuid,uuid,uuid,boolean)', 'org_atribuir(uuid,uuid,uuid,uuid,uuid)',
    'org_remover_atribuicao(uuid,uuid)', 'org_painel(uuid,uuid)', 'org_minhas(uuid)', 'paciente_orgs(uuid)',
    'paciente_autorizar(uuid,uuid,text[])', 'paciente_revogar(uuid,uuid)', 'paciente_desvincular(uuid,uuid)',
    'acesso_institucional(uuid,uuid)', 'pacientes_institucionais(uuid)', 'atendentes_institucionais(uuid)'] loop
    execute format('revoke execute on function public.%s from public, anon, authenticated', f);
    execute format('grant execute on function public.%s to service_role', f);
  end loop;
end $$;
