-- DoseCerta · 10 · Conta compartilhada (o cuidador entra com o próprio e-mail)
-- Rode DEPOIS dos arquivos 01 a 09. Pode rodar de novo sem perder dados.
--
-- O paciente gera um código de convite na tela Rede. O cuidador entra no app com a
-- conta dele, digita o código e passa a ver e marcar os remédios do paciente.
-- O paciente pode tirar o acesso a qualquer momento.

-- Quem acompanha quem
create table if not exists public.acessos (
  paciente_id  uuid not null references public.usuarios (id) on delete cascade,
  cuidador_id  uuid not null references public.usuarios (id) on delete cascade,
  criado_em    timestamptz not null default now(),
  primary key (paciente_id, cuidador_id),
  check (paciente_id <> cuidador_id)
);
create index if not exists acessos_cuidador_idx on public.acessos (cuidador_id);

-- Convites: guarda só o resumo (sha256) do código; vale 48 horas e uma vez só
create table if not exists public.convites (
  codigo_hash  text primary key,
  paciente_id  uuid not null references public.usuarios (id) on delete cascade,
  criado_em    timestamptz not null default now(),
  expira_em    timestamptz not null,
  usado_em     timestamptz
);
create index if not exists convites_paciente_idx on public.convites (paciente_id);

alter table public.acessos  enable row level security;
alter table public.convites enable row level security;
revoke all on public.acessos, public.convites from anon, authenticated;

-- Usa um convite. Devolve o paciente, ou null se o código não vale.
create or replace function public.aceitar_convite(p_codigo_hash text, p_cuidador uuid)
returns uuid
language plpgsql
set search_path = public
as $$
declare
  v_paciente uuid;
begin
  update convites
     set usado_em = now()
   where codigo_hash = p_codigo_hash and usado_em is null and expira_em > now()
     and paciente_id <> p_cuidador
  returning paciente_id into v_paciente;
  if v_paciente is null then
    return null;
  end if;
  insert into acessos (paciente_id, cuidador_id) values (v_paciente, p_cuidador)
  on conflict do nothing;
  return v_paciente;
end;
$$;

-- Pessoas que um cuidador acompanha
create or replace function public.listar_pacientes(p_cuidador uuid)
returns table (id uuid, email text, nome text)
language sql stable
set search_path = public
as $$
  select u.id, u.email, coalesce(p.nome, '')
    from acessos a
    join usuarios u on u.id = a.paciente_id
    left join perfis p on p.usuario_id = u.id
   where a.cuidador_id = p_cuidador
   order by coalesce(nullif(p.nome, ''), u.email)
$$;

-- Cuidadores que acompanham um paciente
create or replace function public.listar_cuidadores(p_paciente uuid)
returns table (id uuid, email text, nome text)
language sql stable
set search_path = public
as $$
  select u.id, u.email, coalesce(p.nome, '')
    from acessos a
    join usuarios u on u.id = a.cuidador_id
    left join perfis p on p.usuario_id = u.id
   where a.paciente_id = p_paciente
   order by u.email
$$;

revoke execute on function public.aceitar_convite(text, uuid) from public, anon, authenticated;
revoke execute on function public.listar_pacientes(uuid) from public, anon, authenticated;
revoke execute on function public.listar_cuidadores(uuid) from public, anon, authenticated;

-- Limpeza diária dos convites vencidos (03:23)
select cron.schedule('dosecerta-convites', '23 3 * * *',
                     'delete from public.convites where expira_em < now() - interval ''7 days''');
