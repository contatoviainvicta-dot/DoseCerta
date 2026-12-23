-- DoseCerta · 32 · Administração da plataforma e autorização para criar instituições
-- Rode DEPOIS do arquivo 31. Pode rodar de novo. Só ACRESCENTA (para desfazer: 32_desfazer.sql).
--
-- Antes: qualquer conta (paciente, familiar, cuidador) criava uma instituição e virava administradora.
-- Agora: só cria quem o ADMINISTRADOR DA PLATAFORMA autorizou (ou o próprio administrador da plataforma).
--
-- Administrador da plataforma: autoridade separada, gravada SÓ pelo SQL Editor do Supabase (o app nem
-- consegue gravar nessa tabela). Ele não entra no painel das instituições e não vê dados de saúde:
-- só autoriza quem cria, desativa/reativa instituições e marca instituições antigas como revisadas.
--
-- Instituições e administradores que já existem continuam como estão.
--
-- Depois de rodar, cadastre VOCÊ como administrador da plataforma (troque o e-mail):
--   insert into public.administradores_plataforma (usuario_id)
--   select id from public.usuarios where lower(email) = lower('seu-email@exemplo.com')
--   on conflict do nothing;

-- ---------------------------------------------------------------------------
-- 1. Tabelas
-- ---------------------------------------------------------------------------
create table if not exists public.administradores_plataforma (
  usuario_id  uuid primary key references public.usuarios (id) on delete cascade,
  criado_em   timestamptz not null default now(),
  observacao  text check (char_length(observacao) <= 200)
);

create table if not exists public.permissoes_plataforma (
  id            bigint generated always as identity primary key,
  usuario_id    uuid not null references public.usuarios (id) on delete cascade,
  permissao     text not null check (permissao in ('criar_instituicao')),
  concedida_por uuid references public.usuarios (id) on delete set null,
  concedida_em  timestamptz not null default now(),
  revogada_por  uuid references public.usuarios (id) on delete set null,
  revogada_em   timestamptz
);
create unique index if not exists permissoes_plataforma_ativa
  on public.permissoes_plataforma (usuario_id, permissao) where revogada_em is null;

-- instituições antigas que o administrador da plataforma já conferiu (não mexe na tabela organizacoes)
create table if not exists public.instituicoes_revisadas (
  organizacao_id uuid primary key references public.organizacoes (id) on delete cascade,
  revisada_por   uuid references public.usuarios (id) on delete set null,
  revisada_em    timestamptz not null default now()
);

alter table public.administradores_plataforma enable row level security;
alter table public.permissoes_plataforma enable row level security;
alter table public.instituicoes_revisadas enable row level security;
revoke all on public.administradores_plataforma, public.permissoes_plataforma, public.instituicoes_revisadas
  from public, anon, authenticated;
-- o servidor do app só LÊ quem é administrador da plataforma: gravar, só pelo SQL Editor
revoke insert, update, delete, truncate on public.administradores_plataforma from service_role;
grant select on public.administradores_plataforma to service_role;
grant select, insert, update on public.permissoes_plataforma, public.instituicoes_revisadas to service_role;

-- ---------------------------------------------------------------------------
-- 2. Quem pode o quê
-- ---------------------------------------------------------------------------
create or replace function public.plataforma_eh_admin(p_usuario uuid)
returns boolean language sql stable set search_path = public as $$
  select exists (select 1 from administradores_plataforma where usuario_id = p_usuario)
$$;

create or replace function public.pode_criar_instituicao(p_usuario uuid)
returns boolean language sql stable set search_path = public as $$
  select plataforma_eh_admin(p_usuario)
      or exists (select 1 from permissoes_plataforma
                  where usuario_id = p_usuario and permissao = 'criar_instituicao' and revogada_em is null)
$$;

create or replace function public.plataforma_exigir_admin(p_ator uuid)
returns void language plpgsql set search_path = public as $$
begin
  if p_ator is null or not plataforma_eh_admin(p_ator) then
    raise exception 'Só a administração da plataforma pode fazer isso.';
  end if;
end;
$$;

-- ---------------------------------------------------------------------------
-- 3. Criar instituição: agora exige autorização (o resto continua igual ao arquivo 23)
-- ---------------------------------------------------------------------------
create or replace function public.org_criar(p_ator uuid, p_nome text, p_tipo text)
returns uuid language plpgsql set search_path = public as $$
declare v_org uuid;
begin
  if p_ator is null or not pode_criar_instituicao(p_ator) then
    raise exception 'Você não tem autorização para criar instituições. Fale com a equipe do Dose Certa.';
  end if;
  insert into organizacoes (nome, tipo, criado_por) values (trim(p_nome), p_tipo, p_ator) returning id into v_org;
  insert into organizacao_membros (organizacao_id, usuario_id, papel) values (v_org, p_ator, 'admin_institucional');
  perform org_auditar(p_ator, v_org, null, 'org_criada');
  return v_org;
end;
$$;

-- ---------------------------------------------------------------------------
-- 4. Funções da administração da plataforma (todas conferem o administrador e ficam na auditoria)
-- ---------------------------------------------------------------------------
create or replace function public.plataforma_conceder(p_ator uuid, p_email text)
returns jsonb language plpgsql set search_path = public as $$
declare v_usuario uuid;
begin
  perform plataforma_exigir_admin(p_ator);
  select id into v_usuario from usuarios where lower(email) = lower(trim(p_email));
  if v_usuario is null then
    raise exception 'Não encontrei uma conta com esse e-mail. A pessoa precisa criar a conta primeiro.';
  end if;
  if v_usuario = p_ator then
    raise exception 'Ninguém concede permissão a si mesmo.';
  end if;
  insert into permissoes_plataforma (usuario_id, permissao, concedida_por)
  select v_usuario, 'criar_instituicao', p_ator
   where not exists (select 1 from permissoes_plataforma where usuario_id = v_usuario
                       and permissao = 'criar_instituicao' and revogada_em is null);
  perform org_auditar(p_ator, null, null, 'plataforma_permissao_concedida',
                      jsonb_build_object('usuario', v_usuario, 'permissao', 'criar_instituicao'));
  return jsonb_build_object('usuario_id', v_usuario, 'nome', org_nome_pessoa(v_usuario));
end;
$$;

create or replace function public.plataforma_revogar(p_ator uuid, p_usuario uuid)
returns void language plpgsql set search_path = public as $$
begin
  perform plataforma_exigir_admin(p_ator);
  update permissoes_plataforma set revogada_em = now(), revogada_por = p_ator
   where usuario_id = p_usuario and permissao = 'criar_instituicao' and revogada_em is null;
  if not found then raise exception 'Essa pessoa não tem a permissão.'; end if;
  perform org_auditar(p_ator, null, null, 'plataforma_permissao_retirada',
                      jsonb_build_object('usuario', p_usuario, 'permissao', 'criar_instituicao'));
end;
$$;

create or replace function public.plataforma_autorizados(p_ator uuid)
returns jsonb language plpgsql stable set search_path = public as $$
begin
  perform plataforma_exigir_admin(p_ator);
  return coalesce((select jsonb_agg(jsonb_build_object('usuario_id', p.usuario_id, 'nome', org_nome_pessoa(p.usuario_id),
                                                       'email', u.email, 'desde', p.concedida_em)
                                    order by p.concedida_em desc)
                     from permissoes_plataforma p join usuarios u on u.id = p.usuario_id
                    where p.permissao = 'criar_instituicao' and p.revogada_em is null), '[]'::jsonb);
end;
$$;

-- lista para a plataforma: nomes e números, NADA clínico
create or replace function public.plataforma_instituicoes(p_ator uuid)
returns jsonb language plpgsql stable set search_path = public as $$
begin
  perform plataforma_exigir_admin(p_ator);
  return coalesce((select jsonb_agg(jsonb_build_object(
      'id', o.id, 'nome', o.nome, 'tipo', o.tipo, 'ativa', o.ativa, 'criado_em', o.criado_em,
      'criado_por', case when o.criado_por is null then null else org_nome_pessoa(o.criado_por) end,
      'sem_autorizacao', not plataforma_eh_admin(o.criado_por) and not exists (
          select 1 from permissoes_plataforma p where p.usuario_id = o.criado_por
             and p.permissao = 'criar_instituicao' and p.concedida_em <= o.criado_em),
      'revisada', exists (select 1 from instituicoes_revisadas r where r.organizacao_id = o.id),
      'membros', (select count(*) from organizacao_membros m where m.organizacao_id = o.id and m.status = 'ativo'),
      'administradores', coalesce((select jsonb_agg(org_nome_pessoa(m.usuario_id)) from organizacao_membros m
                                    where m.organizacao_id = o.id and m.status = 'ativo'
                                      and m.papel = 'admin_institucional'), '[]'::jsonb),
      'pacientes', (select count(*) from autorizacoes_institucionais a
                     where a.organizacao_id = o.id and a.status <> 'desvinculada'))
    order by o.ativa desc, o.nome) from organizacoes o), '[]'::jsonb);
end;
$$;

create or replace function public.plataforma_ativar_instituicao(p_ator uuid, p_org uuid, p_ativa boolean)
returns void language plpgsql set search_path = public as $$
begin
  perform plataforma_exigir_admin(p_ator);
  update organizacoes set ativa = coalesce(p_ativa, false) where id = p_org;
  if not found then raise exception 'Instituição não encontrada.'; end if;
  perform org_auditar(p_ator, p_org, null,
                      case when p_ativa then 'plataforma_instituicao_reativada' else 'plataforma_instituicao_desativada' end);
end;
$$;

create or replace function public.plataforma_revisar_instituicao(p_ator uuid, p_org uuid)
returns void language plpgsql set search_path = public as $$
begin
  perform plataforma_exigir_admin(p_ator);
  if not exists (select 1 from organizacoes where id = p_org) then
    raise exception 'Instituição não encontrada.';
  end if;
  insert into instituicoes_revisadas (organizacao_id, revisada_por) values (p_org, p_ator)
  on conflict (organizacao_id) do nothing;
  perform org_auditar(p_ator, p_org, null, 'plataforma_instituicao_revisada');
end;
$$;

-- ---------------------------------------------------------------------------
-- 5. Só o servidor do app executa (as chaves públicas não)
-- ---------------------------------------------------------------------------
do $$
declare f text;
begin
  foreach f in array array[
    'plataforma_eh_admin(uuid)', 'pode_criar_instituicao(uuid)', 'plataforma_exigir_admin(uuid)',
    'org_criar(uuid,text,text)', 'plataforma_conceder(uuid,text)', 'plataforma_revogar(uuid,uuid)',
    'plataforma_autorizados(uuid)', 'plataforma_instituicoes(uuid)',
    'plataforma_ativar_instituicao(uuid,uuid,boolean)', 'plataforma_revisar_instituicao(uuid,uuid)'] loop
    execute format('revoke execute on function public.%s from public, anon, authenticated', f);
    execute format('grant execute on function public.%s to service_role', f);
  end loop;
end $$;
