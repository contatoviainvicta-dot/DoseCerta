-- DoseCerta · 17 · Diário de sintomas e efeitos adversos
-- Rode DEPOIS dos arquivos 01 a 16. Pode rodar de novo sem perder dados.
--
-- O paciente ou o cuidador registra um sintoma (tontura, náusea, dor de cabeça…) com data e
-- horário, intensidade de 0 a 10, duração, observações e os medicamentos em uso naquele momento.
-- O relatório mostra os sintomas lado a lado com os medicamentos e os horários das doses,
-- sem afirmar relação de causa.

create table if not exists public.sintomas (
  id              uuid primary key default gen_random_uuid(),
  usuario_id      uuid not null references public.usuarios (id) on delete cascade,
  sintoma         text not null check (length(trim(sintoma)) between 1 and 60),
  intensidade     int  not null check (intensidade between 0 and 10),
  inicio          timestamptz not null,                 -- data e horário do sintoma
  duracao         text not null default '' check (duracao in ('', 'menos_1h', '1_6h', '6_24h', 'mais_1d', 'continua')),
  observacao      text not null default '' check (length(observacao) <= 500),
  medicamentos    text not null default '' check (length(medicamentos) <= 1000),   -- em uso naquele momento
  registrado_em   timestamptz not null default now(),
  registrado_por  uuid references public.usuarios (id) on delete set null,
  registrado_via  text check (registrado_via in ('app', 'telegram'))
);
create index if not exists sintomas_usuario_idx on public.sintomas (usuario_id, inicio desc);

alter table public.sintomas enable row level security;
revoke all on public.sintomas from anon, authenticated;
