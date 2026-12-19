-- DoseCerta · 08 · Continuar conectado
-- Rode DEPOIS dos arquivos 01 a 07. Pode rodar de novo sem perder dados.
--
-- Guarda as "lembranças de login" de cada aparelho. O aparelho fica com uma chave
-- aleatória (cookie); aqui no banco fica só um resumo (sha256) dela, que não dá
-- para usar para entrar. Cada lembrança vale 30 dias e se renova com o uso.

create table if not exists public.sessoes (
  token_hash  text primary key,
  usuario_id  uuid not null references public.usuarios(id) on delete cascade,
  criada_em   timestamptz not null default now(),
  ultimo_uso  timestamptz not null default now(),
  expira_em   timestamptz not null
);

create index if not exists sessoes_usuario_idx on public.sessoes (usuario_id);

-- Só o app (chave service_role) acessa
alter table public.sessoes enable row level security;
revoke all on public.sessoes from anon, authenticated;

-- Limpeza diária das lembranças vencidas (03:17). Rodar de novo só atualiza o agendamento.
select cron.schedule('dosecerta-sessoes', '17 3 * * *',
                     'delete from public.sessoes where expira_em < now()');

-- ===================================================================================
-- Para desconectar todos os aparelhos de uma pessoa, rode só a linha abaixo
-- (tire os dois traços e troque o e-mail):
--
-- delete from public.sessoes where usuario_id = (select id from public.usuarios where email = 'email.da.pessoa@gmail.com');
