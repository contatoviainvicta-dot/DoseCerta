-- DoseCerta · 31 · Onboarding (configuração inicial guiada)
-- Rode DEPOIS do arquivo 30. Pode rodar de novo. Só ACRESCENTA uma tabela pequena.
--
-- Guarda só o PROGRESSO da configuração inicial de cada conta: o perfil escolhido (paciente, familiar ou
-- profissional), a etapa em que parou e o que já fez ou pulou. Não guarda remédios, alergias, sinais
-- nem pacientes: isso continua nas tabelas de sempre.
-- O perfil escolhido aqui NÃO dá nenhuma permissão: quem libera dados é o convite do paciente ou a
-- autorização dada à instituição.
-- Contas antigas não precisam de linha aqui: o app reconhece quem já usava (remédios ou vínculos).

create table if not exists public.onboarding (
  usuario_id         uuid primary key references public.usuarios (id) on delete cascade,
  perfil             text check (perfil in ('paciente', 'familiar', 'profissional')),
  etapa_atual        text not null default 'boas_vindas' check (char_length(etapa_atual) <= 40),
  etapas_concluidas  text[] not null default '{}',
  etapas_puladas     text[] not null default '{}',
  concluido_em       timestamptz,
  adiado_em          timestamptz,             -- tocou em "Continuar depois" (usa o app e retoma pelo Início)
  origem             text not null default 'app' check (origem in ('app', 'legado')),
  criado_em          timestamptz not null default now(),
  atualizado_em      timestamptz not null default now()
);

alter table public.onboarding enable row level security;
revoke all on table public.onboarding from anon, authenticated;
grant select, insert, update on table public.onboarding to service_role;
alter table public.onboarding add column if not exists adiado_em timestamptz;
