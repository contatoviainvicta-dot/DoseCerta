-- DoseCerta · 21 · Central 3.0 — Fase 1: permissões por paciente e auditoria
-- Rode DEPOIS dos arquivos 01 a 20. Pode rodar de novo sem perder dados.
--
-- Só ACRESCENTA: nenhuma tabela, coluna ou função existente é apagada ou alterada.
-- A tabela "acessos" continua sendo a lista de quem acompanha quem; esta tabela
-- nova guarda O QUE cada pessoa pode fazer e o histórico (nada é apagado).

-- ---------------------------------------------------------------------------
-- 1. Permissões de cada pessoa sobre cada paciente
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
    else array[]::text[]
  end
$$;

create table if not exists public.permissoes_paciente (
  id             uuid primary key default gen_random_uuid(),
  paciente_id    uuid not null references public.usuarios (id) on delete cascade,
  ator_id        uuid not null references public.usuarios (id) on delete cascade,
  papel          text not null default 'familiar'
                 check (papel in ('familiar','cuidador','supervisor','admin_institucional','profissional_saude')),
  permissoes     text[] not null default '{}'
                 check (permissoes <@ array[
                   'visualizar_medicamentos','gerenciar_medicamentos','registrar_doses','visualizar_historico_doses',
                   'registrar_sinais_vitais','registrar_sintomas','visualizar_relatorios','visualizar_consultas',
                   'gerenciar_consultas','gerenciar_cuidadores','visualizar_estoque','gerenciar_estoque',
                   'editar_perfil']::text[]),
  origem         text not null default 'convite',          -- convite | migracao
  status         text not null default 'ativo' check (status in ('ativo','revogado')),
  concedido_por  uuid references public.usuarios (id) on delete set null,
  concedido_em   timestamptz not null default now(),
  revogado_em    timestamptz,
  revogado_por   uuid references public.usuarios (id) on delete set null,
  check (paciente_id <> ator_id)
);
-- no máximo uma permissão ATIVA por par; as revogadas ficam como histórico
create unique index if not exists permissoes_paciente_ativa
  on public.permissoes_paciente (paciente_id, ator_id) where status = 'ativo';
create index if not exists permissoes_paciente_ator_idx on public.permissoes_paciente (ator_id) where status = 'ativo';

-- ---------------------------------------------------------------------------
-- 2. Auditoria: só aceita inclusão (não dá para alterar nem apagar)
--    "detalhes" guarda só o nome da operação, nunca dado clínico.
-- ---------------------------------------------------------------------------
create table if not exists public.auditoria_acessos (
  id              bigint generated always as identity primary key,
  quando          timestamptz not null default now(),
  ator_id         uuid,
  paciente_id     uuid,
  organizacao_id  uuid,
  acao            text not null,
  permissao       text,
  resultado       text not null check (resultado in ('permitido','negado','observado')),
  detalhes        jsonb not null default '{}'::jsonb
);
create index if not exists auditoria_paciente_idx on public.auditoria_acessos (paciente_id, quando desc);
create index if not exists auditoria_ator_idx on public.auditoria_acessos (ator_id, quando desc);

create or replace function public.auditoria_somente_inclusao()
returns trigger
language plpgsql
as $$
begin
  raise exception 'auditoria_acessos aceita apenas inclusão';
end;
$$;
drop trigger if exists auditoria_sem_alterar on public.auditoria_acessos;
create trigger auditoria_sem_alterar before update or delete on public.auditoria_acessos
  for each row execute function public.auditoria_somente_inclusao();
drop trigger if exists auditoria_sem_truncar on public.auditoria_acessos;
create trigger auditoria_sem_truncar before truncate on public.auditoria_acessos
  for each statement execute function public.auditoria_somente_inclusao();

-- ---------------------------------------------------------------------------
-- 3. Mantém permissoes_paciente igual a "acessos" (convite aceito / acesso removido)
-- ---------------------------------------------------------------------------
create or replace function public.acessos_sincronizar()
returns trigger
language plpgsql
set search_path = public
as $$
begin
  if tg_op = 'INSERT' then
    insert into permissoes_paciente (paciente_id, ator_id, papel, permissoes, origem, concedido_por)
    select new.paciente_id, new.cuidador_id, 'familiar', permissoes_padrao('familiar'), 'convite', new.paciente_id
     where not exists (select 1 from permissoes_paciente
                        where paciente_id = new.paciente_id and ator_id = new.cuidador_id and status = 'ativo');
    insert into auditoria_acessos (ator_id, paciente_id, acao, resultado, detalhes)
    values (new.cuidador_id, new.paciente_id, 'vinculo_criado', 'permitido', '{"papel":"familiar"}'::jsonb);
    return new;
  end if;
  update permissoes_paciente
     set status = 'revogado', revogado_em = now()
   where paciente_id = old.paciente_id and ator_id = old.cuidador_id and status = 'ativo';
  insert into auditoria_acessos (ator_id, paciente_id, acao, resultado)
  values (old.cuidador_id, old.paciente_id, 'vinculo_revogado', 'permitido');
  return old;
end;
$$;
drop trigger if exists acessos_sincronizar on public.acessos;
create trigger acessos_sincronizar after insert or delete on public.acessos
  for each row execute function public.acessos_sincronizar();

-- Quem já acompanha alguém hoje continua podendo fazer tudo o que fazia
-- (papel "familiar"). Só a gestão de cuidadores e do Telegram fica com o paciente.
insert into public.permissoes_paciente (paciente_id, ator_id, papel, permissoes, origem, concedido_por, concedido_em)
select a.paciente_id, a.cuidador_id, 'familiar', public.permissoes_padrao('familiar'), 'migracao',
       a.paciente_id, a.criado_em
  from public.acessos a
 where not exists (select 1 from public.permissoes_paciente p
                    where p.paciente_id = a.paciente_id and p.ator_id = a.cuidador_id and p.status = 'ativo');

-- ---------------------------------------------------------------------------
-- 4. Modo da checagem: "observar" (só registra) ou "bloquear"
--    Para passar a bloquear, depois de alguns dias:
--    update public.configuracoes set valor = 'bloquear' where chave = 'autorizacao_modo';
-- ---------------------------------------------------------------------------
insert into public.configuracoes (chave, valor) values ('autorizacao_modo', 'observar')
on conflict (chave) do nothing;

-- ---------------------------------------------------------------------------
-- 5. Proteção igual às demais tabelas (só o servidor do app acessa)
-- ---------------------------------------------------------------------------
alter table public.permissoes_paciente enable row level security;
alter table public.auditoria_acessos   enable row level security;
revoke all on public.permissoes_paciente, public.auditoria_acessos from anon, authenticated;
grant select, insert, update on public.permissoes_paciente to service_role;
grant select, insert on public.auditoria_acessos to service_role;
revoke update, delete, truncate on public.auditoria_acessos from service_role;   -- auditoria: só inclusão
revoke execute on function public.permissoes_padrao(text) from public, anon, authenticated;
revoke execute on function public.acessos_sincronizar() from public, anon, authenticated;
revoke execute on function public.auditoria_somente_inclusao() from public, anon, authenticated;
grant execute on function public.permissoes_padrao(text) to service_role;
grant execute on function public.acessos_sincronizar() to service_role;
grant execute on function public.auditoria_somente_inclusao() to service_role;
