-- DoseCerta · 15 · Histórico de alterações no tratamento
-- Rode DEPOIS dos arquivos 01 a 14. Pode rodar de novo sem perder dados.
--
-- Cada vez que um remédio é adicionado, alterado (dose, quantidade, horários, instrução, duração)
-- ou excluído da rotina, o app guarda o que mudou, o motivo informado e quem fez a mudança.
-- O histórico aparece no relatório para o médico. Mudanças só de estoque não entram.

create table if not exists public.alteracoes_tratamento (
  id              uuid primary key default gen_random_uuid(),
  usuario_id      uuid not null references public.usuarios (id) on delete cascade,
  medicamento_id  uuid not null references public.medicamentos (id) on delete cascade,
  medicamento     text not null default '',      -- nome e dosagem na hora da mudança
  tipo            text not null check (tipo in ('inicio', 'alteracao', 'exclusao')),
  mudancas        text not null default '' check (length(mudancas) <= 1000),
  motivo          text not null default '' check (length(motivo) <= 300),
  registrado_em   timestamptz not null default now(),
  registrado_por  uuid references public.usuarios (id) on delete set null,
  registrado_via  text check (registrado_via in ('app', 'telegram'))
);
create index if not exists alteracoes_usuario_idx on public.alteracoes_tratamento (usuario_id, registrado_em desc);
create index if not exists alteracoes_medicamento_idx on public.alteracoes_tratamento (medicamento_id, registrado_em desc);

alter table public.alteracoes_tratamento enable row level security;
revoke all on public.alteracoes_tratamento from anon, authenticated;
