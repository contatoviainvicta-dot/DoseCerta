-- DoseCerta · 20 · Verificador de segurança medicamentosa
-- Rode DEPOIS dos arquivos 01 a 19. Pode rodar de novo sem perder dados.
--
-- O app aponta, para conferência de um profissional de saúde:
--   * remédio cadastrado duas vezes e princípio ativo repetido;
--   * remédio que combina com uma alergia cadastrada;
--   * remédios do mesmo grupo farmacológico;
--   * menções de interação nas bulas oficiais da FDA (openFDA, agência dos EUA).
-- Ele não decide se uma combinação é proibida: só sinaliza para conferir.

-- alergias do paciente (texto livre, ex.: "Penicilina", "Dipirona")
alter table public.perfis add column if not exists alergias text[] not null default '{}';
alter table public.perfis drop constraint if exists perfis_alergias_check;
alter table public.perfis add constraint perfis_alergias_check check (cardinality(alergias) <= 20);

-- princípio ativo (substância) de cada remédio, ex.: "losartana + hidroclorotiazida"
alter table public.medicamentos add column if not exists principio_ativo text not null default '';
alter table public.medicamentos drop constraint if exists medicamentos_principio_check;
alter table public.medicamentos add constraint medicamentos_principio_check check (char_length(principio_ativo) <= 120);

-- cópia guardada das bulas consultadas na openFDA (só dados públicos da bula, nada do paciente)
create table if not exists public.farmaco_cache (
  chave       text primary key check (char_length(chave) between 1 and 80),
  dados       jsonb not null,
  buscado_em  timestamptz not null default now()
);

-- sinais que o paciente marcou como "conferido com o profissional"
create table if not exists public.seguranca_conferencias (
  id              uuid primary key default gen_random_uuid(),
  usuario_id      uuid not null references public.usuarios (id) on delete cascade,
  chave           text not null check (char_length(chave) between 1 and 300),
  observacao      text not null default '' check (char_length(observacao) <= 300),
  conferido_em    timestamptz not null default now(),
  registrado_por  uuid,
  registrado_via  text not null default 'app',
  unique (usuario_id, chave)
);

alter table public.farmaco_cache enable row level security;
alter table public.seguranca_conferencias enable row level security;
revoke all on public.farmaco_cache from anon, authenticated;
revoke all on public.seguranca_conferencias from anon, authenticated;
