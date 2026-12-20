-- DoseCerta · 19 · Injeções: locais de aplicação e rodízio
-- Rode DEPOIS dos arquivos 01 a 18. Pode rodar de novo sem perder dados.
--
-- Remédios injetáveis (insulina, hormônios, anticoagulantes, aplicações periódicas…) guardam
-- cada aplicação: data e horário, local do corpo, lado (direito/esquerdo) e quem registrou.
-- Se o protocolo do medicamento pedir rodízio, o paciente cadastra o intervalo mínimo para
-- repetir o mesmo local e o app avisa (só informa; quem orienta é o profissional de saúde).

alter table public.medicamentos add column if not exists injetavel        boolean not null default false;
alter table public.medicamentos add column if not exists locais_aplicacao text[]  not null default '{}';
alter table public.medicamentos add column if not exists rotacao_dias     int;     -- null = sem aviso de rodízio

alter table public.medicamentos drop constraint if exists medicamentos_injecao_check;
alter table public.medicamentos add constraint medicamentos_injecao_check check (
  (rotacao_dias is null or rotacao_dias between 1 and 90) and cardinality(locais_aplicacao) <= 12
);

-- nova unidade de dose: "aplicação"
alter table public.medicamentos drop constraint if exists medicamentos_unidade_check;
alter table public.medicamentos add constraint medicamentos_unidade_check
  check (unidade in ('comprimido', 'cápsula', 'dose', 'aplicação'));

create table if not exists public.aplicacoes (
  id              uuid primary key default gen_random_uuid(),
  usuario_id      uuid not null references public.usuarios (id) on delete cascade,
  medicamento_id  uuid not null references public.medicamentos (id) on delete cascade,
  data            date not null,
  horario         text check (horario is null or horario ~ '^[0-2][0-9]:[0-5][0-9]$'),   -- dose do dia (ou avulsa)
  aplicado_em     timestamptz not null,
  local           text not null check (length(trim(local)) between 1 and 40),
  lado            text not null default '' check (lado in ('', 'esquerdo', 'direito')),
  observacao      text not null default '' check (length(observacao) <= 300),
  registrado_em   timestamptz not null default now(),
  registrado_por  uuid references public.usuarios (id) on delete set null,
  registrado_via  text check (registrado_via in ('app', 'telegram'))
);
create index if not exists aplicacoes_usuario_idx on public.aplicacoes (usuario_id, aplicado_em desc);
create index if not exists aplicacoes_dose_idx on public.aplicacoes (medicamento_id, data, horario);

alter table public.aplicacoes enable row level security;
revoke all on public.aplicacoes from anon, authenticated;

-- Plural nos textos do Telegram: "2 aplicações" (antes era só acrescentar "s")
create or replace function public.tg_qtd(p_qtd int, p_unidade text)
returns text
language sql immutable
as $$
  select p_qtd || ' ' ||
         case when p_qtd <= 1 then p_unidade
              when p_unidade like '%ão' then left(p_unidade, -2) || 'ões'
              else p_unidade || 's' end
$$;
revoke execute on function public.tg_qtd(int, text) from public, anon, authenticated;
