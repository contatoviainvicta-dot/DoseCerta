-- DoseCerta · 04 · Contas (login com e-mail e senha)
-- Rode DEPOIS dos arquivos 01, 02 e 03. Pode rodar de novo sem perder dados.
-- Cada conta passa a ver só os próprios remédios, doses, sinais e cuidador.
-- Os dados que já existiam ficam com a PRIMEIRA conta criada no app.

-- Contas: a senha nunca é guardada, só um "resumo" (hash) dela
create table if not exists public.usuarios (
  id             uuid primary key default gen_random_uuid(),
  email          text not null unique check (email = lower(trim(email)) and position('@' in email) > 1),
  senha_hash     text not null,
  criado_em      timestamptz not null default now(),
  ultimo_acesso  timestamptz
);

-- Perfil de cada conta (substitui a tabela "perfil", que tinha uma linha só)
create table if not exists public.perfis (
  usuario_id         uuid primary key references public.usuarios (id) on delete cascade,
  nome               text    not null default '',
  fonte              text    not null default 'padrao'   check (fonte  in ('padrao', 'grande')),
  paleta             text    not null default 'petroleo' check (paleta in ('petroleo', 'contraste')),
  alerta_cuidador    boolean not null default true,
  alerta_sonoro      boolean not null default true,
  lembrete_agua      boolean not null default false,
  cuidador_nome      text,
  cuidador_relacao   text,
  cuidador_telefone  text,
  iniciado_em        date,
  atualizado_em      timestamptz not null default now()
);

-- Dono de cada registro
alter table public.medicamentos  add column if not exists usuario_id uuid references public.usuarios (id) on delete cascade;
alter table public.doses_tomadas add column if not exists usuario_id uuid references public.usuarios (id) on delete cascade;
alter table public.sinais_vitais add column if not exists usuario_id uuid references public.usuarios (id) on delete cascade;
create index if not exists medicamentos_usuario_idx  on public.medicamentos  (usuario_id, ativo);
create index if not exists doses_tomadas_usuario_idx on public.doses_tomadas (usuario_id, data);
create index if not exists sinais_vitais_usuario_idx on public.sinais_vitais (usuario_id, medido_em desc);

-- Funções antigas (sem dono) saem; as novas conferem se o remédio é da conta
drop function if exists public.marcar_dose(uuid, date, text, timestamptz);
drop function if exists public.desmarcar_dose(uuid, date, text);
drop function if exists public.repor_estoque(uuid, integer);

create or replace function public.marcar_dose(
  p_usuario uuid, p_medicamento uuid, p_data date, p_horario text, p_tomado_em timestamptz default now()
) returns void
language plpgsql
set search_path = public
as $$
begin
  if not exists (select 1 from medicamentos where id = p_medicamento and usuario_id = p_usuario) then
    return;
  end if;

  insert into doses_tomadas (usuario_id, medicamento_id, data, horario, tomado_em)
  values (p_usuario, p_medicamento, p_data, p_horario, coalesce(p_tomado_em, now()))
  on conflict (medicamento_id, data, horario) do nothing;

  if found then
    update medicamentos
       set estoque = greatest(estoque - qtd_por_dose, 0)
     where id = p_medicamento;
  end if;
end;
$$;

create or replace function public.desmarcar_dose(
  p_usuario uuid, p_medicamento uuid, p_data date, p_horario text
) returns void
language plpgsql
set search_path = public
as $$
begin
  delete from doses_tomadas
   where usuario_id = p_usuario and medicamento_id = p_medicamento
     and data = p_data and horario = p_horario;

  if found then
    update medicamentos
       set estoque = estoque + qtd_por_dose
     where id = p_medicamento and usuario_id = p_usuario;
  end if;
end;
$$;

create or replace function public.repor_estoque(p_usuario uuid, p_medicamento uuid, p_quantidade integer)
returns void
language sql
set search_path = public
as $$
  update medicamentos set estoque = estoque + greatest(p_quantidade, 0)
   where id = p_medicamento and usuario_id = p_usuario;
$$;

-- Entrega os dados de antes do login para a primeira conta criada
create or replace function public.adotar_dados_antigos(p_usuario uuid)
returns void
language plpgsql
set search_path = public
as $$
begin
  if (select count(*) from usuarios) <> 1
     or not exists (select 1 from usuarios where id = p_usuario) then
    return;
  end if;

  update medicamentos  set usuario_id = p_usuario where usuario_id is null;
  update doses_tomadas set usuario_id = p_usuario where usuario_id is null;
  update sinais_vitais set usuario_id = p_usuario where usuario_id is null;

  if to_regclass('public.perfil') is not null then
    insert into perfis (usuario_id, nome, fonte, paleta, alerta_cuidador, alerta_sonoro, lembrete_agua,
                        cuidador_nome, cuidador_relacao, cuidador_telefone, iniciado_em)
    select p_usuario, nome, fonte, paleta, alerta_cuidador, alerta_sonoro, lembrete_agua,
           cuidador_nome, cuidador_relacao, cuidador_telefone, iniciado_em
      from perfil where id = 1
    on conflict (usuario_id) do nothing;
  end if;
end;
$$;

-- Segurança: igual ao arquivo 03, só o app (chave service_role) acessa
alter table public.usuarios enable row level security;
alter table public.perfis   enable row level security;

revoke execute on function public.marcar_dose(uuid, uuid, date, text, timestamptz) from public, anon, authenticated;
revoke execute on function public.desmarcar_dose(uuid, uuid, date, text)          from public, anon, authenticated;
revoke execute on function public.repor_estoque(uuid, uuid, integer)              from public, anon, authenticated;
revoke execute on function public.adotar_dados_antigos(uuid)                      from public, anon, authenticated;
grant  execute on function public.marcar_dose(uuid, uuid, date, text, timestamptz) to service_role;
grant  execute on function public.desmarcar_dose(uuid, uuid, date, text)          to service_role;
grant  execute on function public.repor_estoque(uuid, uuid, integer)              to service_role;
grant  execute on function public.adotar_dados_antigos(uuid)                      to service_role;
