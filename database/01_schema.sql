-- DoseCerta · 01 · Tabelas
-- Rode no Supabase: SQL Editor › New query › cole › Run. Pode rodar de novo sem perder dados.

create extension if not exists pgcrypto;

-- Perfil único do paciente (uma linha só, id = 1)
create table if not exists public.perfil (
  id                 smallint primary key default 1 check (id = 1),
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
insert into public.perfil (id) values (1) on conflict (id) do nothing;

-- Remédios de uso contínuo
create table if not exists public.medicamentos (
  id            uuid primary key default gen_random_uuid(),
  nome          text     not null check (length(trim(nome)) > 0),
  dose          text     not null default '',
  unidade       text     not null default 'comprimido' check (unidade in ('comprimido', 'cápsula', 'dose')),
  qtd_por_dose  smallint not null default 1 check (qtd_por_dose between 1 and 10),
  horarios      text[]   not null check (cardinality(horarios) between 1 and 8),
  instrucao     text     not null default '',
  estoque       integer  not null default 0  check (estoque >= 0),
  caixa         integer  not null default 30 check (caixa > 0),
  ativo         boolean  not null default true,
  desde         date     not null default current_date,
  criado_em     timestamptz not null default now()
);
create index if not exists medicamentos_ativo_idx on public.medicamentos (ativo);

-- Cada dose marcada como tomada
create table if not exists public.doses_tomadas (
  id              uuid primary key default gen_random_uuid(),
  medicamento_id  uuid not null references public.medicamentos (id) on delete cascade,
  data            date not null,
  horario         text not null check (horario ~ '^[0-2][0-9]:[0-5][0-9]$'),
  tomado_em       timestamptz not null default now(),
  unique (medicamento_id, data, horario)
);
create index if not exists doses_tomadas_data_idx on public.doses_tomadas (data);

-- Pressão arterial e glicemia
create table if not exists public.sinais_vitais (
  id         uuid primary key default gen_random_uuid(),
  tipo       text not null check (tipo in ('pressao', 'glicemia')),
  valor1     integer not null check (valor1 > 0),
  valor2     integer check (valor2 > 0),
  medido_em  timestamptz not null default now(),
  check ((tipo = 'pressao' and valor2 is not null) or (tipo = 'glicemia' and valor2 is null))
);
create index if not exists sinais_vitais_medido_idx on public.sinais_vitais (medido_em desc);
